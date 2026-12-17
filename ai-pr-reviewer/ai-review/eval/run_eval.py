#!/usr/bin/env python3
"""Offline evaluation ("golden set") for the AI PR reviewer.

It runs the SAME prompt, model call, parsing and line-placement code as the
pipeline, but on saved code samples instead of a live pull request. No Azure
DevOps access is needed, only the Azure OpenAI settings.

Each folder in eval/cases/ is one test case:
    case.json   what the reviewer must find, must not find, and how the story should score
    story.md    the user story text, in the format the pipeline sends to the model
    *.java      the code under review (a "new" file; add an "old" file for an edit)

Run it (from the ai-review folder):
    python eval/run_eval.py                 # every case, 3 runs each
    python eval/run_eval.py --runs 5        # more runs = better stability measurement
    python eval/run_eval.py --case refund-bad -v

Why several runs: model output varies between runs. A finding that appears in
3 of 3 runs is reliable; one that appears in 1 of 3 is luck.

Exit code: 0 when every case passes, 1 otherwise (so CI can gate on it later).
"""
from __future__ import annotations

import argparse
import difflib
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "pr-review-with-model.py"
RULE_RE = re.compile(r"[A-Z]+-\d+")


def load_module():
    spec = importlib.util.spec_from_file_location("pr_review", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["pr_review"] = module
    spec.loader.exec_module(module)
    return module


def make_config(m):
    """Build the production Config. ADO settings are unused offline, so dummies are fine."""
    for name, value in (("ADO_COLLECTION_URI", "https://dev.azure.com/offline/"), ("ADO_PROJECT", "offline"),
                        ("ADO_PR_ID", "1"), ("ADO_PAT", "offline")):
        os.environ.setdefault(name, value)
    args = argparse.Namespace(post=False, dry_run=True, force=False, out=None, mode=None)
    return m.Config.from_env(args)


def build_case_diff(m, case_dir: Path, case: dict):
    diff, parts = m.DiffResult(), []
    for entry in case["files"]:
        path = entry["path"]
        new = (case_dir / entry["new"]).read_text(encoding="utf-8")
        old = (case_dir / entry["old"]).read_text(encoding="utf-8") if entry.get("old") else ""
        lines = list(difflib.unified_diff(old.splitlines(), new.splitlines(),
                                          fromfile=f"a{path}", tofile=f"b{path}", n=3, lineterm=""))
        text, added = m.number_diff(lines)
        parts.append(f'<diff file="{path}">\n{m.neutralize(m.redact(text))}\n</diff>')
        diff.included.append(path)
        diff.added[path] = added
        diff.line_text[path] = new.splitlines()
    diff.text = "\n\n".join(parts)
    return diff


def rules_of(finding) -> set:
    return set(RULE_RE.findall(finding.rule_id.upper()))


def score_run(review, placeable: list, unattached: list, case: dict) -> dict:
    """Compare one model answer with the case's expectations."""
    tolerance = case.get("line_tolerance", 1)
    ignored = set(case.get("ignore_rules", []))
    found = {}
    for expected in case.get("must_find", []):
        wanted = set(expected["rules"])
        found[expected["name"]] = any(
            rules_of(f) & wanted and any(abs(f.line - line) <= tolerance for line in expected["lines"])
            for f in placeable)

    all_findings = placeable + [f for f, _ in unattached]
    forbidden = sorted({rule for f in all_findings for rule in rules_of(f)
                        if rule in set(case.get("must_not_find", []))})
    majors = [f for f in all_findings if f.severity == "major" and not (rules_of(f) & ignored)]

    verdicts = {}
    for item in review.criteria:
        match = re.match(r"\s*(AC-\d+)", str(item.get("id") or item.get("criterion") or ""), re.I)
        if match:
            verdicts[match.group(1).upper()] = str(item.get("verdict") or "").strip().lower()
    criteria_ok = {cid: verdicts.get(cid) in [v.lower() for v in allowed]
                   for cid, allowed in case.get("criteria", {}).items()}

    return {"found": found, "forbidden": forbidden, "major_count": len(majors),
            "criteria_ok": criteria_ok, "verdicts": verdicts,
            "findings": [(f.severity, f.rule_id, f.line) for f in all_findings]}


def evaluate_case(m, cfg, case_dir: Path, runs: int, call=None, verbose=False) -> dict:
    """Run one case `runs` times and score every run.

    `call` replaces the model call (used by tests); it is called as call(cfg, prompt)."""
    case = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    story = (case_dir / case["story"]).read_text(encoding="utf-8").strip()
    diff = build_case_diff(m, case_dir, case)
    docs = m.load_knowledge_docs(cfg.knowledge_dir, cfg.max_context_chars, paths=diff.included,
                                 added_text=diff.added_text())
    if not any(d.id.lower().startswith("standards") for d in docs):
        raise SystemExit(f"No standards*.md loaded from {cfg.knowledge_dir} for the files in this case "
                         "(check the file name and any applies_to); the evaluation would be meaningless.")

    results, tokens = [], 0
    for number in range(1, runs + 1):
        try:
            outcome = m.run_review(cfg, story, docs, diff.text, call=call)
            if outcome.review is None:
                raise ValueError("the model did not return valid JSON")
            placeable, unattached = m.place_findings(outcome.review.findings, diff)
            result = score_run(outcome.review, placeable, unattached, case)
            tokens += outcome.usage.get("prompt_tokens", 0) + outcome.usage.get("completion_tokens", 0)
        except Exception as exc:    # noqa: BLE001 - a failed run counts as a failed run
            result = {"error": str(exc)}
        results.append(result)
        if verbose:
            print(f"    run {number}: {result.get('error') or result['findings']}")
    return {"name": case_dir.name, "case": case, "results": results, "tokens": tokens}


def summarise(outcome: dict, min_recall: float) -> bool:
    case, results = outcome["case"], outcome["results"]
    ok_runs = [r for r in results if "error" not in r]
    runs = len(results)
    print(f"\nCase: {outcome['name']}  ({runs} run(s), {outcome['tokens']} tokens)")
    print(f"  {case.get('description', '')}")
    passed = True

    if len(ok_runs) < runs:
        print(f"  ERRORS in {runs - len(ok_runs)} run(s): {[r['error'] for r in results if 'error' in r][:2]}")
        passed = False
    if not ok_runs:
        return False

    expected = case.get("must_find", [])
    if expected:
        hits = {e["name"]: sum(r["found"][e["name"]] for r in ok_runs) for e in expected}
        total_hit = sum(hits.values())
        total = len(expected) * len(ok_runs)
        recall = total_hit / total
        print(f"  Recall: {total_hit}/{total} = {recall:.0%} (needed {min_recall:.0%})")
        for name, count in hits.items():
            mark = "ok " if count == len(ok_runs) else ("-- " if count == 0 else "?? ")
            print(f"    {mark}{name}: found in {count}/{len(ok_runs)} runs")
        passed &= recall >= min_recall

    bad = [r["forbidden"] for r in ok_runs if r["forbidden"]]
    if case.get("must_not_find"):
        print(f"  Forbidden findings (false positives): {len(bad)} of {len(ok_runs)} runs"
              + (f"  {sorted({x for b in bad for x in b})}" if bad else ""))
        passed &= not bad

    if "max_major" in case:
        counts = [r["major_count"] for r in ok_runs]
        print(f"  Major findings per run: {counts} (allowed {case['max_major']})")
        passed &= max(counts) <= case["max_major"]

    for cid in case.get("criteria", {}):
        right = sum(r["criteria_ok"][cid] for r in ok_runs)
        seen = sorted({r["verdicts"].get(cid, "none") for r in ok_runs})
        print(f"  Criterion {cid}: expected {case['criteria'][cid]}, correct in {right}/{len(ok_runs)} runs, saw {seen}")
        passed &= right == len(ok_runs)

    print(f"  RESULT: {'PASS' if passed else 'FAIL'}")
    return passed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate the AI reviewer on saved cases.")
    parser.add_argument("--runs", type=int, default=3, help="model calls per case (default 3)")
    parser.add_argument("--case", help="run only this case folder")
    parser.add_argument("--min-recall", type=float, default=0.8, help="required recall per case (default 0.8)")
    parser.add_argument("-v", "--verbose", action="store_true", help="show findings of every run")
    args = parser.parse_args(argv)

    m = load_module()
    try:
        cfg = make_config(m)
    except m.ConfigError as exc:
        print(f"Configuration error: {exc}\nSet AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_DEPLOYMENT and "
              "AZURE_OPENAI_KEY, the same as for a local run.")
        return 2

    cases_root = HERE / "cases"
    case_dirs = (sorted(p for p in cases_root.iterdir() if (p / "case.json").exists())
                 if cases_root.is_dir() else [])
    available = [p.name for p in case_dirs]
    if args.case:
        case_dirs = [p for p in case_dirs if p.name == args.case]
    if not case_dirs:
        print(f"No cases found.\nLooked in: {cases_root}")
        if not cases_root.is_dir():
            print("That folder does not exist. Copy the whole eval/cases folder next to run_eval.py.")
        elif args.case and available:
            print(f"There is no case named '{args.case}'. Available cases: {available}")
        else:
            print("Each case must be a folder that directly contains a file named exactly 'case.json', for example:\n"
                  "  eval/cases/refund-bad/case.json\n"
                  "Found inside the cases folder: "
                  f"{[str(p.relative_to(cases_root)) for p in sorted(cases_root.rglob('*'))][:15] or 'nothing'}")
        return 2

    print(f"Model deployment: {cfg.deployment}   standards from: {cfg.knowledge_dir}")
    outcomes = [evaluate_case(m, cfg, d, args.runs, verbose=args.verbose) for d in case_dirs]
    verdicts = [summarise(o, args.min_recall) for o in outcomes]
    print(f"\nOVERALL: {'PASS' if all(verdicts) else 'FAIL'}  ({sum(verdicts)}/{len(verdicts)} cases)  "
          f"tokens used: {sum(o['tokens'] for o in outcomes)}")
    return 0 if all(verdicts) else 1


if __name__ == "__main__":
    sys.exit(main())
