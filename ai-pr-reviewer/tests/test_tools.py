"""The helper tools: knowledge checker, routing tests, model-quality harness and feedback report."""
import contextlib
import datetime as dt
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support
from support import AI_DIR, FIXTURE, ai_thread, finding, isolated_env, model_json, write

ev = support.tool("eval/run_eval.py")
fb = support.tool("feedback_report.py")
FILE = "/src/RefundService.java"
CLEAN_ENV = {k: v for k, v in os.environ.items()
             if not k.startswith(("KNOWLEDGE", "MAX_", "AZURE_", "ADO_", "AI_REVIEW", "SYSTEM_"))}


def run_tool(script, *args):
    return subprocess.run([sys.executable, str(AI_DIR / script), *args], capture_output=True, text=True, env=CLEAN_ENV, cwd=AI_DIR)


class KnowledgeCheckTests(unittest.TestCase):
    def check(self, *args, directory=FIXTURE):
        result = run_tool("knowledge_check.py", "--dir", str(directory), *args)
        return result.returncode, result.stdout

    def test_it_explains_what_loads_for_a_pull_request(self):
        code, out = self.check("--paths", "/src/A.java")
        self.assertEqual(code, 0)
        self.assertIn("Triggers are not checked without --code", out)
        self.assertIn("standards/java", out)
        self.assertIn("SKIPPED: applies_to *.sql", out)
        self.assertIn("SKIPPED: status: superseded", out)

    def test_triggers_are_checked_against_the_code_you_give_it(self):
        with tempfile.TemporaryDirectory() as d:
            publishes = write(d, "Pub.java", "class P { void f() { eventBus.publish(new E()); } }")
            plain = write(d, "Plain.java", "class P { // publish later\n int f() { return 1; } }")
            self.assertIn("loaded (applies_to matched, trigger '.publish(' found)", self.check("--code", str(publishes))[1])
            self.assertIn("SKIPPED: no trigger found in the added code", self.check("--code", str(plain))[1])

    def test_without_a_simulated_pull_request_it_says_so(self):
        self.assertIn("No pull request simulated", self.check()[1])

    def test_problems_give_a_failing_exit_code(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "standards-a.md", "# A\n- **A-1** (major) rule\n- **A-2** no severity here\n- **BAD** not a rule id\n")
            write(d, "standards-b.md", "# B\n- **A-1** (major) same id again\n")
            code, out = self.check(directory=d)
        self.assertEqual(code, 1)
        self.assertIn("A-1 is defined 2 times", out)
        self.assertIn("rule A-2 has no (major|minor|nit) severity", out)
        self.assertIn("bullet is not in the", out)

    def test_no_standards_file_is_a_problem_and_a_missing_folder_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.check(directory=d)[0], 1)
        self.assertEqual(self.check(directory="/does/not/exist")[0], 2)

    def test_budget_and_ignored_files_are_reported(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "standards-a.md", "# A\n" + "- **A-1** (major) " + "x" * 300 + "\n")
            write(d, "adr-1.md", "# adr\n")
            write(d, "README.md", "# not knowledge\n")
            code, out = self.check("--max-chars", "310", directory=d)
        self.assertIn("SKIPPED: over the 310 character budget", out)
        self.assertIn("Ignored", out)
        self.assertIn("README.md", out)

    def test_the_shipped_knowledge_is_clean(self):
        result = run_tool("knowledge_check.py", "--paths", "/src/A.java")
        self.assertEqual(result.returncode, 0, result.stdout)


