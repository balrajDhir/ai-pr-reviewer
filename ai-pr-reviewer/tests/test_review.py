"""The model's answer: parsing, placing findings on real changed lines, and reading the user story."""
import json
import unittest
from unittest import mock

import support
from support import FakeAdo, finding, make_config, model_json, model_reply, story_item

rev = support.reviewer()
FILE = "/src/RefundService.java"


class ParseReviewTests(unittest.TestCase):
    def parse(self, findings, **kw):
        return rev.parse_review(model_json(findings, **kw))

    def test_a_fenced_answer_is_accepted(self):
        review = rev.parse_review("```json\n" + model_json([finding()]) + "\n```")
        self.assertEqual(len(review.findings), 1)

    def test_fields_are_normalised(self):
        review = self.parse([finding(line="L15", rule="SEC-2, DAT-1", severity="MAJOR"),
                             finding(line=3, rule="sec-9", severity="weird", message="m2"),
                             finding(line=4, rule="general best practice", message="m3")])
        by_message = {f.message: f for f in review.findings}
        first = [f for f in review.findings if f.line == 15][0]
        self.assertEqual((first.line, first.severity, first.rule, first.rule_id), (15, "major", "SEC-2", "SEC-2, DAT-1"))
        self.assertEqual((by_message["m2"].severity, by_message["m2"].rule), ("minor", "SEC-9"))
        self.assertEqual(by_message["m3"].rule, "general")

    def test_duplicates_and_empty_messages_are_dropped(self):
        review = self.parse([finding(line=5, message="a"), finding(line=5, message="b"), finding(message=""),
                             finding(line=6, rule="LOG-1")])
        self.assertEqual(sorted((f.line, f.rule) for f in review.findings), [(5, "SEC-2"), (6, "LOG-1")])

    def test_findings_are_sorted_by_severity_then_place(self):
        review = self.parse([finding(line=9, severity="nit", rule="N-1"), finding(line=8, severity="minor", rule="M-1"),
                             finding(line=7, severity="major", rule="J-2"), finding(line=2, severity="major", rule="J-1")])
        self.assertEqual([f.rule for f in review.findings], ["J-1", "J-2", "M-1", "N-1"])

    def test_criteria_and_summary(self):
        review = self.parse([], criteria=[{"id": "AC-1", "verdict": "Missing"}, "junk"], summary="  Good.  ")
        self.assertEqual(review.criteria, [{"id": "AC-1", "verdict": "Missing"}])
        self.assertEqual(review.summary, "Good.")

    def test_unusable_answers_raise_value_error(self):
        for bad in ("not json", "[1, 2]", "", "null"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    rev.parse_review(bad)


class PlacementTests(unittest.TestCase):
    def diff(self, added=(9, 15, 16, 17, 18), path=FILE):
        return rev.DiffResult(included=[path], added={path: set(added)}, line_text={path: ["x"] * 30})

    def make(self, file=FILE, line=15, rule="SEC-2", severity="major"):
        return rev.Finding(file, line, severity, rule, rule, "m", "s")

    def test_resolve_path(self):
        known = ["/src/A.java", "/src/b/B.java", "/lib/B.java"]
        self.assertEqual(rev.resolve_path("/src/A.java", known), "/src/A.java")
        self.assertEqual(rev.resolve_path("A.java", known), "/src/A.java")
        self.assertEqual(rev.resolve_path("src/b/B.java", known), "/src/b/B.java")
        self.assertIsNone(rev.resolve_path("B.java", known))              # ambiguous
        self.assertIsNone(rev.resolve_path("Z.java", known))

    def test_snap_line(self):
        added = {9, 15, 16}
        self.assertEqual(rev.snap_line(15, added), 15)
        self.assertEqual(rev.snap_line(13, added), 15)                    # within the window
        self.assertEqual(rev.snap_line(12, added), 9)
        self.assertIsNone(rev.snap_line(40, added))
        self.assertIsNone(rev.snap_line(0, added))

    def test_findings_are_split_into_attachable_and_not(self):
        found = [self.make(line=16, rule="LOG-1"), self.make(line=15), self.make(file="/src/Other.java", rule="X-1"),
                 self.make(line=0, rule="DES-1"), self.make(file="RefundService.java", line=14, rule="Y-1", severity="minor")]
        placeable, unattached = rev.place_findings(found, self.diff())
        self.assertEqual([(f.rule, f.file, f.line) for f in placeable],
                         [("SEC-2", FILE, 15), ("LOG-1", FILE, 16), ("Y-1", FILE, 15)])       # corrected path and line, sorted
        self.assertEqual({f.rule: why for f, why in unattached},
                         {"X-1": "file not in the reviewed diff", "DES-1": "no single changed line"})


class StoryTests(unittest.TestCase):
    def test_a_task_brings_its_parent_story(self):
        ado = FakeAdo(linked=[10], work_items={
            10: story_item(10, "Task", "the task", parent=7),
            7: story_item(7, "User Story", "the story", description="<p>Why</p>", criteria="<li>AC-1 a</li><li>AC-2 b</li>")})
        items = rev.collect_story(ado, "R", 1)
        self.assertEqual([(i.id, i.kind) for i in items], [(10, "Task"), (7, "User Story")])
        self.assertEqual(items[1].criteria, "- AC-1 a\n- AC-2 b")
        self.assertIn("Description: Why", items[1].render())

    def test_only_tasks_walk_up_and_items_are_not_repeated(self):
        ado = FakeAdo(linked=[10, 11, 7], work_items={
            10: story_item(10, "Task", "t1", parent=7), 11: story_item(11, "Task", "t2", parent=7),
            7: story_item(7, "User Story", "s", parent=1), 1: story_item(1, "Epic", "e")})
        self.assertEqual([i.id for i in rev.collect_story(ado, "R", 1)], [10, 7, 11])      # the story is listed once; no epic
        bug = FakeAdo(linked=[5], work_items={5: story_item(5, "Bug", "b", parent=7), 7: story_item(7)})
        self.assertEqual([i.id for i in rev.collect_story(bug, "R", 1)], [5])                # a bug is not walked up

    def test_missing_criteria_are_stated_and_long_text_is_capped(self):
        item = rev.WorkItem(1, "User Story", "t", "", "")
        self.assertIn("not provided", item.render())
        self.assertLessEqual(len(rev.WorkItem(1, "User Story", "t", "x" * 10000, "y").render()), rev.MAX_STORY_CHARS)


class RunReviewTests(unittest.TestCase):
    docs = [rev.KnowledgeDoc("standards-x", "standards", "- **X-1** (major) rule")]

    def test_the_prompt_holds_story_rules_and_diff_and_the_answer_is_parsed(self):
        seen = []

        def fake(cfg, prompt):
            seen.append(prompt)
            return model_reply(finding())

        outcome = rev.run_review(make_config(), "the story", self.docs, "the diff", call=fake)
        self.assertEqual(len(outcome.review.findings), 1)
        self.assertEqual(outcome.finish, "stop")
        for part in ("the story", "X-1", "the diff"):
            self.assertIn(part, seen[0])

    def test_text_that_is_not_json_is_kept_for_the_summary(self):
        outcome = rev.run_review(make_config(), "s", self.docs, "d", call=lambda c, p: ("plain words", {}, "stop"))
        self.assertIsNone(outcome.review)
        self.assertEqual(outcome.raw_text, "plain words")

    def test_the_real_model_call_is_used_by_default(self):
        with mock.patch.object(rev, "call_model", return_value=model_reply()) as call:
            rev.run_review(make_config(), "s", self.docs, "d")
        self.assertEqual(call.call_count, 1)
        self.assertEqual(len(call.call_args[0]), 2)                       # (cfg, prompt): one agent, one prompt

    def test_the_model_request(self):
        """call_model sends one system prompt and the user prompt, with the configured options."""
        sent = {}

        class FakeClient:
            def __init__(self, **options):
                sent["options"] = options
                self.chat = mock.Mock()
                self.chat.completions.create = self.create

            def create(self, **request):
                sent["request"] = request
                message = mock.Mock(content=" {\"summary\": \"s\"} ")
                return mock.Mock(choices=[mock.Mock(message=message, finish_reason="stop")],
                                 usage=mock.Mock(prompt_tokens=11, completion_tokens=3))

        fake_module = mock.Mock(AzureOpenAI=FakeClient)
        with mock.patch.dict("sys.modules", {"openai": fake_module}):
            text, usage, finish = rev.call_model(make_config(), "user prompt")
        self.assertEqual((text, usage, finish), ('{"summary": "s"}', {"prompt_tokens": 11, "completion_tokens": 3}, "stop"))
        self.assertEqual(sent["options"]["azure_endpoint"], "https://example.openai.azure.com/")
        self.assertEqual(sent["options"]["api_key"], "key")
        self.assertEqual(sent["request"]["model"], "deployment")
        self.assertEqual([m["role"] for m in sent["request"]["messages"]], ["system", "user"])
        self.assertEqual(sent["request"]["response_format"], {"type": "json_object"})
        self.assertEqual(sent["request"]["temperature"], 0.1)

    def test_temperature_and_json_mode_can_be_switched_off(self):
        sent = {}

        class FakeClient:
            def __init__(self, **options):
                self.chat = mock.Mock()
                self.chat.completions.create = lambda **request: sent.update(request) or mock.Mock(
                    choices=[mock.Mock(message=mock.Mock(content="x"), finish_reason="stop")], usage=None)

        with mock.patch.dict("sys.modules", {"openai": mock.Mock(AzureOpenAI=FakeClient)}):
            rev.call_model(make_config(temperature=None, json_mode=False), "p")
        self.assertNotIn("temperature", sent)
        self.assertNotIn("response_format", sent)

    def test_an_empty_model_answer_is_an_error(self):
        class FakeClient:
            def __init__(self, **options):
                self.chat = mock.Mock()
                self.chat.completions.create = lambda **r: mock.Mock(
                    choices=[mock.Mock(message=mock.Mock(content=None), finish_reason="content_filter")], usage=None)

        with mock.patch.dict("sys.modules", {"openai": mock.Mock(AzureOpenAI=FakeClient)}):
            with self.assertRaises(RuntimeError):
                rev.call_model(make_config(), "p")


if __name__ == "__main__":
    unittest.main()
