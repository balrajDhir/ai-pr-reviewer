"""Inline threads across pushes, and the summary comment."""
import unittest

import support
from support import FakeAdo, ai_thread, make_config

rev = support.reviewer()
FILE = "/src/A.java"
HEAD = "c" * 40


def find(line, rule, severity="major", file=FILE, message="problem", suggestion="fix"):
    return rev.Finding(file, line, severity, rule, rule, message, suggestion)


class LoadThreadsTests(unittest.TestCase):
    def test_only_threads_with_our_marker_are_ours(self):
        threads = [ai_thread(1, "SEC-2", 15, "active"), ai_thread(2, "LOG-1", 16, "wontFix"),
                   {"id": 3, "comments": [{"id": 1, "content": "a person wrote this"}]},
                   {**ai_thread(4, "X-1", 3), "isDeleted": True},
                   {"id": 5, "comments": [{"id": 1, "content": "x " + support.marker("ERR-1", 4), "isDeleted": True}]}]
        found = rev.load_ai_threads(threads)
        self.assertEqual([(t.thread_id, t.rule, t.line, t.status, t.file) for t in found],
                         [(1, "SEC-2", 15, "active", FILE), (2, "LOG-1", 16, "wontFix", FILE)])

    def test_a_missing_status_means_active(self):
        thread = ai_thread(1, "A-1", 1)
        del thread["status"]
        self.assertEqual(rev.load_ai_threads([thread])[0].status, "active")


class RenderInlineTests(unittest.TestCase):
    def test_the_comment_states_the_rule_the_fix_and_how_to_give_feedback(self):
        body = rev.render_inline(find(15, "SEC-2"))
        self.assertIn("**[major] SEC-2**", body)
        self.assertIn("**Suggested fix:** fix", body)
        self.assertIn("/ai wrong", body)
        self.assertIn("/ai good", body)
        match = rev.FINDING_RE.search(body)
        self.assertEqual((match.group(1), match.group(2)), ("SEC-2", "15"))

    def test_findings_without_a_rule_say_general_best_practice(self):
        self.assertIn("general best practice", rev.render_inline(find(3, "general")))

    def test_the_fix_is_optional(self):
        self.assertNotIn("Suggested fix", rev.render_inline(find(3, "X-1", suggestion="")))


class SyncInlineTests(unittest.TestCase):
    def sync(self, findings, threads, ado=None, **config):
        ado = ado or FakeAdo()
        stats = rev.sync_inline(ado, make_config(**config), "R", HEAD, findings, rev.load_ai_threads(threads),
                                {FILE: ["code line"] * 30})
        return stats, ado

    def test_the_full_lifecycle(self):
        threads = [ai_thread(1, "SEC-2", 13, "active"),       # same issue, moved two lines: kept
                   ai_thread(2, "OLD-1", 20, "active"),       # no longer reported: closed
                   ai_thread(3, "LOG-1", 16, "wontFix"),      # a person decided: untouched
                   ai_thread(4, "COR-1", 17, "fixed"),        # we closed it, but it is back: reopened
                   ai_thread(5, "ERR-1", 18, "closed")]       # gone, already closed: untouched
        findings = [find(15, "SEC-2"), find(16, "LOG-1"), find(17, "COR-1"), find(9, "DES-2")]
        stats, ado = self.sync(findings, threads)
        self.assertEqual((stats.created, stats.kept, stats.resolved, stats.reopened), (1, 3, 1, 1))
        self.assertEqual([i["line"] for i in ado.inline], [9])
        self.assertIn((2, "fixed"), ado.statuses)
        self.assertIn((4, "active"), ado.statuses)
        touched = {thread_id for thread_id, _ in ado.replies} | {thread_id for thread_id, _ in ado.statuses}
        self.assertEqual(touched, {2, 4})                       # threads 1, 3 and 5 were left alone

    def test_the_thread_is_anchored_to_the_line_with_its_length(self):
        _, ado = self.sync([find(3, "X-1")], [])
        self.assertEqual((ado.inline[0]["path"], ado.inline[0]["line"], ado.inline[0]["length"]), (FILE, 3, len("code line")))

    def test_the_open_thread_limit_sends_the_rest_to_the_summary(self):
        stats, ado = self.sync([find(1, "A-1"), find(2, "B-1"), find(3, "C-1")], [], max_inline=2)
        self.assertEqual(stats.created, 2)
        self.assertEqual([f.rule for f in stats.overflow], ["C-1"])

    def test_existing_open_threads_count_against_the_limit(self):
        stats, _ = self.sync([find(1, "A-1"), find(2, "B-1")], [ai_thread(1, "A-1", 1)], max_inline=1)
        self.assertEqual((stats.kept, stats.created, len(stats.overflow)), (1, 0, 1))

    def test_a_thread_that_cannot_be_created_does_not_stop_the_others(self):
        class Flaky(FakeAdo):
            def create_file_thread(self, repo, pr_id, content, path, line, length):
                if line == 2:
                    raise rev.AdoError("boom")
                super().create_file_thread(repo, pr_id, content, path, line, length)

        stats, ado = self.sync([find(1, "A-1"), find(2, "B-1"), find(3, "C-1")], [], ado=Flaky())
        self.assertEqual((stats.created, [f.rule for f in stats.failed]), (2, ["B-1"]))

    def test_a_failure_to_close_or_reopen_is_not_fatal(self):
        class Broken(FakeAdo):
            def set_thread_status(self, *a):
                raise rev.AdoError("boom")

        stats, _ = self.sync([find(17, "COR-1")], [ai_thread(1, "COR-1", 17, "fixed"), ai_thread(2, "OLD-1", 3)], ado=Broken())
        self.assertEqual((stats.reopened, stats.resolved), (0, 0))

    def test_findings_in_a_different_file_are_not_the_same_issue(self):
        stats, _ = self.sync([find(15, "SEC-2", file="/src/B.java")], [ai_thread(1, "SEC-2", 15, file=FILE)])
        self.assertEqual((stats.created, stats.resolved), (1, 1))


