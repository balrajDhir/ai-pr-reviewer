"""The documentation must match the code: links, anchors, settings, command-line flags and file names."""
import re
import unittest
from pathlib import Path

import support
from support import AI_DIR, ROOT

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache"}
MARKDOWN = sorted(p for p in ROOT.rglob("*.md") if not SKIP_DIRS & set(p.relative_to(ROOT).parts))
DOCS = sorted(p for p in (ROOT / "docs").glob("*.md") if p.name != "README.md")

CODE_FILES = [*AI_DIR.rglob("*.py"), ROOT / "azure-pipelines-ai-review.yml", ROOT / "azure-pipelines-ai-feedback.yml",
              ROOT / ".env.example", ROOT / ".github" / "workflows" / "ci.yml"]
CODE_TEXT = "\n".join(p.read_text(encoding="utf-8") for p in CODE_FILES)


def strip_fences(text):
    """Remove fenced code blocks (``` ... ```)."""
    return re.sub(r"^```.*?^```[^\n]*$", "", text, flags=re.S | re.M)


def slug(heading):
    """GitHub's anchor for a heading: lower case, punctuation removed, spaces turned into dashes."""
    text = re.sub(r"[`*_]", "", heading.strip().lower())
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", text))


def anchors(path):
    return {slug(m.group(1)) for m in re.finditer(r"^#{1,6}\s+(.+?)\s*#*\s*$", strip_fences(path.read_text(encoding="utf-8")), re.M)}


class LinkTests(unittest.TestCase):
    def test_every_relative_link_and_anchor_points_somewhere(self):
        problems = []
        for path in MARKDOWN:
            text = strip_fences(path.read_text(encoding="utf-8"))
            for match in re.finditer(r"(?<!\!)\[[^\]]*\]\(([^)\s]+)\)", text):
                target = match.group(1)
                if re.match(r"^[a-z][a-z0-9+.-]*:", target):                       # http:, https:, mailto:
                    continue
                file_part, _, anchor = target.partition("#")
                destination = (path.parent / file_part).resolve() if file_part else path
                label = f"{path.relative_to(ROOT)} -> {target}"
                if not destination.exists():
                    problems.append(f"{label}: no such file")
                elif anchor and destination.suffix == ".md" and anchor not in anchors(destination):
                    problems.append(f"{label}: no such heading")
        self.assertEqual(problems, [])

    def test_every_page_is_listed_in_the_index_and_the_readme(self):
        index = (ROOT / "docs" / "README.md").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for page in DOCS:
            self.assertIn(f"]({page.name}", index, f"{page.name} is missing from docs/README.md")
            self.assertIn(f"docs/{page.name}", readme, f"{page.name} is missing from README.md")

    def test_code_fences_are_closed(self):
        for path in MARKDOWN:
            fences = re.findall(r"^```", path.read_text(encoding="utf-8"), re.M)
            self.assertEqual(len(fences) % 2, 0, f"{path.relative_to(ROOT)} has an unclosed code fence")


class ContentTests(unittest.TestCase):
    def all_text(self):
        return "\n".join(p.read_text(encoding="utf-8") for p in MARKDOWN)

    def test_every_setting_the_docs_mention_exists_in_the_code(self):
        names = set(re.findall(r"\b(?:AZURE_OPENAI|AI_REVIEW|MAX|KNOWLEDGE|ADO|SYSTEM)_[A-Z0-9_]*[A-Z0-9]\b", self.all_text()))
        self.assertGreater(len(names), 10)
        missing = sorted(n for n in names if n not in CODE_TEXT)
        self.assertEqual(missing, [], "documented settings that no code reads")

    def test_every_command_line_flag_the_docs_mention_exists_in_the_code(self):
        flags = set(re.findall(r"(?<![\w-])--[a-z][a-z0-9]*(?:-[a-z0-9]+)*", self.all_text()))
        self.assertGreater(len(flags), 10)
        missing = sorted(f for f in flags if f not in CODE_TEXT and f != "--help")
        self.assertEqual(missing, [], "documented flags that no tool defines")

    def test_every_file_the_docs_name_exists(self):
        root_files = {"README.md", "LICENSE", "SECURITY.md", "CONTRIBUTING.md", "CHANGELOG.md", ".env.example",
                      "requirements-dev.txt", "pyproject.toml", "azure-pipelines-ai-review.yml",
                      "azure-pipelines-ai-feedback.yml", "ai-review/standards-java.md"}
        to_be_created = {"ai-review/adr/014-outbox.md"}                              # a step in the worked example
        missing = []
        for path in MARKDOWN:
            for span in re.findall(r"`([^`\n]+)`", strip_fences(path.read_text(encoding="utf-8"))):
                span = span.strip().rstrip("/")
                if span in to_be_created or re.search(r"[*<>\s]|\.\.\.", span):
                    continue
                known_prefix = span.startswith(("ai-review/", "docs/", "tests/", ".github/", "eval/", "knowledge-templates/"))
                if known_prefix or span in root_files:
                    if not any((base / span).exists() for base in (ROOT, AI_DIR)):
                        missing.append(f"{path.relative_to(ROOT)}: {span}")
        self.assertEqual(missing, [])

    def test_every_variable_in_the_pipeline_page_reaches_the_script(self):
        page = (ROOT / "docs" / "05-set-up-the-pipeline.md").read_text(encoding="utf-8")
        names = re.findall(r"^\| `([A-Z][A-Z0-9_]+)` \|", page, re.M)
        self.assertGreater(len(names), 8)
        yaml_text = (ROOT / "azure-pipelines-ai-review.yml").read_text(encoding="utf-8")
        unmapped = [n for n in names if f"{n}: $({n})" not in yaml_text]
        self.assertEqual(unmapped, [], "documented pipeline variables that the YAML does not pass to the script")

    def test_the_documented_variables_have_the_defaults_the_code_uses(self):
        rev = support.reviewer()
        import argparse
        with support.isolated_env():
            cfg = rev.Config.from_env(argparse.Namespace(post=False, dry_run=False, force=False, out=None))
        page = (ROOT / "docs" / "05-set-up-the-pipeline.md").read_text(encoding="utf-8")
        for name, default in (("MAX_CONTEXT_CHARS", cfg.max_context_chars), ("MAX_DIFF_CHARS", cfg.max_diff_chars),
                              ("MAX_FILE_CHARS", cfg.max_file_chars), ("MAX_INLINE_COMMENTS", cfg.max_inline),
                              ("AZURE_OPENAI_TEMPERATURE", cfg.temperature), ("AZURE_OPENAI_API_VERSION", cfg.api_version)):
            row = re.search(rf"^\| `{name}` \| `([^`]+)`", page, re.M)
            self.assertIsNotNone(row, name)
            self.assertEqual(row.group(1), str(default), f"{name}: the page and the code disagree")

    def test_the_rule_counts_in_the_examples_table_match_the_files(self):
        page = (ROOT / "docs" / "06-write-your-standards.md").read_text(encoding="utf-8")
        rows = re.findall(r"^\| `(\w+)\.md` \|.*\| (\d+) \|$", page, re.M)
        self.assertEqual({name for name, _ in rows}, {"general", "python", "csharp", "typescript", "sql"})
        for name, count in rows:
            text = (AI_DIR / "knowledge-templates" / "examples" / "standards" / f"{name}.md").read_text(encoding="utf-8")
            self.assertEqual(int(count), len(re.findall(r"^- \*\*[A-Z]+-\d+\*\*", text, re.M)), name)


if __name__ == "__main__":
    unittest.main()
