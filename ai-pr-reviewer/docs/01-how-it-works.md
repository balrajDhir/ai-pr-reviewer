# 1. How it works

## The idea

When someone pushes to a pull request, a pipeline asks an AI model to review the change the way a careful colleague
would, using **your** written rules. It posts comments on the pull request. A person reads them and decides what to do.

```text
 push to a pull request
        |
        v
 branch policy starts the pipeline            (optional, never blocks a merge)
        |
        v
 read the diff and the linked work item       (story + acceptance criteria)
        |
        v
 choose the relevant standards / ADR files    (by file type and by what the code does)
        |
        v
 ask the model for a structured review        (JSON, not free text)
        |
        v
 post inline comments + one summary comment   (and keep them up to date on later pushes)
        |
        v
 a human reviews and merges
```

## Words used in these docs

| Term | Meaning |
| --- | --- |
| **Pipeline repository** | The repository that holds this project's files. The pipeline runs from here. |
| **Reviewed repository** | The repository whose pull requests get reviewed. It can be the same repository. |
| **Knowledge files** | Your markdown files: coding standards, architecture notes, ADRs (architecture decision records). |
| **Rule id** | A short label such as `SEC-2` in front of each rule. Comments cite it so a reviewer can check the rule. |
| **Dry run** | A run that prints the review in the log and posts nothing. This is the default. |
| **Branch policy** | An Azure DevOps setting that starts a pipeline when a pull request is updated. |
| **Finding** | One problem the model reports, with a file, a line, a severity and a suggested fix. |

## What happens on each push

1. The pipeline checks out this project and the reviewed repository, installs the dependencies and runs the script.
2. The script finds the pull request. It skips drafts, finished pull requests, pull requests with the
   `skip-ai-review` label, and a commit it has already reviewed.
3. It reads the linked work item. A linked *Task* also brings in its parent story. The acceptance criteria are used
   to judge the change.
4. It builds the diff of the changed files and numbers every line, because models count lines badly. Lock files,
   binaries, generated code and migrations are left out.
5. It picks which of your knowledge files apply to this change (see [page 6](06-write-your-standards.md)).
6. It asks the model for a JSON review: a summary, a verdict for each acceptance criterion, and findings.
7. It places each finding on a real changed line and posts it as an inline thread. Findings that cannot be placed
   go into the summary comment.
8. On a later push it updates instead of repeating: threads for issues that are still reported are kept, threads for
   issues that are gone are closed, and threads that a person marked *Won't fix* or *By design* are left alone.

## What is sent and what is posted

**Sent to the model endpoint that you configure:**

* the changed files of the pull request, as a numbered diff, after best-effort removal of keys and tokens;
* the text of the linked work item (title, description, acceptance criteria);
* the knowledge files that were selected for this change.

**Posted to the pull request:** one summary comment and inline comments, as plain markdown.

**Stored:** a small `review.json` is published as a pipeline artifact. It holds the findings, file names, which
documents were used and token counts. It does not hold the diff. There is no telemetry and nothing is sent to the
authors of this project.

## What it never does

* It never votes on a pull request, never sets auto-complete and never merges.
* It never edits or pushes code.
* It never blocks a merge, as long as the branch policy is set to **Optional**.

## Why the comments are only advice

A model can miss real problems and can report wrong ones. The runs also vary a little from one to the next. That is
why every finding cites a rule, why people stay in charge, and why [page 7](07-measure-and-improve.md) shows how to
measure the quality on your own code.

Next: [Prerequisites](02-prerequisites.md).
