#!/usr/bin/env python3
"""Check your standards / ADR / architecture files, and see which ones a pull request would load.

It needs no Azure DevOps or model access. It shows, exactly as the reviewer decides:
  - which files are loaded, which are skipped, and why (status, applies_to, triggers, budget)
  - how many characters each file uses against MAX_CONTEXT_CHARS
  - markdown files that are ignored because of their name or folder
  - rule ids used twice, and rule lines that are missing a severity

Usage (from the ai-review folder):
    python knowledge_check.py                                   # every file, no pull request simulated
    python knowledge_check.py --paths /src/Orders/Refund.java   # a PR that changes this file
    python knowledge_check.py --code eval/cases/refund-bad/RefundService.java
                                                                # a PR that adds this code (paths and triggers)
    python knowledge_check.py --dir path/to/knowledge --max-chars 40000

Exit code 1 when a problem is found (duplicate ids, missing severity, nothing loaded).
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "pr-review-with-model.py"
STRICT_RULE = re.compile(r"^- \*\*([A-Z][A-Z0-9]*-\d+)\*\*\s*\((major|minor|nit)\)")
ANY_BOLD_BULLET = re.compile(r"^- \*\*([A-Z][A-Z0-9]*-\d+)\*\*")


def load_module():
    spec = importlib.util.spec_from_file_location("pr_review", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["pr_review"] = module
    spec.loader.exec_module(module)
    return module


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check the reviewer's knowledge files.")
    parser.add_argument("--dir", default=os.environ.get("KNOWLEDGE_DIR") or str(HERE), help="folder with the .md files")
    parser.add_argument("--max-chars", type=int, default=int(os.environ.get("MAX_CONTEXT_CHARS") or 24000),
                        help="character budget (default 24000, or MAX_CONTEXT_CHARS)")
    parser.add_argument("--paths", nargs="*", help="simulate a pull request that changes these files")
    parser.add_argument("--code", nargs="*", help="simulate a pull request that adds the code in these files")
    args = parser.parse_args(argv)

    m = load_module()
    directory = Path(args.dir)
    if not directory.is_dir():
        print(f"Folder not found: {directory}")
        return 2

    paths, added_text = args.paths, None
    if args.code:
        added_text = "\n".join(m.code_only(f, Path(f).read_text(encoding="utf-8-sig")) for f in args.code)
        paths = paths or ["/" + Path(f).name for f in args.code]

    known = m.discover_knowledge(directory)
    known_ids = {doc_id for _, doc_id, _ in known}
    ignored = [doc_id + ".md" for _, doc_id in m.iter_markdown(directory) if doc_id not in known_ids]

    skipped, picked = [], []
    loaded = m.load_knowledge_docs(directory, args.max_chars, paths=paths or None, skipped=skipped,
                                   added_text=added_text, included=picked)
    loaded_ids, why_skipped, why_loaded = {d.id for d in loaded}, dict(skipped), dict(picked)

    print(f"Folder: {directory}")
    if paths:
        print(f"Simulating a PR that changes: {', '.join(paths)}" + ("  (and its added code)" if added_text else ""))
    if paths and not added_text:
        print("Triggers are not checked without --code (documents with triggers show as loaded).")
    if not paths and not args.code:
        print("No pull request simulated: applies_to and triggers are not checked. Use --paths or --code.")

    problems, rule_ids = 0, defaultdict(list)
    width = max([len(doc_id) for _, doc_id, _ in known] + [8]) + 2
    print(f"\n{'Document':<{width}}{'Type':<14}{'Prio':>5}{'Chars':>7}{'Rules':>6}  Result")
    for path, doc_id, doc_type in known:
        meta, text = m.parse_front_matter(path.read_text(encoding="utf-8-sig"))
        text = text.strip()
        rules = 0
        for number, line in enumerate(text.splitlines(), 1):
            bold = ANY_BOLD_BULLET.match(line)
            if bold:
                rules += 1
                rule_ids[bold.group(1)].append(doc_id)
                if not STRICT_RULE.match(line):
                    print(f"  WARNING {doc_id}.md:{number}: rule {bold.group(1)} has no (major|minor|nit) severity")
                    problems += 1
            elif doc_type == "standards" and line.startswith("- **") and "**" in line[4:]:
                print(f"  WARNING {doc_id}.md:{number}: bullet is not in the '- **ID-1** (major|minor|nit) text' layout")
                problems += 1
        result = f"loaded ({why_loaded[doc_id]})" if doc_id in loaded_ids else f"SKIPPED: {why_skipped.get(doc_id, 'unknown')}"
        print(f"{doc_id:<{width}}{doc_type:<14}{meta.get('priority', '50'):>5}{len(text):>7}{rules or '-':>6}  {result}")

    used = sum(len(d.text) for d in loaded)
    percent = 100 * used // args.max_chars if args.max_chars else 0
    print(f"\nLoaded {len(loaded)} of {len(known)} document(s): {used} of {args.max_chars} characters ({percent}%), "
          f"roughly {used // 4} tokens per review. Order in the prompt: {', '.join(d.id for d in loaded) or 'none'}")
    if percent >= 80:
        print("  WARNING: above 80% of the budget. Documents added later may be skipped. Raise MAX_CONTEXT_CHARS, "
              "or scope documents with applies_to and triggers.")
    if ignored:
        print(f"\nIgnored (put them in a standards/, adr/, architecture/ or design/ folder, or start the file name "
              f"with {', '.join(m.KNOWLEDGE_TYPES)}): {', '.join(ignored)}")

    for rule_id, owners in sorted(rule_ids.items()):
        if len(owners) > 1:
            print(f"  PROBLEM: rule id {rule_id} is defined {len(owners)} times ({', '.join(owners)}). Ids must be unique.")
            problems += 1
    if not any(d.type == "standards" for d in loaded):
        print("  PROBLEM: no standards document is loaded, so reviews would cite only 'general best practice'.")
        problems += 1
    print("\nOK" if not problems else f"\n{problems} problem(s) found")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
