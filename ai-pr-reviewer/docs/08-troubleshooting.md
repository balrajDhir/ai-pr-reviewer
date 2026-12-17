# 8. Troubleshooting

Find your symptom, read the cause, apply the fix. Messages are quoted as the tool prints them. When you are stuck,
open the log of the step **AI PR review (comments only)** first. Almost every answer is in its first twenty lines,
and the script says what it did and why.

Contents: [The pipeline does not start](#the-pipeline-does-not-start) |
[It stops at the start](#it-stops-at-the-start) | [It cannot read the pull request](#it-cannot-read-the-pull-request) |
[Model errors](#model-errors) | [Nothing is posted](#nothing-is-posted) | [Posting fails](#posting-fails) |
[The review looks wrong](#the-review-looks-wrong) | [Standards are not used as expected](#standards-are-not-used-as-expected) |
[Local runs](#local-runs)

## The pipeline does not start

| What you see | Cause and fix |
| --- | --- |
| No *AI PR review* check appears on a pull request | The branch policy is missing, is on a different branch from the pull request's target, or the pipeline was never saved. Check **Project settings > Repositories > the repository > Policies > the target branch > Build validation**. |
| `No hosted parallelism has been purchased or granted` | New organizations have no free Microsoft-hosted agents. Request the free grant from Microsoft, or switch the pipeline to a self-hosted agent (`pool: name: <your pool>`). |
| `This pipeline needs permission to access a resource before this run can continue` | Choose **View > Permit**. It appears once for the repository resource. |
| The weekly feedback pipeline never runs | A schedule set in the pipeline's web UI overrides the YAML schedule: remove it. Also check the branch names under `schedules` match your default branch, and that the YAML is committed there. |
| My change to the YAML or the script has no effect | When a pull request in another repository starts the pipeline, Azure DevOps uses the YAML from the **default branch** of the pipeline repository. Commit there. |

## It stops at the start

| What you see | Cause and fix |
| --- | --- |
| `Configuration error: Missing environment variable X` | A variable is not defined or is misspelled. In a pipeline, add it under **Edit > Variables**. Locally, put it in `.env` and pass `--env-file .env`. |
| `ADO_PR_ID is not set. Start this through a pull request ...` | You ran the pipeline by hand without a pull request number. Fill in the **Pull request number** parameter. |
| `ADO_PR_ID must be a number` | Use the number from the pull request's address, not its title. |
| `Set SYSTEM_ACCESSTOKEN (pipeline) or ADO_PAT (local run).` | Locally you need `ADO_PAT`. The pipeline file already passes the pipeline token. |
| `must be an integer` or `must be a number or 'none'` | A numeric setting such as `MAX_CONTEXT_CHARS` or `AZURE_OPENAI_TEMPERATURE` has a bad value. |
| Variables I changed seem to be ignored | Variables apply to the **next** run only. Queue a new run. |

## It cannot read the pull request

| What you see | Cause and fix |
| --- | --- |
| `ADO 404 ... TF401180: The requested pull request was not found` | Either the pull request number is wrong, or **the pipeline's identity cannot read that repository** (Azure DevOps answers 404 instead of 403). Check, in order: (1) the number; (2) step 5 of [page 5](05-set-up-the-pipeline.md#step-5-give-the-pipeline-access-to-the-reviewed-repository): *Read* and *Contribute to pull requests* for `<Project> Build Service (<Org>)` on the reviewed repository; (3) that the `reviewed` repository line in the YAML names the repository the pull request is in, and the `checkout: reviewed` step is still there; (4) if the organization limits job authorization scope, that same line is what grants access. |
| `404 ... pull request was not found` when one pipeline serves several repositories | Each repository needs its own `checkout` step in the YAML (when the project restricts pipelines to referenced repositories) and *Read* and *Contribute to pull requests* for the build identity. See the [experimental multi-repository steps](../README.md#reviewing-several-repositories-from-one-pipeline-experimental-not-tested). |
| `ADO 401` or `203` | Locally: the PAT is wrong, expired, or lacks *Code: Read*. In a pipeline: the build identity has no access to the repository (same fix as the 404). |
| `ADO 403` | The identity lacks the permission for that call. Posting needs *Contribute to pull requests*. |
| `Pull request has no iterations yet` | The pull request has no commits to review yet. Push a commit. |
| `Linked work items: none` | Link a work item in the pull request's **Development** section. A linked *Task* also brings in its parent story. |

## Model errors

| What you see | Cause and fix |
| --- | --- |
| `404 Resource not found` or `DeploymentNotFound` | The endpoint is not in the base form `https://<resource>.openai.azure.com/`, or the deployment name is wrong (it is not the model name). See [page 3](03-model-setup.md#step-2-collect-the-three-values). |
| `401` from the model | The key belongs to a different resource than the endpoint, or has stray spaces. |
| `429` | Rate limit or quota on the deployment. Wait, or raise the limit. The client retries a few times by itself. |
| `400 ... temperature` | A reasoning model. Set `AZURE_OPENAI_TEMPERATURE` to `none`. |
| `400 ... response_format` | The deployment rejects JSON mode. Set `AZURE_OPENAI_JSON_MODE` to `0`. |
| `Model returned no content (finish_reason=...)` | The model answered with nothing (a content filter, for example). Check the filter settings on the deployment. |
| `Model did not return valid JSON (...); posting its text as the summary only.` | The model answered in prose. The text is posted as the summary and there are no inline comments. A stronger model, or a lower temperature, usually fixes it. |

## Nothing is posted

| What you see in the log | Cause and fix |
| --- | --- |
| `DRY RUN: nothing posted` | `AI_REVIEW_POST` is not `1`, or you ticked **Dry run**, or passed `--dry-run`. This is the safe default. |
| `Commit xxxxxxxx was already reviewed, skipping` | That commit has a review already. Push a new commit, or run by hand with **Review even if this commit was already reviewed**. |
| `PR is a draft, skipping` / `PR is completed, skipping` | Drafts and finished pull requests are not reviewed. |
| `PR has the 'skip-ai-review' label, skipping` | Remove the label. |
| `Nothing to review` | Only excluded files changed: lock files, images, binaries, generated code, files under `bin/`, `obj/`, `node_modules/`, `dist/`, or migrations. |
| The step is green but there is no comment | Look for an orange step and the text `Review failed` in the log. Failures are shown as warnings on purpose, so they can never block a pull request. Set `AI_REVIEW_STRICT` to `1` if you prefer a red step. |

## Posting fails

| What you see | Cause and fix |
| --- | --- |
| `ADO 403 POST ... /threads` | The build identity needs **Contribute to pull requests** on the reviewed repository (step 5 of page 5). Check both `<Project> Build Service` and, if your organization uses it, `Project Collection Build Service`. |
| `Could not create the thread for <file>:<line>` | One inline comment failed (the message says why). The others still post, and that finding appears in the summary. |
| Fewer inline comments than findings | The rest are in the summary. The limit is `MAX_INLINE_COMMENTS` (default 15), and findings that do not point at a changed line cannot be inline. |
| A comment appears twice | Rare. If code moved by more than ten lines between pushes, the old thread is closed and a new one is opened, so briefly both exist. |

## The review looks wrong

| What you see | Cause and fix |
| --- | --- |
| Findings cite `general best practice` instead of rule ids | No standards were loaded. The log says `No standards*.md file was loaded`. See the next section. |
| A finding is plausible but wrong, or a real problem is missed | Normal for a model. Measure it on [page 7](07-measure-and-improve.md), tighten the rule's wording, try a stronger deployment, and have reviewers use `/ai wrong`. |
| Different findings on a re-run | Models vary. A lower `AZURE_OPENAI_TEMPERATURE` helps. Judge by several runs, not one. |
| Acceptance criteria all say *Unclear* or the table is empty | No work item is linked, or it has no acceptance criteria. A summary note says so. |
| Line numbers look off | The reviewer numbers the diff lines itself, so a finding on a line that was not changed is moved to the nearest changed line, or moved to the summary. |
| `Findings not attached to a line` in the summary | The model named a file or line that is not part of the diff. They are still shown, just not as threads. |
| A large pull request is only partly reviewed | The diff limit was hit (`MAX_DIFF_CHARS`, `MAX_FILE_CHARS`). The summary lists the files that were cut. Raise the limits or split the pull request. |

## Standards are not used as expected

First run `python knowledge_check.py --code <a changed file>` from the `ai-review` folder. It shows every document and
why it was loaded or skipped. Then:

| What you see | Cause and fix |
| --- | --- |
| `No standards*.md file was loaded from ...` | The file is not in the folder next to the script (or `KNOWLEDGE_DIR`), its name does not start with `standards`, it is not in a `standards/` folder, or its `applies_to` matches no changed file (the shipped Java standards apply to `*.java` only). |
| `Knowledge limit reached; skipping X` | The documents exceed `MAX_CONTEXT_CHARS`. Raise it (for example `40000`), or scope documents with `applies_to` and `triggers`. |
| `SKIPPED: no trigger found in the added code` | Triggers match only the lines the pull request **adds**, with comments and strings removed. Check the trigger, or give the file no triggers. |
| A document loads when it should not | Its `triggers` are too loose. Use calls and types instead of common words. Add a routing case that must **not** load. |
| My markdown file is ignored | The checker lists it under `Ignored`. Rename it to start with `standards`, `adr`, `arch` or `design`, or move it into a folder with one of those names. |
| `rule id X is defined 2 times` | Ids must be unique across all files. |
| `rule X has no (major\|minor\|nit) severity` | Use the shape `- **ID-1** (major) text`. |

## Local runs

| What you see | Cause and fix |
| --- | --- |
| `ModuleNotFoundError: No module named 'requests'` | `python -m pip install -r ai-review/requirements.txt`, with the same `python` you run, and your virtual environment active. |
| `Cannot read the env file` | Run the command from the folder that contains `.env`, or pass its full path. |
| PowerShell will not activate the virtual environment | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then try again. |
| `eval/run_eval.py` or `feedback_report.py` report `Configuration error` | These tools read your shell environment and do not read `.env`. Set the variables in your shell. |

Still stuck? Open an issue with the log lines around the problem, **after removing** keys, tokens, internal names and
code you cannot share.