class SummaryTests(unittest.TestCase):
    def review(self, findings=(), criteria=(), summary="The change is risky."):
        return rev.Review(summary, list(criteria), list(findings))

    def build(self, review, raw="", stats=None, unattached=(), has_story=True, finish="stop", diff=None, context=("standards-java",),
              total=None, **config):
        diff = diff or rev.DiffResult(included=["/a.java"])
        total = len(review.findings) if (review and total is None) else (total or 0)
        return rev.build_summary(review, raw, HEAD, make_config(**config), diff, {"prompt_tokens": 5, "completion_tokens": 2},
                                 has_story, finish, list(unattached), stats or rev.SyncStats(created=2, kept=1), total,
                                 list(context))

    def test_the_main_parts(self):
        criteria = [{"id": "AC-1", "criterion": "Refund shipped items", "verdict": "missing", "evidence": "no check | none"}]
        body = self.build(self.review([find(15, "SEC-2"), find(9, "X-1", "minor")], criteria))
        self.assertIn("## AI review", body)
        self.assertIn("The change is risky.", body)
        self.assertIn("| AC-1: Refund shipped items | Missing | no check \\| none |", body)
        self.assertIn("2 finding(s): 1 major, 1 minor.", body)
        self.assertIn("Inline threads: 2 new, 1 still tracked, 0 closed.", body)
        self.assertIn("context standards-java", body)
        self.assertIn("tokens 5/2", body)
        self.assertTrue(body.rstrip().endswith(f"<!-- ai-review:summary sha={HEAD} -->"))
        self.assertEqual(rev.MARKER_RE.search(body).group(1), HEAD)

    def test_no_findings_and_no_story(self):
        body = self.build(self.review(), has_story=False)
        self.assertIn("No findings.", body)
        self.assertIn("No linked work item.", body)
        self.assertIn("used the standards only", body)

    def test_unattached_findings_are_listed_with_their_place(self):
        unattached = [(find(0, "DES-1", file="/src/B.java", message="layering"), "no single changed line")]
        body = self.build(self.review([find(1, "A-1")]), unattached=unattached)
        self.assertIn("Findings not attached to a line", body)
        self.assertIn("**[major]** `/src/B.java` DES-1: layering Fix: fix", body)

    def test_inline_comments_can_be_switched_off(self):
        body = self.build(self.review([find(1, "A-1")]), inline=False)
        self.assertNotIn("Inline threads", body)

    def test_text_that_is_not_json_is_shown_as_written(self):
        body = self.build(None, raw="## Summary\nplain answer")
        self.assertIn("plain answer", body)
        self.assertNotIn("Acceptance criteria", body)

    def test_limits_that_were_hit_are_stated(self):
        diff = rev.DiffResult(included=["/a.java"], skipped=[("/big.java", "size limit: not reviewed")])
        body = self.build(self.review(), diff=diff, finish="length")
        self.assertIn("`/big.java`", body)
        self.assertIn("cut off", body)

    def test_the_comment_never_exceeds_the_size_limit(self):
        body = self.build(self.review(summary="x" * 100000))
        self.assertLess(len(body), rev.MAX_COMMENT_CHARS)
        self.assertIn("ai-review:summary", body)                       # the marker survives truncation


class SummaryCommentTests(unittest.TestCase):
    def test_find_existing_reads_the_reviewed_commit(self):
        threads = [{"id": 4, "comments": [{"id": 9, "content": f"## AI review\n<!-- ai-review:summary sha={HEAD} -->"}]},
                   {"id": 5, "comments": [{"id": 1, "content": "human"}]}]
        self.assertEqual(rev.find_existing(threads), (4, 9, HEAD))
        self.assertIsNone(rev.find_existing([threads[1]]))
        threads[0]["comments"][0]["isDeleted"] = True
        self.assertIsNone(rev.find_existing(threads))

    def test_upsert_creates_then_updates(self):
        ado = FakeAdo()
        self.assertEqual(rev.upsert_comment(ado, "R", 1, "first", None), "created")
        self.assertEqual(rev.upsert_comment(ado, "R", 1, "second", (4, 9, HEAD)), "updated")
        self.assertEqual((ado.summary_threads, ado.updated), (["first"], ["second"]))


if __name__ == "__main__":
    unittest.main()
