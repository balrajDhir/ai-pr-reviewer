#!/usr/bin/env python3
"""Feedback report for the AI PR reviewer (read-only).

Reads the inline comments the reviewer left on recent pull requests, works out
how people reacted, and prints which rules are accepted and which are rejected.
It never changes anything in Azure DevOps and never edits prompts or standards:
a person looks at the report and decides what to change.

How a reaction is read
  accepted  the thread was set to Fixed (Resolved), or someone replied  /ai good
  rejected  the thread was set to Won't fix or By design, or someone replied
            /ai wrong: <reason>   (also /ai inaccurate, /ai noise)
  closed    set to Closed: ambiguous, counted separately and not scored
  ignored   still open after the PR was completed or abandoned
  open      still open on a PR that is still active

Note: a thread the reviewer closes itself ("not reported in the latest review")
is also Fixed, so "accepted" means "the issue went away", not "a human agreed".
Replies with /ai good or /ai wrong are the clearest signal.

Usage (from the ai-review folder):
    python feedback_report.py --repo MyRepo --days 30
    python feedback_report.py --repo MyRepo --json feedback.json
    python feedback_report.py --repo MyRepo --export-cases eval/cases

Environment: ADO_ORG (or ADO_COLLECTION_URI), ADO_PROJECT and ADO_PAT
(a PAT with Code: Read is enough).
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "pr-review-with-model.py"

HEAD_RE = re.compile(r"^\*\*\[(major|minor|nit)\]\s+([^*]+?)\*\*:\s*(.*)", re.S)
COMMAND_RE = re.compile(r"^\s*/ai\s+(wrong|inaccurate|noise|good|helpful)\b[\s:.\-]*(.*)", re.I | re.S)
NEGATIVE_COMMANDS = {"wrong", "inaccurate", "noise"}


def load_module():
    spec = importlib.util.spec_from_file_location("pr_review", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["pr_review"] = module
    spec.loader.exec_module(module)
    return module


def make_client(m):
    """Reuse the reviewer's Azure DevOps client. Model settings are unused here."""
    for name, value in (("ADO_PR_ID", "1"), ("AZURE_OPENAI_ENDPOINT", "https://offline/"),
                        ("AZURE_OPENAI_DEPLOYMENT", "offline")):
        os.environ.setdefault(name, value)
    cfg = m.Config.from_env(argparse.Namespace(post=False, dry_run=True, force=False, out=None))
    return m.AdoClient(cfg)


@dataclass
class Record:
    pr_id: int
    pr_status: str
    thread_id: int
    file: str
    line: int
    rule: str
    severity: str
    message: str
    thread_status: str
    outcome: str
    reason: str
    repo_id: str
    commit: str


def outcome_of(thread_status: str, pr_status: str, comments: list) -> tuple:
    """Return (outcome, reason). A /ai command from a person wins over the thread status."""
    verdict, reason = None, ""
    for comment in comments[1:]:
        match = COMMAND_RE.match(comment.get("content") or "")
        if match:
            verdict = "rejected" if match.group(1).lower() in NEGATIVE_COMMANDS else "accepted"
            reason = match.group(2).strip()
    if verdict:
        return verdict, reason
    if thread_status in ("wontFix", "byDesign"):
        return "rejected", f"thread set to {thread_status}"
    if thread_status == "fixed":
        return "accepted", ""
    if thread_status == "closed":
        return "closed", ""
    return ("open" if pr_status == "active" else "ignored"), ""


def parse_thread(m, thread: dict, pr: dict) -> Optional[Record]:
    comments = [c for c in thread.get("comments", []) if not c.get("isDeleted")]
    if not comments or thread.get("isDeleted"):
        return None
    first = comments[0].get("content") or ""
    marker = m.FINDING_RE.search(first)
    if not marker:
        return None                                    # not one of ours
    head = HEAD_RE.match(first)
    severity, message = (head.group(1), head.group(3).split("\n\n")[0].strip()) if head else ("minor", first[:120])
    status = str(thread.get("status") or "active")
    outcome, reason = outcome_of(status, str(pr.get("status") or ""), comments)
    return Record(pr_id=pr["pullRequestId"], pr_status=str(pr.get("status") or ""),
                  thread_id=thread["id"], file=(thread.get("threadContext") or {}).get("filePath") or "",
                  line=int(marker.group(2)), rule=marker.group(1), severity=severity, message=message,
                  thread_status=status, outcome=outcome, reason=reason,
                  repo_id=(pr.get("repository") or {}).get("id", ""),
                  commit=(pr.get("lastMergeSourceCommit") or {}).get("commitId", ""))


def _parse_date(text: str) -> dt.datetime:
    return dt.datetime.strptime(text[:19], "%Y-%m-%dT%H:%M:%S")      # ADO sends up to 7 fractional digits


def collect(m, ado, repo: str, days: int) -> tuple:
    """Return (records, number of PRs scanned)."""
    cutoff = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - dt.timedelta(days=days)
    listing = ado.get(f"git/repositories/{repo}/pullrequests",
                      **{"searchCriteria.status": "all", "$top": 200}).get("value", [])
    if len(listing) >= 200:
        print("Note: only the 200 most recent pull requests were scanned.", file=sys.stderr)
    records, scanned = [], 0
    for pr in listing:
        if _parse_date(pr["creationDate"]) < cutoff:
            continue
        scanned += 1
        repo_id = (pr.get("repository") or {}).get("id", repo)
        for thread in ado.threads(repo_id, pr["pullRequestId"]):
            record = parse_thread(m, thread, pr)
            if record:
                records.append(record)
    return records, scanned


