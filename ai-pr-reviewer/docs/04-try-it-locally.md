# 4. Try it on your machine

**Goal:** review one existing pull request from your own computer, with nothing posted, so you can see what the
reviewer says before you set up a pipeline. You can skip this page and go straight to
[Set up the pipeline](05-set-up-the-pipeline.md), but the feedback loop here is much faster.

**You need:** the three values from [page 3](03-model-setup.md), Python 3.9+, and a pull request to review.

## Step 1: Get the code and install it

```bash
git clone <this repository's URL> ai-pr-reviewer       # or unzip the download
cd ai-pr-reviewer
python -m venv .venv
source .venv/bin/activate                              # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r ai-review/requirements.txt
```

On Windows, if PowerShell refuses to run the activation script, run this once and try again:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Step 2: Create a personal access token (PAT)

Locally the reviewer signs in to Azure DevOps with a PAT. (In a pipeline it uses the pipeline's own token, so you
never create one there.)

1. In Azure DevOps, open **User settings** (top right) > **Personal access tokens** > **New Token**.
2. Give it a name, a short expiry, and these scopes:
   * **Code: Read** (enough for a dry run)
   * **Work Items: Read**
   * add **Code: Read & write** only if you will post comments from your machine in step 5.
3. Copy the token now. It is shown once.

## Step 3: Fill in your settings

```bash
cp .env.example .env                     # Windows PowerShell: Copy-Item .env.example .env
```

Open `.env` in an editor and set at least these. The file is ignored by git. Do not commit it.

| Setting | Value |
| --- | --- |
| `ADO_ORG` | The organization name from `https://dev.azure.com/<ORG>/` |
| `ADO_PROJECT` | The project name (spaces are fine) |
| `ADO_PR_ID` | The pull request number from its address, for example `12` |
| `ADO_PAT` | The token from step 2 |
| `AZURE_OPENAI_ENDPOINT` | From page 3 |
| `AZURE_OPENAI_KEY` | From page 3 |
| `AZURE_OPENAI_DEPLOYMENT` | From page 3 |

The repository is found from the pull request number, so you do not need to set it.

## Step 4: Run a dry run

```bash
python ai-review/pr-review-with-model.py --env-file .env --dry-run
```

`--dry-run` means nothing is posted, whatever else is set.

**You should see** log lines like these (each starts with a time, left out here), followed by the review text and one
block per inline comment:

```text
INFO    PR 12 'Add refund service' in repo 'MyService' (refs/heads/feature/x -> refs/heads/main)
INFO    Linked work items: ['#3 Task', '#1 Epic']
INFO    Diff: 1 file(s) included, 0 skipped, 819 chars
INFO    Context plan: standards-java (applies_to matched)
INFO    Model finished (stop), tokens: {'prompt_tokens': 5417, 'completion_tokens': 872}
INFO    Findings: 9 total, 9 attachable to a line, 0 not attachable
INFO    DRY RUN: nothing posted (set AI_REVIEW_POST=1 or pass --post).
```

Read the review the way a reviewer would: are the findings real, are the lines right, are the rule ids sensible,
and did it get the acceptance criteria right? Add `-v` for more detail in the log.

What each line tells you:

| Line | If it looks wrong |
| --- | --- |
| `Linked work items` shows none | The pull request has no work item linked in its *Development* section |
| `Diff: 0 file(s) included` | Only excluded files changed (lock files, images, binaries, generated code, migrations) |
| `Context plan:` shows no standards | Your standards files are not found. See [page 6](06-write-your-standards.md) |
| `tokens` prompt is only a few hundred | The standards did not load |

## Step 5 (optional): Post for real

Only on a **test** pull request, with a PAT that has *Code: Read & write*:

```bash
python ai-review/pr-review-with-model.py --env-file .env --post
```

Open the pull request. You should see inline threads in the *Files* tab and one summary comment in the *Overview*.
Run the same command again: nothing should be duplicated, because the commit was already reviewed. Add `--force` to
review it again and watch the existing comments being updated instead of repeated.

## Common problems here

| What you see | Fix |
| --- | --- |
| `ModuleNotFoundError: No module named 'requests'` | Run `python -m pip install -r ai-review/requirements.txt` with the same `python` you run the script with, with the virtual environment active |
| `Configuration error: Missing environment variable ...` | A setting is missing in `.env`, or you did not pass `--env-file .env` |
| `ADO 401` or `203` | The PAT is wrong, expired, or has no *Code: Read* scope |
| `ADO 404 ... pull request was not found` | Wrong `ADO_PR_ID`, wrong `ADO_PROJECT`, or the PAT's owner cannot see that repository |
| `Cannot read the env file` | You ran the command from a different folder. Run it from the repository root |
| A model error | See the table on [page 3](03-model-setup.md#step-3-check-the-connection) |

More in [Troubleshooting](08-troubleshooting.md).

Next: [Set up the pipeline](05-set-up-the-pipeline.md).
