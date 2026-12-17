#!/usr/bin/env python3
"""Routing tests: does the reviewer load the right knowledge documents for a pull request?

These tests never call the model, need no Azure settings, and run in about a second. Each case
describes a pull request (the files it changes and the code it adds) and says which documents
must load, which must not, and optionally in which order.

Case files live in eval/routing/*.json:
    mechanism.json   tests the selection rules on a small fixture knowledge base
    project.json     tests YOUR real knowledge files; add a case for every scoped document you write

Case fields:
    name             a readable name
    paths            changed files, for example ["/src/Orders/Refund.java"]
    code             the added code, matched against `triggers` after comments and string contents are removed,
                     exactly as in production (the file type comes from the first path). Use "" for 'nothing relevant'.
    code_file        alternatively, a file whose content is the added code (relative to the case file)
    must_load        document ids that must be loaded, for example ["standards-java", "adr/014-outbox"]
    must_not_load    document ids that must NOT be loaded
    order            ids that must appear in this relative order in the prompt
    max_chars        character budget for this case (default: MAX_CONTEXT_CHARS or 24000)
    budget_fits      budget exactly large enough for these ids, to test what survives a tight budget
    skip, skip_reason   switch a case off with an explanation

Usage (from the ai-review folder):
    python eval/run_routing.py                      # every file in eval/routing/
    python eval/run_routing.py --file eval/routing/project.json -v

Exit code: 0 when every case passes, 1 otherwise.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "pr-review-with-model.py"


def load_module():
    spec = importlib.util.spec_from_file_location("pr_review", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["pr_review"] = module
    spec.loader.exec_module(module)
    return module


def run_case(m, knowledge_dir: Path, base_dir: Path, default_budget: int, case: dict) -> tuple:
    """Return (problems, loaded ids, reasons). An empty problems list means the case passed."""
    code = case.get("code")
    if case.get("code_file"):
        code = (base_dir / case["code_file"]).read_text(encoding="utf-8-sig")
    paths = case.get("paths") or (["/" + Path(case["code_file"]).name] if case.get("code_file") else [])
    if code and paths:
        code = m.code_only(case.get("code_file") or paths[0], code)     # same comment/string stripping as production

    everything = {d.id: d for d in m.load_knowledge_docs(knowledge_dir, 10 ** 9)}
    budget = case.get("max_chars", default_budget)
    if case.get("budget_fits"):
        missing = [i for i in case["budget_fits"] if i not in everything]
        if missing:
            return [f"budget_fits names unknown document(s): {missing}"], [], {}
        budget = sum(len(everything[i].text) for i in case["budget_fits"])

    skipped, included = [], []
    docs = m.load_knowledge_docs(knowledge_dir, budget, paths=paths, added_text=code if code is not None else "",
                                 skipped=skipped, included=included)
    loaded, why_skipped, why_loaded = [d.id for d in docs], dict(skipped), dict(included)

    problems = []
    known = {doc_id for _, doc_id, _ in m.discover_knowledge(knowledge_dir)}
    for doc_id in [*case.get("must_load", []), *case.get("must_not_load", []), *case.get("order", [])]:
        if doc_id not in known:
            problems.append(f"unknown document id '{doc_id}' (typo? known ids: {sorted(known)})")
    for doc_id in case.get("must_load", []):
        if doc_id in known and doc_id not in loaded:
            problems.append(f"expected {doc_id} to load, but it was skipped: {why_skipped.get(doc_id, 'not selected')}")
    for doc_id in case.get("must_not_load", []):
        if doc_id in loaded:
            problems.append(f"expected {doc_id} NOT to load, but it did ({why_loaded.get(doc_id)})")
    order = case.get("order", [])
    if order and all(i in loaded for i in order):
        positions = [loaded.index(i) for i in order]
        if positions != sorted(positions):
            problems.append(f"expected this order {order}, but the prompt order is {loaded}")
    return problems, loaded, why_skipped


def run_file(m, path: Path, verbose: bool) -> tuple:
    """Run one case file. Returns (passed, failed, ids mentioned by its cases, knowledge folder)."""
    spec = json.loads(path.read_text(encoding="utf-8-sig"))
    base_dir = path.parent
    knowledge_dir = (base_dir / spec.get("knowledge_dir", "..")).resolve()
    default_budget = int(spec.get("max_chars") or os.environ.get("MAX_CONTEXT_CHARS") or 24000)
    print(f"\n{path.name}: {spec.get('description', '')}\n  knowledge folder: {knowledge_dir}")
    if not knowledge_dir.is_dir():
        print("  FAIL: that folder does not exist")
        return 0, 1, set(), knowledge_dir

    passed = failed = 0
    exercised = set()
    for case in spec["cases"]:
        if case.get("skip"):
            print(f"  SKIP  {case['name']}  ({case.get('skip_reason', 'skipped')})")
            continue
        problems, loaded, _ = run_case(m, knowledge_dir, base_dir, default_budget, case)
        exercised.update(case.get("must_load", []))
        exercised.update(case.get("must_not_load", []))
        if problems:
            failed += 1
            print(f"  FAIL  {case['name']}")
            for problem in problems:
                print(f"          - {problem}")
            print(f"          loaded: {loaded}")
        else:
            passed += 1
            print(f"  PASS  {case['name']}" + (f"   loaded: {loaded}" if verbose else ""))
    return passed, failed, exercised, knowledge_dir


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Test which knowledge documents the reviewer loads.")
    parser.add_argument("--file", action="append", help="a routing case file (default: every eval/routing/*.json)")
    parser.add_argument("-v", "--verbose", action="store_true", help="show what loaded for passing cases too")
    args = parser.parse_args(argv)

    logging.getLogger("ai-review").setLevel(logging.ERROR)          # keep the output to the results
    files = [Path(f) for f in args.file] if args.file else sorted((HERE / "routing").glob("*.json"))
    if not files:
        print("No routing case files found in eval/routing/.")
        return 2
    missing = [str(f) for f in files if not f.is_file()]
    if missing:
        print(f"Case file not found: {', '.join(missing)}")
        return 2
    m = load_module()
    passed = failed = 0
    mentioned = {}                                   # knowledge folder -> ids mentioned by any case file
    for path in files:
        p, f, ids, folder = run_file(m, path, args.verbose)
        passed, failed = passed + p, failed + f
        mentioned.setdefault(folder, set()).update(ids)
    for folder, ids in mentioned.items():
        if folder.is_dir():
            untested = sorted({d for _, d, _ in m.discover_knowledge(folder)} - ids)
            if untested:
                print(f"\nNote ({folder.name}): no case mentions {untested}. "
                      "Add a case when a document is scoped with applies_to or triggers.")
    print(f"\nROUTING: {'PASS' if not failed else 'FAIL'}  ({passed} passed, {failed} failed)")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
