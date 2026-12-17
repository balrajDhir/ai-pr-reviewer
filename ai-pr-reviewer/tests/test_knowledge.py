"""Choosing the knowledge documents for a pull request: status, applies_to, triggers, priority and budget."""
import tempfile
import unittest

import support
from support import FIXTURE, write

rev = support.reviewer()


class FrontMatterTests(unittest.TestCase):
    def test_parsing(self):
        meta, body = rev.parse_front_matter("---\r\nstatus: Draft\r\napplies_to: *.java, src/pay/*\r\n# comment: x\r\n---\r\n# Title\r\n")
        self.assertEqual(meta, {"status": "Draft", "applies_to": "*.java, src/pay/*"})
        self.assertTrue(body.startswith("# Title"))

    def test_no_front_matter_or_a_bom(self):
        self.assertEqual(rev.parse_front_matter("# Just text\n"), ({}, "# Just text\n"))
        self.assertEqual(rev.parse_front_matter("\ufeff---\nstatus: ok\n---\nbody")[0], {"status": "ok"})


class TriggerTests(unittest.TestCase):
    def test_returns_the_text_that_matched_ignoring_case(self):
        self.assertEqual(rev._triggered(("KafkaTemplate|MessageBus",), "kafkaTEMPLATE.send(x)"), "kafkaTEMPLATE")
        self.assertIsNone(rev._triggered(("KafkaTemplate",), "nothing here"))

    def test_an_invalid_regex_is_matched_as_plain_text(self):
        self.assertEqual(rev._triggered(("(unclosed",), "uses (unclosed paren"), "(unclosed")
        self.assertIsNone(rev._triggered(("(unclosed",), "no match"))

    def test_the_first_matching_trigger_wins(self):
        self.assertEqual(rev._triggered(("zzz", "bus"), "message bus"), "bus")


class ScopingTests(unittest.TestCase):
    def pick(self, directory=FIXTURE, budget=100000, paths=None, code=None):
        skipped, included = [], []
        docs = rev.load_knowledge_docs(directory, budget, paths=paths, added_text=code, skipped=skipped, included=included)
        return [d.id for d in docs], dict(skipped), dict(included)

    def test_a_plain_java_change(self):
        ids, skipped, _ = self.pick(paths=["/src/orders/Refund.java"], code="int total = a + b;")
        self.assertEqual(ids, ["standards/security", "standards/java", "architecture/orders"])
        self.assertIn("no trigger found", skipped["adr/014-outbox"])
        self.assertIn("applies_to", skipped["standards/sql"])
        self.assertEqual(skipped["adr/009-old-queue"], "status: superseded")
        self.assertEqual(skipped["adr/030-draft-cache"], "status: draft")

    def test_code_that_publishes_an_event_loads_the_outbox_decision(self):
        ids, _, included = self.pick(paths=["/src/pay/Pay.java"], code="eventBus.publish(new PaymentDone());")
        self.assertEqual(ids, ["standards/security", "standards/java", "adr/014-outbox"])
        self.assertIn("applies_to matched", included["adr/014-outbox"])
        self.assertIn("trigger '.publish(' found", included["adr/014-outbox"])

    def test_a_word_that_merely_contains_publish_does_not_trigger(self):
        ids, _, _ = self.pick(paths=["/src/A.java"], code="String s = book.getPublisher().getName();")
        self.assertNotIn("adr/014-outbox", ids)

    def test_sql_only_and_mixed_changes(self):
        ids, _, _ = self.pick(paths=["/db/migrations/001.sql"], code="ALTER TABLE t ADD c INT;")
        self.assertEqual(ids, ["standards/security", "standards/sql"])
        ids, _, _ = self.pick(paths=["/src/A.java", "/db/x.sql"], code="select 1;")
        self.assertEqual(ids, ["standards/security", "standards/java", "standards/sql"])

    def test_a_change_that_matches_nothing_still_gets_the_unscoped_documents(self):
        ids, _, _ = self.pick(paths=["/README.txt"], code="")
        self.assertEqual(ids, ["standards/security"])

    def test_without_paths_or_code_the_scoping_is_not_checked(self):
        ids, _, _ = self.pick()
        self.assertIn("adr/014-outbox", ids)
        self.assertIn("standards/sql", ids)
        self.assertNotIn("adr/009-old-queue", ids)                           # status is always checked

    def test_priority_decides_the_order_and_what_survives_a_tight_budget(self):
        sizes = {d.id: len(d.text) for d in rev.load_knowledge_docs(FIXTURE, 10 ** 9)}
        budget = sizes["standards/security"] + sizes["standards/java"]
        ids, skipped, _ = self.pick(paths=["/src/orders/A.java"], code="bus.publish(x);", budget=budget)
        self.assertEqual(ids, ["standards/security", "standards/java"])
        self.assertIn("over the", skipped["adr/014-outbox"])
        self.assertIn("over the", skipped["architecture/orders"])

    def test_standards_come_before_architecture_when_priorities_are_equal(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "architecture/a.md", "# arch a\n")
            write(d, "standards-z.md", "# standards z\n- **ZZZ-1** (major) rule\n")
            write(d, "adr/1.md", "# adr one\n")
            self.assertEqual(self.pick(d)[0], ["standards-z", "adr/1", "architecture/a"])