class RoutingTests(unittest.TestCase):
    def test_the_shipped_routing_cases_pass(self):
        result = run_tool("eval/run_routing.py")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("ROUTING: PASS", result.stdout)

    def route(self, cases, docs=None, **spec):
        with tempfile.TemporaryDirectory() as d:
            for name, text in (docs or {"standards-x.md": "# X\n- **X-1** (major) rule\n"}).items():
                write(d, f"k/{name}", text)
            write(d, "cases.json", json.dumps({"knowledge_dir": "k", **spec, "cases": cases}))
            result = run_tool("eval/run_routing.py", "--file", str(Path(d) / "cases.json"))
        return result.returncode, result.stdout

    def case(self, **kw):
        return {"name": "t", "paths": ["/a.py"], "code": "", **kw}

    def test_passing_and_failing_expectations(self):
        self.assertEqual(self.route([self.case(must_load=["standards-x"])])[0], 0)
        code, out = self.route([self.case(must_not_load=["standards-x"])])
        self.assertEqual(code, 1)
        self.assertIn("expected standards-x NOT to load", out)
        code, out = self.route([self.case(must_load=["standards-y"])])
        self.assertEqual(code, 1)
        self.assertIn("unknown document id 'standards-y'", out)

    def test_a_typo_in_a_must_not_load_list_is_caught_not_silently_passed(self):
        code, out = self.route([self.case(must_not_load=["standards-xx"])])
        self.assertEqual(code, 1)
        self.assertIn("unknown document id", out)

    def test_a_skipped_case_is_shown_and_does_not_fail(self):
        code, out = self.route([self.case(skip=True, skip_reason="later", must_load=["nope"])])
        self.assertEqual(code, 0)
        self.assertIn("SKIP", out)
        self.assertIn("later", out)

    def test_order_and_budget_expectations(self):
        docs = {"standards-a.md": "---\npriority: 70\n---\n# A\n- **A-1** (major) a\n",
                "standards-b.md": "---\npriority: 60\n---\n# B\n- **B-1** (major) b\n"}
        self.assertEqual(self.route([self.case(order=["standards-a", "standards-b"])], docs)[0], 0)
        code, out = self.route([self.case(order=["standards-b", "standards-a"])], docs)
        self.assertEqual(code, 1)
        self.assertIn("expected this order", out)
        self.assertEqual(self.route([self.case(budget_fits=["standards-a"], must_load=["standards-a"],
                                               must_not_load=["standards-b"])], docs)[0], 0)

    def test_code_can_come_from_a_file_and_is_stripped_like_production(self):
        docs = {"standards-x.md": "# X\n", "adr-1.md": "---\ntriggers: \\.publish\\w*\\(\n---\n# ADR\n"}
        with tempfile.TemporaryDirectory() as d:
            write(d, "k/standards-x.md", docs["standards-x.md"])
            write(d, "k/adr-1.md", docs["adr-1.md"])
            write(d, "Commented.java", "class A {\n // bus.publish(x);\n}\n")
            write(d, "Real.java", "class A {\n void f() { bus.publish(x); }\n}\n")
            write(d, "cases.json", json.dumps({"knowledge_dir": "k", "cases": [
                {"name": "comment", "code_file": "Commented.java", "must_not_load": ["adr-1"]},
                {"name": "real", "code_file": "Real.java", "must_load": ["adr-1"]}]}))
            result = run_tool("eval/run_routing.py", "--file", str(Path(d) / "cases.json"))
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_missing_files_and_folders_are_clear_errors(self):
        self.assertEqual(run_tool("eval/run_routing.py", "--file", "nowhere/x.json").returncode, 2)
        with tempfile.TemporaryDirectory() as d:
            write(d, "c.json", json.dumps({"knowledge_dir": "nope", "cases": []}))
            result = run_tool("eval/run_routing.py", "--file", str(Path(d) / "c.json"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("does not exist", result.stdout)

    def test_documents_no_case_mentions_are_listed(self):
        docs = {"standards-x.md": "# X\n", "standards-y.md": "# Y\n"}
        code, out = self.route([self.case(must_load=["standards-x"])], docs)
        self.assertIn("no case mentions ['standards-y']", out)


class HarnessTests(unittest.TestCase):
    """The model-quality harness, scored against the shipped sample cases with a fake model."""

    @classmethod
    def setUpClass(cls):
        cls.m = ev.load_module()

    def setUp(self):
        patcher = isolated_env()
        patcher.start()
        self.addCleanup(patcher.stop)
        self.cfg = ev.make_config(self.m)
        self.bad = ev.HERE / "cases" / "refund-bad"
        self.clean = ev.HERE / "cases" / "refund-clean"

    PERFECT = [finding(FILE, 15, "SEC-2, DAT-1"), finding(FILE, 9, "DES-2, SPR-1"), finding(FILE, 16, "LOG-1"),
               finding(FILE, 17, "COR-1"), finding(FILE, 18, "ERR-1")]
    MISSING = [{"id": "AC-1", "criterion": "c", "verdict": "Missing", "evidence": "e"},
               {"id": "AC-2", "criterion": "c", "verdict": "Missing", "evidence": "e"}]

    def evaluate(self, case, findings, criteria=(), runs=1):
        def call(cfg, prompt):
            return model_json(findings, criteria), dict(support.USAGE), "stop"
        return ev.evaluate_case(self.m, self.cfg, case, runs, call=call)

    def verdict(self, outcome, min_recall=0.8):
        with contextlib.redirect_stdout(io.StringIO()):
            return ev.summarise(outcome, min_recall)

    def test_a_perfect_model_passes(self):
        outcome = self.evaluate(self.bad, self.PERFECT, self.MISSING, runs=2)
        self.assertTrue(self.verdict(outcome))
        self.assertEqual(outcome["tokens"], 2 * 110)

    def test_the_prompt_the_model_sees_has_the_rules_and_numbered_lines(self):
        seen = []

        def spy(cfg, prompt):
            seen.append(prompt)
            return model_json([]), {}, "stop"

        ev.evaluate_case(self.m, self.cfg, self.bad, 1, call=spy)
        self.assertIn("SEC-2", seen[0])
        self.assertIn("L15 + ", seen[0])
        self.assertIn("AC-1", seen[0])

    def test_missed_problems_lower_the_recall_and_fail_the_case(self):
        outcome = self.evaluate(self.bad, self.PERFECT[2:], self.MISSING)
        self.assertFalse(self.verdict(outcome))

    def test_findings_on_the_wrong_line_do_not_count(self):
        shifted = [finding(FILE, f["line"] + 5, f["rule_id"]) for f in self.PERFECT]
        outcome = self.evaluate(self.bad, shifted, self.MISSING)
        self.assertFalse(any(outcome["results"][0]["found"].values()))

    def test_a_forbidden_finding_fails_even_with_full_recall(self):
        outcome = self.evaluate(self.bad, self.PERFECT + [finding(FILE, 12, "DES-3", "minor")], self.MISSING)
        self.assertEqual(outcome["results"][0]["forbidden"], ["DES-3"])
        self.assertFalse(self.verdict(outcome))

    def test_a_wrong_acceptance_criterion_verdict_fails(self):
        covered = [{"id": "AC-1", "criterion": "c", "verdict": "Covered", "evidence": "e"}, self.MISSING[1]]
        self.assertFalse(self.verdict(self.evaluate(self.bad, self.PERFECT, covered)))

    def test_clean_code_must_not_produce_major_findings_but_missing_tests_are_ignored(self):
        covered = [{"id": "AC-1", "criterion": "c", "verdict": "Covered", "evidence": "e"},
                   {"id": "AC-2", "criterion": "c", "verdict": "Partial", "evidence": "e"}]
        self.assertTrue(self.verdict(self.evaluate(self.clean, [], covered)))
        self.assertTrue(self.verdict(self.evaluate(self.clean, [finding(FILE, 1, "TST-1")], covered)))
        self.assertFalse(self.verdict(self.evaluate(self.clean, [finding(FILE, 20, "SEC-1")], covered)))

    def test_model_failures_and_invalid_answers_count_as_failed_runs(self):
        def boom(cfg, prompt):
            raise RuntimeError("429 rate limit")

        for call in (boom, lambda cfg, prompt: ("not json", {}, "stop")):
            outcome = ev.evaluate_case(self.m, self.cfg, self.bad, 2, call=call)
            self.assertTrue(all("error" in r for r in outcome["results"]))
            self.assertFalse(self.verdict(outcome))

    def test_a_missing_standards_file_stops_the_run_instead_of_giving_a_meaningless_score(self):
        with tempfile.TemporaryDirectory() as empty:
            import dataclasses
            cfg = dataclasses.replace(self.cfg, knowledge_dir=Path(empty))
            with self.assertRaises(SystemExit) as ctx:
                ev.evaluate_case(self.m, cfg, self.bad, 1, call=lambda c, p: (model_json([]), {}, "stop"))
        self.assertIn("evaluation would be meaningless", str(ctx.exception))

    def test_the_harness_needs_the_model_settings(self):
        with support.empty_env():
            result = run_tool("eval/run_eval.py")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Configuration error", result.stdout)


def iso(days_ago):
    now = dt.datetime.now(dt.timezone.utc)
    return (now - dt.timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%S.1234567Z")   # 7 fractional digits, like Azure DevOps


class FeedbackReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = fb.load_module()

    def pr(self, pr_id, status, days_ago):
        return {"pullRequestId": pr_id, "status": status, "creationDate": iso(days_ago), "repository": {"id": "R"},
                "lastMergeSourceCommit": {"commitId": "c" * 40}}

    def fake_ado(self, threads_by_pr, prs):
        class Ado:
            def get(inner, path, **params):
                assert params["searchCriteria.status"] == "all"
                return {"value": prs}

            def threads(inner, repo, pr_id):
                return threads_by_pr[pr_id]

            def file_text(inner, repo, path, commit):
                return "public class A {\n  int f() { return 1; }\n}\n"

        return Ado()

    def test_how_a_reaction_is_read(self):
        cases = [("fixed", "completed", [], "accepted"), ("wontFix", "completed", [], "rejected"),
                 ("byDesign", "active", [], "rejected"), ("closed", "active", [], "closed"),
                 ("active", "completed", [], "ignored"), ("active", "abandoned", [], "ignored"), ("active", "active", [], "open"),
                 ("active", "active", ["x", "/ai wrong: not needed"], "rejected"),
                 ("active", "active", ["/AI Good"], "accepted"), ("wontFix", "active", ["/ai good"], "accepted"),
                 ("fixed", "active", ["/ai inaccurate"], "rejected")]
        for status, pr_status, replies, expected in cases:
            with self.subTest(status=status, replies=replies, pr=pr_status):
                comments = [{"id": 1, "content": "first"}] + [{"id": 2 + i, "content": t} for i, t in enumerate(replies)]
                self.assertEqual(fb.outcome_of(status, pr_status, comments)[0], expected)

    def test_the_reason_is_taken_from_the_reply(self):
        comments = [{"id": 1, "content": "x"}, {"id": 2, "content": "/ai wrong: javadoc is not needed here"}]
        self.assertEqual(fb.outcome_of("active", "active", comments), ("rejected", "javadoc is not needed here"))

    def test_report_summary_and_flags(self):
        threads = {10: [ai_thread(1, "SEC-2", 15, "fixed"), ai_thread(2, "LOG-1", 16, "wontFix"),
                        ai_thread(3, "DES-3", 12, "active"), ai_thread(4, "NAM-4", 1, "active", replies=["/ai wrong: no javadoc"]),
                        {"id": 8, "comments": [{"id": 1, "content": "a person wrote this"}]}],
                   11: [ai_thread(5, "ERR-1", 18, "active")] + [ai_thread(20 + i, "NAM-4", i, "wontFix") for i in range(5)]}
        prs = [self.pr(10, "completed", 3), self.pr(11, "active", 1), self.pr(12, "completed", 90)]       # PR 12 is too old
        records, scanned = fb.collect(self.m, self.fake_ado(threads, prs), "Repo", 30)
        self.assertEqual((scanned, len(records)), (2, 10))
        outcomes = {(r.pr_id, r.thread_id): r.outcome for r in records}
        self.assertEqual((outcomes[(10, 1)], outcomes[(10, 2)], outcomes[(10, 3)], outcomes[(10, 4)], outcomes[(11, 5)]),
                         ("accepted", "rejected", "ignored", "rejected", "open"))
        rows = {r["rule"]: r for r in fb.summarise(records, 5)}
        self.assertEqual((rows["NAM-4"]["rejected"], rows["NAM-4"]["flag"]), (6, "REVIEW"))
        self.assertEqual(rows["SEC-2"]["flag"], "")
        self.assertEqual(fb.summarise(records, 5)[0]["rule"], "NAM-4")                                  # flagged rules come first
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            fb.print_report(records, fb.summarise(records, 5), scanned, 30, 5)
        self.assertIn("NAM-4", out.getvalue())
        self.assertIn("reviewer said: no javadoc", out.getvalue())

    def test_rejected_comments_become_draft_cases_the_harness_can_use(self):
        threads = {10: [ai_thread(2, "LOG-1", 16, "wontFix", file="/src/A.java"),
                        ai_thread(3, "general", 4, "wontFix", file="/src/A.java"), ai_thread(4, "SEC-2", 5, "fixed", file="/src/A.java")]}
        ado = self.fake_ado(threads, [self.pr(10, "completed", 3)])
        records, _ = fb.collect(self.m, ado, "Repo", 30)
        with tempfile.TemporaryDirectory() as d:
            made = fb.export_cases(ado, records, Path(d), limit=5)
            self.assertEqual([p.name for p in made], ["feedback-pr10-log-1-t2"])           # not 'general', not accepted ones
            case = json.loads((made[0] / "case.json").read_text())
            self.assertTrue(case["description"].startswith("DRAFT"))
            self.assertEqual((case["must_not_find"], case["must_find"]), (["LOG-1"], []))
            self.assertEqual(fb.export_cases(ado, records, Path(d), limit=5), [])            # never overwrites an existing case

            m = ev.load_module()
            with isolated_env():
                cfg = ev.make_config(m)
                repeats = ev.evaluate_case(m, cfg, made[0], 1, call=lambda c, p: (model_json([finding("/src/A.java", 3, "LOG-1")]), {}, "stop"))
                fixed = ev.evaluate_case(m, cfg, made[0], 1, call=lambda c, p: (model_json([]), {}, "stop"))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertFalse(ev.summarise(repeats, 0.8))                                  # the model repeats the rejected comment
                self.assertTrue(ev.summarise(fixed, 0.8))                                     # it no longer does

    def test_export_respects_the_limit(self):
        threads = {10: [ai_thread(i, f"R-{i}", 1, "wontFix", file="/src/A.java") for i in range(1, 6)]}
        ado = self.fake_ado(threads, [self.pr(10, "completed", 1)])
        records, _ = fb.collect(self.m, ado, "Repo", 30)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(len(fb.export_cases(ado, records, Path(d), limit=2)), 2)

    def test_the_tool_needs_azure_devops_settings(self):
        result = run_tool("feedback_report.py", "--repo", "MyRepo")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Configuration error", result.stdout)


if __name__ == "__main__":
    unittest.main()