def summarise(records: list, min_samples: int) -> list:
    """One row per rule: counts, acceptance rate, and a flag when the rule looks noisy."""
    by_rule = defaultdict(Counter)
    for r in records:
        by_rule[r.rule][r.outcome] += 1
    rows = []
    for rule, counts in by_rule.items():
        decided = counts["accepted"] + counts["rejected"] + counts["ignored"]
        rate = counts["accepted"] / decided if decided else None
        flag = "REVIEW" if decided >= min_samples and rate is not None and rate < 0.5 else ""
        rows.append({"rule": rule, "total": sum(counts.values()), "accepted": counts["accepted"],
                     "rejected": counts["rejected"], "ignored": counts["ignored"],
                     "closed": counts["closed"], "open": counts["open"],
                     "acceptance": rate, "decided": decided, "flag": flag})
    rows.sort(key=lambda row: (row["flag"] == "", -row["rejected"], row["rule"]))
    return rows


def print_report(records: list, rows: list, scanned: int, days: int, min_samples: int) -> None:
    print(f"\nAI review feedback: {len(records)} inline comment(s) on {scanned} PR(s) from the last {days} day(s)\n")
    if not records:
        print("No AI inline comments found. Check --repo, --days, and that the reviewer has posted inline threads.")
        return
    total = Counter(r.outcome for r in records)
    print("Overall: " + ", ".join(f"{total[k]} {k}" for k in ("accepted", "rejected", "ignored", "closed", "open") if total[k]))
    print(f"\n{'Rule':<10}{'Total':>6}{'Accept':>8}{'Reject':>8}{'Ignored':>9}{'Closed':>8}{'Open':>6}{'Accept%':>9}  Flag")
    for row in rows:
        pct = f"{row['acceptance']:.0%}" if row["acceptance"] is not None else "n/a"
        print(f"{row['rule']:<10}{row['total']:>6}{row['accepted']:>8}{row['rejected']:>8}{row['ignored']:>9}"
              f"{row['closed']:>8}{row['open']:>6}{pct:>9}  {row['flag']}")
    print(f"\nFlag REVIEW = at least {min_samples} decided comments and under 50% accepted. "
          "Small samples mean little: collect more PRs before changing anything.")
    rejected = [r for r in records if r.outcome == "rejected"]
    if rejected:
        print("\nRejected comments (read these first):")
        for r in rejected[:15]:
            print(f"  PR {r.pr_id} {r.file}:{r.line} [{r.severity}] {r.rule}: {r.message[:110]}")
            if r.reason:
                print(f"      reviewer said: {r.reason[:160]}")


def export_cases(ado, records: list, out_dir: Path, limit: int) -> list:
    """Write DRAFT regression cases for rejected findings: 'this rule must not be reported on this code'."""
    made, seen = [], set()
    for r in records:
        if r.outcome != "rejected" or r.rule == "general" or not r.commit:
            continue
        key = (r.pr_id, r.file, r.rule)
        if key in seen:
            continue
        seen.add(key)
        folder = out_dir / f"feedback-pr{r.pr_id}-{r.rule.lower()}-t{r.thread_id}"
        if folder.exists():
            continue
        text = ado.file_text(r.repo_id, r.file, r.commit)
        if text is None:
            continue
        name = Path(r.file).name
        folder.mkdir(parents=True)
        (folder / name).write_text(text, encoding="utf-8")
        (folder / "story.md").write_text("No linked work item.\n", encoding="utf-8")
        case = {
            "description": (f"DRAFT from PR {r.pr_id}, thread {r.thread_id}: a reviewer rejected a {r.rule} comment "
                            f"at line {r.line}. Reason: {r.reason or 'not given'}. Check that the rule really should "
                            "not fire on this code before relying on this case."),
            "story": "story.md",
            "files": [{"path": r.file, "new": name}],
            "must_find": [],
            "must_not_find": [r.rule],
            "criteria": {},
            "line_tolerance": 1,
        }
        (folder / "case.json").write_text(json.dumps(case, indent=2) + "\n", encoding="utf-8")
        made.append(folder)
        if len(made) >= limit:
            break
    return made


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Report how people reacted to the AI reviewer's inline comments.")
    parser.add_argument("--repo", required=True, help="repository name or id")
    parser.add_argument("--days", type=int, default=30, help="look back this many days (default 30)")
    parser.add_argument("--min-samples", type=int, default=5, help="decided comments needed before a rule is flagged")
    parser.add_argument("--json", help="also write the records and summary to this file")
    parser.add_argument("--export-cases", metavar="DIR", help="write draft regression cases for rejected findings here")
    parser.add_argument("--max-export", type=int, default=10, help="most draft cases to write (default 10)")
    args = parser.parse_args(argv)

    m = load_module()
    try:
        ado = make_client(m)
    except m.ConfigError as exc:
        print(f"Configuration error: {exc}\nSet ADO_ORG, ADO_PROJECT and ADO_PAT (a PAT with Code: Read).")
        return 2
    try:
        records, scanned = collect(m, ado, args.repo, args.days)
    except m.AdoError as exc:
        print(f"Azure DevOps error: {exc}")
        return 1

    rows = summarise(records, args.min_samples)
    print_report(records, rows, scanned, args.days, args.min_samples)
    if args.json:
        Path(args.json).write_text(json.dumps({"summary": rows, "records": [asdict(r) for r in records]}, indent=2),
                                   encoding="utf-8")
        print(f"\nWrote {args.json}")
    if args.export_cases:
        made = export_cases(ado, records, Path(args.export_cases), args.max_export)
        print(f"\nExported {len(made)} draft case(s) to {args.export_cases}:")
        for folder in made:
            print(f"  {folder}")
        if made:
            print("These contain REAL code from your repository. Review them, delete what is not useful, "
                  "and never commit them to a public repository.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
