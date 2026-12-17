# 7. Measure and improve

**Goal:** know whether a change made the reviews better or worse, instead of judging by one pull request. Models vary
from run to run, so one good-looking result proves little.

This page has four tools. The first three need no Azure DevOps access.

| Tool | Question it answers | Needs the model? |
| --- | --- | --- |
| `knowledge_check.py` | Which of my documents does this change load, and why? | no |
| `eval/run_routing.py` | Do the right documents load for the right changes? | no |
| `eval/run_eval.py` | Does the model find the problems I planted, and stay quiet on good code? | yes, costs a few cents |
| `feedback_report.py` | How did real reviewers react to the comments? | no (reads Azure DevOps) |

Run all of them from the `ai-review` folder.

## Routing tests: right documents for the right change

```bash
python eval/run_routing.py            # every file in eval/routing/
python eval/run_routing.py -v         # also show what loaded in passing cases
```

Each case describes a pull request (its files and added code) and says which documents must and must not load. Run
this after every change to your standards or their front matter. It takes about a second. See
[page 6](06-write-your-standards.md#a-worked-example-add-an-architecture-decision) for how to add cases.

## The quality test: planted problems and clean code

```bash
python eval/run_eval.py               # every case, 3 runs each
python eval/run_eval.py --runs 5      # more runs: a better view of how stable it is
python eval/run_eval.py --case refund-bad -v
```

It needs the model settings in your **shell environment** (`AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_KEY` and
`AZURE_OPENAI_DEPLOYMENT`, exactly as on [page 3](03-model-setup.md)). Unlike the reviewer, this tool does not read
`.env`. Each case is a small code sample with an **answer key**:

* a *bad* case has planted problems that the reviewer must find, and rules it must **not** report;
* a *clean* case is good code that must produce no serious findings.

How to read the output:

```text
Case: refund-bad  (3 run(s), 16500 tokens)
  Recall: 14/15 = 93% (needed 80%)
    ok SQL injection: found in 3/3 runs
    ?? System.out: found in 2/3 runs
  Forbidden findings (false positives): 0 of 3 runs
  Criterion AC-1: expected ['missing'], correct in 3/3 runs
  RESULT: PASS
```

| Mark | Meaning |
| --- | --- |
| `ok` | Found in every run: reliable |
| `??` | Found in some runs only: unstable. Tighten the rule's wording or try a stronger model |
| `--` | Never found |

A finding counts when its **rule id** and its **line** (within one line by default) match the answer key. The
exit code is `0` when every case passes and `1` otherwise, so you can run it in CI.

### Add your own case

Copy a folder in `eval/cases/` and edit its files:

```text
eval/cases/my-case/
  case.json          the answer key
  story.md           the user story text, as the reviewer sees it (or "No linked work item.")
  MyFile.java        the code under review (treated as a new file)
```

```json
{
  "description": "what this case checks",
  "story": "story.md",
  "files": [{"path": "/src/MyFile.java", "new": "MyFile.java"}],
  "must_find": [
    {"name": "SQL injection", "rules": ["SEC-2", "DAT-1"], "lines": [15]}
  ],
  "must_not_find": ["DES-3"],
  "criteria": {"AC-1": ["missing"]},
  "max_major": 0,
  "ignore_rules": ["TST-1"],
  "line_tolerance": 1
}
```

`rules` lists acceptable ids (any one counts). `max_major` and `ignore_rules` are for clean code. Use **invented**
code in anything you commit here. Never real company code.

### Compare two settings

Run the quality test, change one thing (a rule's wording, the deployment name, the temperature), run it again, and
compare recall, forbidden findings and stability. Change one thing at a time. The quality test costs a few cents per run,
which is cheap next to guessing.

## Use reviewer feedback

Every inline comment ends with instructions for the person reading it:

* reply `/ai wrong: <reason>` and set the thread to **Won't fix** when a comment is inaccurate;
* reply `/ai good` when it helped.

Threads set to *Fixed*, *Won't fix* or *By design* count too. Then run:

```bash
python feedback_report.py --repo MyService --days 30
```

(with `ADO_ORG`, `ADO_PROJECT` and `ADO_PAT`, a token with *Code: Read*, set in your shell environment; this tool does not
read `.env` either. Run `python feedback_report.py --help` for all options.) It prints, per rule, how many comments were accepted, rejected,
ignored or are still open, flags rules that look noisy (at least 5 decided comments and under half accepted), and
lists the rejected comments with the reasons people gave.

The `azure-pipelines-ai-feedback.yml` pipeline runs the same report every week and publishes it.

A few honest notes:

* **"Accepted" means the issue went away.** A thread the reviewer closes itself because the code changed also counts
  as fixed. Replies with `/ai good` and `/ai wrong` are the clearest human signal.
* **Small numbers mean little.** A handful of comments proves nothing. Look at it after a few dozen.
* **It never changes anything on its own.** A person decides what to change.

### Turn a rejected comment into a regression test

```bash
python feedback_report.py --repo MyService --export-cases eval/cases
```

For each rejected comment this writes a **draft** case saying "this rule must not fire on this code". Fix the cause
(usually the rule's wording), then run `eval/run_eval.py`. The draft should fail before your fix and pass after it.
These drafts contain **real code from your repository**: review and delete what you do not need, and never commit
them to a public repository.

## Tuning knobs, in the order I would try them

1. **Tighten the rule's wording.** Say what is *not* a violation. Most false positives come from a rule that is too
   broad.
2. **Scope the document** (`applies_to`, `triggers`) so it is not in the prompt when it cannot apply.
3. **Lower the temperature**, for example `AZURE_OPENAI_TEMPERATURE=0`, for more repeatable runs.
4. **Use a stronger deployment.** Change only the deployment name, and compare with the quality test.
5. **Raise `MAX_CONTEXT_CHARS`** if the log says `Knowledge limit reached; skipping ...`.

## For contributors: the unit tests

```bash
python -m unittest discover -s tests -v       # from the repository root; no network, a few seconds
```

Next: [Troubleshooting](08-troubleshooting.md).
