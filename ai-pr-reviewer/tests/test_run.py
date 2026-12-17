"""The whole review flow, end to end, against a fake Azure DevOps and a fake model."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support
from support import (BAD_JAVA, FIXTURE, FakeAdo, ai_thread, finding, make_config, model_reply, story_item)

rev = support.reviewer()
FILE = "/src/RefundService.java"
JAVA = BAD_JAVA.read_text()
OLD_HEAD = "9" * 40


def summary_thread(sha, thread_id=40, comment_id=1):
    return {"id": thread_id, "comments": [{"id": comment_id, "content": f"## AI review\n<!-- ai-review:summary sha={sha} -->"}]}


class RunTestCase(unittest.TestCase):
    """Helpers: run the flow with a faked model and capture what it did."""

    def execute(self, ado, reply=None, **config):
        config.setdefault("knowledge_dir", FIXTURE)
        cfg = make_config(**config)
        reply = reply if reply is not None else model_reply()
        out = io.StringIO()
        with mock.patch.object(rev, "call_model", return_value=reply) as call, contextlib.redirect_stdout(out):
            code = rev.run(cfg, ado)
        return code, call, out.getvalue()

    def ado(self, source=None, **kw):
        return FakeAdo(source={FILE: JAVA} if source is None else source, **kw)


class DryRunAndPostingTests(RunTestCase):
    def test_a_dry_run_prints_the_review_and_posts_nothing(self):
        ado = self.ado()
        code, _, printed = self.execute(ado, model_reply(finding(FILE, 15, "SEC-2")), post=False)
        self.assertEqual(code, 0)
        self.assertEqual((ado.summary_threads, ado.updated, ado.inline, ado.replies, ado.statuses), ([], [], [], [], []))
        self.assertIn("would post inline on /src/RefundService.java:15", printed)
        self.assertIn("## AI review", printed)

    def test_posting_creates_inline_threads_and_one_summary(self):
        ado = self.ado()
        reply = model_reply(finding(FILE, 15, "SEC-2"), finding(FILE, 16, "LOG-1"), finding("/src/Other.java", 3, "X-1"),
                            criteria=[{"id": "AC-1", "criterion": "c", "verdict": "Missing", "evidence": "e"}])
        code, _, _ = self.execute(ado, reply, post=True)
        self.assertEqual(code, 0)
        self.assertEqual(sorted(i["line"] for i in ado.inline), [15, 16])
        self.assertEqual(len(ado.summary_threads), 1)
        summary = ado.summary
        self.assertIn("Inline threads: 2 new, 0 still tracked, 0 closed.", summary)
        self.assertIn("Findings not attached to a line", summary)                       # the finding in another file
        self.assertIn(f"sha={ado.head}", summary)
        self.assertIn("| AC-1: c | Missing | e |", summary)

    def test_the_result_file_is_written(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "out" / "review.json"
            self.execute(self.ado(), model_reply(finding(FILE, 15, "SEC-2")), post=True, out_path=path)
            data = json.loads(path.read_text())
        self.assertEqual((data["pr_id"], data["action"], data["files"]), (7, "created", [FILE]))
        self.assertEqual(data["findings"][0]["rule"], "SEC-2")
        self.assertEqual(data["inline"]["created"], 1)
        self.assertEqual(data["usage"], support.USAGE)
        self.assertNotIn("mode", data)


class RepeatRunTests(RunTestCase):
    def test_a_commit_that_was_already_reviewed_is_skipped_unless_forced(self):
        head = "a" * 40
        code, call, _ = self.execute(self.ado(threads=[summary_thread(head)]), post=True)
        self.assertEqual(code, 0)
        call.assert_not_called()
        ado = self.ado(threads=[summary_thread(head)])
        _, call, _ = self.execute(ado, post=True, force=True)
        call.assert_called_once()
        self.assertEqual(len(ado.updated), 1)                                          # the comment is updated, not duplicated

    def test_a_new_commit_updates_the_summary_and_leaves_matching_threads_alone(self):
        ado = self.ado(threads=[summary_thread(OLD_HEAD), ai_thread(1, "SEC-2", 14, file=FILE), ai_thread(2, "OLD-1", 20, file=FILE)])
        self.execute(ado, model_reply(finding(FILE, 15, "SEC-2")), post=True)
        self.assertEqual(ado.inline, [])                                               # SEC-2 is still tracked
        self.assertEqual(len(ado.updated), 1)
        self.assertEqual(ado.summary_threads, [])
        self.assertIn((2, "fixed"), ado.statuses)                                       # OLD-1 is gone from the review
        self.assertIn("1 still tracked, 1 closed", ado.updated[0])


class SkipTests(RunTestCase):
    def assert_skipped(self, ado, **config):
        code, call, _ = self.execute(ado, post=True, **config)
        self.assertEqual(code, 0)
        call.assert_not_called()
        self.assertEqual((ado.summary_threads, ado.updated, ado.inline), ([], [], []))

    def test_drafts_closed_pull_requests_and_the_skip_label(self):
        self.assert_skipped(self.ado(pr={"isDraft": True}))
        self.assert_skipped(self.ado(pr={"status": "completed"}))
        self.assert_skipped(self.ado(pr={"labels": [{"name": "Skip-AI-Review"}]}))

    def test_nothing_to_review(self):
        self.assert_skipped(self.ado(source={"/lib/tool.dll": "x", "/img/logo.png": "y"}))


class ContextTests(RunTestCase):
    def prompts(self, ado, **config):
        seen = []
        config.setdefault("knowledge_dir", FIXTURE)
        with mock.patch.object(rev, "call_model", side_effect=lambda cfg, prompt: seen.append(prompt) or model_reply()), \
                contextlib.redirect_stdout(io.StringIO()):
            rev.run(make_config(**config), ado)
        return seen[0]

    def test_the_story_and_its_acceptance_criteria_reach_the_prompt(self):
        ado = self.ado(linked=[10], work_items={10: story_item(10, "Task", "task", parent=7),
                                                7: story_item(7, "User Story", "Refunds", criteria="AC-1 refund shipped items only")})
        prompt = self.prompts(ado)
        self.assertIn("Refunds", prompt)
        self.assertIn("AC-1 refund shipped items only", prompt)

    def test_without_a_story_the_prompt_says_so(self):
        self.assertIn(rev.NO_STORY, self.prompts(self.ado()))

    def test_the_numbered_diff_and_the_selected_standards_reach_the_prompt(self):
        prompt = self.prompts(self.ado())
        self.assertIn("L15 + ", prompt)
        self.assertIn("JAV-1", prompt)                                                  # standards/java.md applies to .java files
        self.assertIn("SEC-1", prompt)                                                  # standards/security.md applies to everything
        self.assertNotIn("SQL-1", prompt)                                               # the SQL standards do not

    def test_a_decision_is_loaded_only_when_the_code_does_what_it_governs(self):
        publishes = "class P {\n  void f() { eventBus.publish(new Done()); }\n}\n"
        quiet = "class P {\n  // we never publish anything here\n  String s = \"publish\";\n  int f() { return 1; }\n}\n"
        self.assertIn("ADR-014", self.prompts(FakeAdo(source={"/src/P.java": publishes})))
        self.assertNotIn("ADR-014", self.prompts(FakeAdo(source={"/src/P.java": quiet})))

    def test_the_summary_lists_the_documents_that_were_used(self):
        ado = self.ado()
        self.execute(ado, post=True)
        self.assertIn("context standards/security, standards/java", ado.summary)

    def test_a_missing_standards_file_is_called_out_in_the_log(self):
        with tempfile.TemporaryDirectory() as empty, self.assertLogs("ai-review", level="WARNING") as logs:
            self.execute(self.ado(), knowledge_dir=empty)
        self.assertTrue(any("No standards*.md file was loaded" in line for line in logs.output))


class ModelAnswerTests(RunTestCase):
    def test_text_that_is_not_json_is_posted_as_the_summary_without_inline_threads(self):
        ado = self.ado()
        self.execute(ado, ("## Summary\nplain answer", {}, "stop"), post=True)
        self.assertEqual(ado.inline, [])
        self.assertIn("plain answer", ado.summary)

    def test_inline_comments_can_be_switched_off(self):
        ado = self.ado()
        self.execute(ado, model_reply(finding(FILE, 15, "SEC-2", message="sql injection")), post=True, inline=False)
        self.assertEqual(ado.inline, [])
        self.assertIn("sql injection", ado.summary)


class FailureTests(RunTestCase):
    def failing(self, ado, strict=False, **config):
        cfg = make_config(knowledge_dir=FIXTURE, strict=strict, **config)
        with mock.patch.object(rev, "call_model", side_effect=RuntimeError("model is down")), contextlib.redirect_stdout(io.StringIO()):
            return rev.run(cfg, ado)

    def test_a_failure_leaves_a_short_note_and_does_not_fail_the_pipeline(self):
        ado = self.ado()
        self.assertEqual(self.failing(ado, post=True), 0)
        self.assertEqual(len(ado.summary_threads), 1)
        self.assertIn("unavailable", ado.summary_threads[0])

    def test_an_earlier_good_review_is_never_overwritten_by_the_failure_note(self):
        ado = self.ado(threads=[summary_thread(OLD_HEAD)])
        self.failing(ado, post=True)
        self.assertEqual((ado.summary_threads, ado.updated), ([], []))

    def test_strict_mode_reports_the_failure(self):
        self.assertEqual(self.failing(self.ado(), strict=True, post=True), 1)

    def test_a_dry_run_posts_no_failure_note(self):
        ado = self.ado()
        self.failing(ado, post=False)
        self.assertEqual(ado.summary_threads, [])


class SeveralRepositoriesTests(RunTestCase):
    """The reviewer takes the repository from the pull request, so one pipeline can serve several repositories."""

    def test_every_read_and_write_goes_to_the_repository_the_pull_request_is_in(self):
        for repo_id in ("repo-a", "repo-b"):
            with self.subTest(repo=repo_id):
                ado = self.ado(pr={"repository": {"id": repo_id, "name": f"Service {repo_id}"}},
                               threads=[summary_thread(OLD_HEAD)], linked=[7],
                               work_items={7: story_item(7, "User Story", "story", criteria="AC-1 x")})
                code, _, _ = self.execute(ado, model_reply(finding(FILE, 15, "SEC-2")), post=True)
                self.assertEqual(code, 0)
                self.assertIsNone(ado.lookup_repo, "the pull request is looked up by its number alone")
                self.assertEqual(ado.repos_used, {repo_id})
                self.assertEqual((len(ado.inline), len(ado.updated)), (1, 1))

    def test_the_pipeline_files_do_not_pin_a_repository(self):
        for name in ("azure-pipelines-ai-review.yml",):
            self.assertNotIn("ADO_REPO", (support.ROOT / name).read_text(encoding="utf-8"),
                             "setting ADO_REPO would make one pipeline serve one repository only")


class MainTests(unittest.TestCase):
    """main() wires the settings, the Azure DevOps client and the flow together."""

    def run_main(self, ado, argv=(), reply=None, **env):
        with support.isolated_env(KNOWLEDGE_DIR=str(FIXTURE), **env), \
                mock.patch.object(rev, "AdoClient", return_value=ado), \
                mock.patch.object(rev, "call_model", return_value=reply or model_reply(finding(FILE, 15, "SEC-2"))), \
                contextlib.redirect_stdout(io.StringIO()):
            return rev.main(list(argv))

    def test_a_normal_run(self):
        ado = FakeAdo(source={FILE: JAVA})
        self.assertEqual(self.run_main(ado, AI_REVIEW_POST="1"), 0)
        self.assertEqual(len(ado.inline), 1)

    def test_the_dry_run_flag_beats_the_environment(self):
        ado = FakeAdo(source={FILE: JAVA})
        self.assertEqual(self.run_main(ado, ["--dry-run"], AI_REVIEW_POST="1"), 0)
        self.assertEqual((ado.inline, ado.summary_threads), ([], []))

    def test_a_pull_request_that_cannot_be_read_does_not_fail_the_pipeline_unless_strict(self):
        class Unreadable(FakeAdo):
            def get_pr(self, pr_id, repo):
                raise rev.AdoError("ADO 404")

        self.assertEqual(self.run_main(Unreadable()), 0)
        self.assertEqual(self.run_main(Unreadable(), AI_REVIEW_STRICT="1"), 1)

    def test_a_configuration_error_is_always_an_error(self):
        with support.empty_env():
            self.assertEqual(rev.main([]), 2)


if __name__ == "__main__":
    unittest.main()