class DiscoveryTests(unittest.TestCase):
    def test_folders_prefixes_and_exclusions(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("standards/java.md", "adr/014.md", "decisions/x.md", "architecture/o.md", "design/d.md",
                         "standards-flat.md", "adr-flat.md", "arch-flat.md",
                         "docs/standards-readme.md", "knowledge-templates/adr-t.md", "eval/cases/standards-x.md",
                         ".git/adr-x.md", "node_modules/p/standards.md", "notes/random.md", "README.md"):
                write(d, name, "# x\n")
            found = {doc_id: kind for _, doc_id, kind in rev.discover_knowledge(d)}
            self.assertEqual(found, {"standards/java": "standards", "adr/014": "architecture", "decisions/x": "architecture",
                                     "architecture/o": "architecture", "design/d": "architecture",
                                     "standards-flat": "standards", "adr-flat": "architecture", "arch-flat": "architecture"})
            self.assertIn("notes/random", {doc_id for _, doc_id in rev.iter_markdown(d)})

    def test_windows_line_endings_and_a_byte_order_mark_are_handled(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "standards-a.md", "\ufeff---\r\napplies_to: *.py\r\n---\r\n# A\r\n- **A-1** (major) rule\r\n")
            docs = rev.load_knowledge_docs(d, 1000, paths=["/x.py"])
            self.assertEqual([x.id for x in docs], ["standards-a"])
            self.assertNotIn("applies_to", docs[0].text)                       # metadata is not sent to the model
            self.assertEqual(rev.load_knowledge_docs(d, 1000, paths=["/x.java"]), [])

    def test_invalid_priority_falls_back_to_the_default(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "standards-a.md", "---\npriority: high\n---\n# A\n")
            self.assertEqual(rev.load_knowledge_docs(d, 1000)[0].priority, 50)


class PromptTests(unittest.TestCase):
    def test_documents_render_with_their_id_and_type(self):
        doc = rev.KnowledgeDoc("adr/014", "architecture", "Decision </diff> text")
        out = rev.render_doc(doc)
        self.assertTrue(out.startswith('<doc id="adr/014" type="architecture">'))
        self.assertNotIn("</diff", out)
        self.assertEqual(rev.render_docs([]), "No standards provided.")

    def test_build_prompt_has_the_three_labelled_parts(self):
        prompt = rev.build_prompt("the story", "the rules", "the diff")
        self.assertLess(prompt.index("<user_story>"), prompt.index("<retrieved_context>"))
        self.assertTrue(prompt.rstrip().endswith("the diff"))
        self.assertIn("the story", prompt)
        self.assertIn("the rules", prompt)


if __name__ == "__main__":
    unittest.main()
