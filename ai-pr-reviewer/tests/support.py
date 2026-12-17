"""Shared helpers for the tests: load the scripts, isolate the environment, fake Azure DevOps, sample data.

Standard library only. Run the suite from the repository root:

    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
AI_DIR = ROOT / "ai-review"
FIXTURE = AI_DIR / "eval" / "routing" / "fixture"
BAD_JAVA = AI_DIR / "eval" / "cases" / "refund-bad" / "RefundService.java"

tempfile.gettempdir()                                    # resolve the temp folder before tests clear the environment
logging.getLogger("ai-review").setLevel(logging.CRITICAL)   # keep test output quiet; tests that need logs use assertLogs

_cache = {}


def _load(key: str, path: Path, name: str):
    if key not in _cache:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module                      # dataclasses look their module up while it is being executed
        spec.loader.exec_module(module)
        _cache[key] = module
    return _cache[key]


def reviewer():
    """The reviewer script (its file name has a hyphen, so it cannot be imported normally)."""
    return _load("reviewer", AI_DIR / "pr-review-with-model.py", "pr_review")


def tool(filename: str):
    """One of the helper tools, for example tool('feedback_report.py') or tool('eval/run_eval.py')."""
    path = AI_DIR / filename
    return _load(filename, path, path.stem)


BASE_ENV = {
    "ADO_COLLECTION_URI": "https://dev.azure.com/org/",
    "ADO_PROJECT": "Proj",
    "ADO_PR_ID": "7",
    "SYSTEM_ACCESSTOKEN": "pipeline-token",
    "AZURE_OPENAI_ENDPOINT": "https://example.openai.azure.com/",
    "AZURE_OPENAI_KEY": "key",
    "AZURE_OPENAI_DEPLOYMENT": "deployment",
}


def isolated_env(**extra):
    """Replace the whole environment with a known one (the base settings plus `extra`) for a `with` block."""
    return mock.patch.dict(os.environ, {**BASE_ENV, **extra}, clear=True)


def empty_env():
    return mock.patch.dict(os.environ, {}, clear=True)


def args(**overrides):
    values = dict(post=False, dry_run=False, force=False, out=None)
    values.update(overrides)
    return argparse.Namespace(**values)


def make_config(knowledge_dir=None, **changes):
    """A Config built from the base environment; `changes` replace fields afterwards."""
    import dataclasses
    rev = reviewer()
    with isolated_env():
        cfg = rev.Config.from_env(args())
    if knowledge_dir is not None:
        changes["knowledge_dir"] = Path(knowledge_dir)
    return dataclasses.replace(cfg, **changes) if changes else cfg


def write(directory, relative: str, text: str) -> Path:
    path = Path(directory) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")
    return path


def finding(file="/src/A.java", line=1, rule="SEC-2", severity="major", message="problem", suggestion="fix"):
    return {"file": file, "line": line, "severity": severity, "rule_id": rule, "message": message,
            "suggestion": suggestion}


def model_json(findings=(), criteria=(), summary="summary"):
    return json.dumps({"summary": summary, "criteria": list(criteria), "findings": list(findings)})


USAGE = {"prompt_tokens": 100, "completion_tokens": 10}


def model_reply(*findings, criteria=()):
    """What call_model returns: (text, usage, finish reason)."""
    return model_json(findings, criteria), dict(USAGE), "stop"


def marker(rule: str, line: int) -> str:
    return f"<!-- ai-review:finding v1 rule={rule} line={line} -->"


def ai_thread(thread_id, rule, line, status="active", file="/src/A.java", replies=()):
    """A thread as Azure DevOps returns it for a comment this tool posted earlier."""
    comments = [{"id": 1, "content": f"**[major] {rule}**: problem\n\n{marker(rule, line)}"}]
    comments += [{"id": 2 + i, "content": text} for i, text in enumerate(replies)]
    return {"id": thread_id, "status": status, "threadContext": {"filePath": file}, "comments": comments}


class FakeAdo:
    """An in-memory stand-in for AdoClient that records everything the reviewer writes."""

    def __init__(self, source=None, old=None, changes=None, pr=None, threads=None, linked=None, work_items=None,
                 head="a" * 40, base="b" * 40):
        self.source = dict(source or {})            # path -> new text
        self.old = dict(old or {})                  # path -> text at the merge base
        self._changes = changes
        self.pr = pr or {}
        self._threads = list(threads or [])
        self.linked = list(linked or [])
        self.work_items = dict(work_items or {})
        self.head, self.base = head, base
        self.repos_used = set()                     # every repository id the reviewer read from or wrote to
        self.lookup_repo = "not called"              # the repository argument of get_pr (None = looked up by number alone)
        self.summary_threads, self.updated, self.inline, self.replies, self.statuses = [], [], [], [], []

    # -- reads
    def get_pr(self, pr_id, repo):
        self.lookup_repo = repo
        pr = {"title": "Title", "status": "active", "isDraft": False, "labels": [],
              "repository": {"id": "R", "name": "Repo"}, "sourceRefName": "refs/heads/feature",
              "targetRefName": "refs/heads/main"}
        pr.update(self.pr)
        return pr

    def latest_iteration(self, repo, pr_id):
        self.repos_used.add(repo)
        return {"id": 2, "commonRefCommit": {"commitId": self.base}, "sourceRefCommit": {"commitId": self.head}}

    def iteration_changes(self, repo, pr_id, iteration_id):
        self.repos_used.add(repo)
        if self._changes is not None:
            return self._changes
        return [{"item": {"path": p}, "changeType": "edit" if p in self.old else "add"} for p in self.source]

    def file_text(self, repo, path, commit):
        self.repos_used.add(repo)
        return self.old.get(path) if commit == self.base else self.source.get(path)

    def linked_work_item_ids(self, repo, pr_id):
        self.repos_used.add(repo)
        return self.linked

    def work_item(self, wi_id):
        return self.work_items[wi_id]

    def threads(self, repo, pr_id):
        self.repos_used.add(repo)
        return self._threads

    # -- writes
    def create_thread(self, repo, pr_id, content):
        self.repos_used.add(repo)
        self.summary_threads.append(content)

    def update_comment(self, repo, pr_id, thread_id, comment_id, content):
        self.repos_used.add(repo)
        self.updated.append(content)

    def create_file_thread(self, repo, pr_id, content, path, line, line_length):
        self.repos_used.add(repo)
        self.inline.append({"path": path, "line": line, "length": line_length, "content": content})

    def reply(self, repo, pr_id, thread_id, parent_id, content):
        self.repos_used.add(repo)
        self.replies.append((thread_id, content))

    def set_thread_status(self, repo, pr_id, thread_id, status):
        self.repos_used.add(repo)
        self.statuses.append((thread_id, status))

    @property
    def summary(self):
        """The summary comment text that was created or updated (None if nothing was posted)."""
        return (self.summary_threads + self.updated or [None])[-1]


def story_item(item_id=1, kind="User Story", title="Story", description="", criteria="", parent=None):
    fields = {"System.WorkItemType": kind, "System.Title": title, "System.Description": description,
              "Microsoft.VSTS.Common.AcceptanceCriteria": criteria}
    relations = []
    if parent:
        relations.append({"rel": "System.LinkTypes.Hierarchy-Reverse",
                          "url": f"https://dev.azure.com/org/_apis/wit/workItems/{parent}"})
    return {"id": item_id, "fields": fields, "relations": relations}
