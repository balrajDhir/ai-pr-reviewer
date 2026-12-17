"""The shipped example standards (knowledge-templates/examples): well formed, namespaced, scoped and small enough."""
import contextlib
import io
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support
from support import AI_DIR, FakeAdo, make_config, model_reply

rev = support.reviewer()
EXAMPLES = AI_DIR / "knowledge-templates" / "examples"
STANDARDS = sorted((EXAMPLES / "standards").glob("*.md"))
LANGUAGES = {"python": "PY", "csharp": "CS", "typescript": "TS"}
RULE = re.compile(r"^- \*\*([A-Z][A-Z0-9]*)-(\d+)\*\*\s*\((major|minor|nit)\)\s+(.+)$")


def rules_of(path):
    meta, body = rev.parse_front_matter(path.read_text(encoding="utf-8"))
    return meta, [line for line in body.splitlines() if line.startswith("- **")]


class ExampleFileTests(unittest.TestCase):
    def test_the_expected_files_exist(self):
        self.assertEqual({p.stem for p in STANDARDS}, {"general", "python", "csharp", "typescript", "sql"})
        self.assertTrue((EXAMPLES / "adr" / "014-outbox.md").exists())

    def test_front_matter_is_complete(self):
        for path in STANDARDS:
            with self.subTest(file=path.name):
                meta, _ = rules_of(path)
                self.assertEqual(meta.get("status"), "accepted")
                self.assertTrue(meta.get("applies_to"), "every example is scoped to the files it is about")
                self.assertTrue(meta.get("priority", "").isdigit())
                self.assertTrue(meta.get("description"))

    def test_every_rule_is_well_formed(self):
        for path in STANDARDS:
            _, lines = rules_of(path)
            self.assertGreater(len(lines), 5, path.name)
            for line in lines:
                with self.subTest(file=path.name, rule=line[:30]):
                    match = RULE.match(line)
                    self.assertIsNotNone(match, "rule must look like: - **ID-1** (major) text.")
                    text = match.group(4)
                    self.assertTrue(text.endswith("."), "rules end with a full stop")
                    self.assertLess(len(line), 400, "a rule is one checkable statement, not a paragraph")

    def test_each_file_has_its_own_id_prefix_numbered_without_gaps(self):
        seen = set()
        for path in STANDARDS:
            _, lines = rules_of(path)
            ids = [RULE.match(line).groups()[:2] for line in lines]
            prefixes = {prefix for prefix, _ in ids}
            with self.subTest(file=path.name):
                self.assertEqual(len(prefixes), 1, f"{path.name} mixes id prefixes {prefixes}")
                self.assertEqual([int(n) for _, n in ids], list(range(1, len(ids) + 1)))
            self.assertFalse(prefixes & seen, f"prefix {prefixes} is used by two files")
            seen |= prefixes
        for name, prefix in LANGUAGES.items():
            self.assertIn(prefix, seen, name)

    def test_ids_do_not_clash_with_each_other_or_with_the_java_standards(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(AI_DIR / "standards-java.md", Path(d) / "standards-java.md")
            for path in STANDARDS:
                shutil.copy(path, Path(d) / f"standards-{path.name}")
            result = subprocess.run([sys.executable, str(AI_DIR / "knowledge_check.py"), "--dir", d, "--max-chars", "100000"],
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("is defined", result.stdout)


class ScopingAndSizeTests(unittest.TestCase):
    def meta(self, name):
        return rules_of(EXAMPLES / "standards" / f"{name}.md")[0]

    def globs(self, name):
        return {g.strip() for g in self.meta(name)["applies_to"].split(",")}

    def test_the_language_files_never_overlap(self):
        names = ["python", "csharp", "typescript", "sql"]
        for i, first in enumerate(names):
            for second in names[i + 1:]:
                self.assertFalse(self.globs(first) & self.globs(second), f"{first} and {second} share a file type")

    def test_the_general_file_covers_the_languages_but_not_java_sql_or_documentation(self):
        general = self.globs("general")
        for language in ("python", "csharp", "typescript"):
            self.assertTrue(self.globs(language) <= general, f"general must cover everything {language} covers")
        for excluded in ("*.java", "*.sql", "*.md", "*.yml", "*.json"):
            self.assertNotIn(excluded, general)

    def test_the_general_rules_come_before_the_language_rules(self):
        general = int(self.meta("general")["priority"])
        for language in LANGUAGES:
            self.assertGreater(general, int(self.meta(language)["priority"]))

    def test_sizes_leave_room_in_the_default_budget(self):
        sizes = {p.stem: len(rev.parse_front_matter(p.read_text(encoding="utf-8"))[1].strip()) for p in STANDARDS}
        for language in LANGUAGES:
            self.assertLess(sizes["general"] + sizes[language], 14000, language)
        # a pull request in three languages must still fit the default 24000 characters
        self.assertLess(sizes["general"] + sum(sizes[name] for name in LANGUAGES), 24000)

    def test_a_real_pull_request_loads_the_right_files(self):
        def ids(paths):
            return [d.id for d in rev.load_knowledge_docs(EXAMPLES, 24000, paths=paths, added_text="x = 1")]

        self.assertEqual(ids(["/a.py"]), ["standards/general", "standards/python"])
        self.assertEqual(ids(["/a.cs"]), ["standards/general", "standards/csharp"])
        self.assertEqual(ids(["/a.tsx", "/b.js"]), ["standards/general", "standards/typescript"])
        self.assertEqual(ids(["/db/a.sql"]), ["standards/sql"])
        self.assertEqual(ids(["/A.java"]), [])
        self.assertEqual(ids(["/README.md"]), [])

    def test_the_documents_the_reviewer_scans_are_not_affected_by_the_examples(self):
        """The examples sit in knowledge-templates, which is never scanned, so shipping them changes nothing by default."""
        found = {doc_id for _, doc_id, _ in rev.discover_knowledge(AI_DIR)}
        self.assertFalse([d for d in found if "examples" in d or d.startswith("standards/")], found)


class DocumentedStepsTests(unittest.TestCase):
    """What docs/06 tells a Python team to do: copy general.md and python.md into a standards folder."""

    def review(self, files, copy):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "standards").mkdir()
            for name in copy:
                shutil.copy(EXAMPLES / "standards" / f"{name}.md", Path(d) / "standards" / f"{name}.md")
            ado, prompts = FakeAdo(source=files), []
            reply = lambda cfg, prompt: prompts.append(prompt) or model_reply()
            with mock.patch.object(rev, "call_model", side_effect=reply), contextlib.redirect_stdout(io.StringIO()):
                rev.run(make_config(knowledge_dir=d, post=True), ado)
        return prompts[0], ado.summary

    def test_a_python_team_gets_the_general_and_python_rules_and_nothing_else(self):
        prompt, summary = self.review({"/app/orders.py": "def total(items=[]):\n    return sum(items)\n"}, ["general", "python"])
        for wanted in ("**GEN-1**", "**PY-2**", "**GEN-11**"):
            self.assertIn(wanted, prompt)
        for unwanted in ("**CS-1**", "**TS-1**", "**SQL-1**", "**JAV-1**"):
            self.assertNotIn(unwanted, prompt)
        self.assertIn("context standards/general, standards/python", summary)

    def test_the_same_files_stay_out_of_a_pull_request_in_another_language(self):
        prompt, summary = self.review({"/src/Orders.cs": "class A { }\n"}, ["general", "python"])
        self.assertNotIn("**PY-2**", prompt)
        self.assertIn("standards/general", summary)                      # the general rules still apply to C#, the Python file does not


if __name__ == "__main__":
    unittest.main()
