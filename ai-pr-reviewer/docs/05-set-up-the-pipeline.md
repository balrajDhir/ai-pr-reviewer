# 5. Set up the pipeline

**Goal:** an Azure DevOps pipeline that reviews a pull request every time it is updated.

**You need:** the three values from [page 3](03-model-setup.md), and the permissions listed on
[page 2](02-prerequisites.md). Plan about 30 minutes.

## The two repositories

Two repositories are involved. They can be the same one.

```text
 pipeline repository                 reviewed repository
 (this project's files,              (the code whose pull requests
  imported into Azure Repos)          you want reviewed)
        |                                    ^
        |  the pipeline runs from here       |  the pipeline reads pull requests
        +------------------------------------+  and writes comments here
```

The pipeline needs access to the reviewed repository. Step 2 names it, and step 5 grants the access.

## Step 1: Import this project into Azure Repos

In your project: **Repos > Files**, open the repository drop-down at the top and choose **Import repository**. Paste
this project's clone URL (the GitHub address) and import. The name you give it does not matter.

**You should see:** the files of this project in the new repository, including `azure-pipelines-ai-review.yml`
at the top level.

If you cannot import (some organizations block it), clone this project on your machine and push it to an empty Azure
Repos repository yourself.

## Step 2: Edit one line

Open `azure-pipelines-ai-review.yml` in the imported repository and change the marked line to the **reviewed**
repository, written as `PROJECT/REPOSITORY`:

```yaml
resources:
  repositories:
    - repository: reviewed
      type: git
      name: MyProject/MyService            # EDIT: this line
```

Commit the change to the **default branch**. When a pull request in another repository starts the pipeline, Azure
DevOps uses the YAML from the default branch of the pipeline repository, so that is where changes must land.

## Step 3: Create the pipeline

1. **Pipelines > New pipeline > Azure Repos Git**, and choose the pipeline repository from step 1.
2. Choose **Existing Azure Pipelines YAML file**, pick the default branch and the path
   `/azure-pipelines-ai-review.yml`, and continue.
3. Do **not** run it yet. Open the drop-down next to **Run** and choose **Save**.
4. Rename the pipeline to something clear, such as `AI PR review` (the three dots menu > *Rename/move*).

## Step 4: Add the variables

Open the pipeline, choose **Edit**, then **Variables** (top right), and add these. Save when you are done.

| Variable | Value | Secret? |
| --- | --- | --- |
| `AZURE_OPENAI_ENDPOINT` | The base endpoint from page 3 | no |
| `AZURE_OPENAI_KEY` | The API key from page 3 | **yes**: tick *Keep this value secret* |
| `AZURE_OPENAI_DEPLOYMENT` | The deployment name from page 3 | no |
| `AI_REVIEW_POST` | `0` | no |

`AI_REVIEW_POST` is the safety switch. While it is not `1`, the reviewer prints its review in the log and posts
nothing. You will switch it on in step 8.

**Good to know:** a variable change applies to the *next* run only. Optional variables you can add later are listed
in the table at the end of this page. Any variable you do not define is ignored and the default applies.

## Step 5: Give the pipeline access to the reviewed repository

1. **Project settings** (bottom left) **> Repositories >** the reviewed repository **> Security**.
2. In the user list, find **`<Project name> Build Service (<Organization name>)`**. If it is not listed, search for
   "Build Service" and add it.
3. Set **Read** and **Contribute to pull requests** to **Allow**.

**Why these two:** *Read* lets the pipeline see the pull request and its files. *Contribute to pull requests* lets
it write comments. It needs nothing else, and it should not get more.

If your organization restricts what pipelines can reach (**Project settings > Pipelines > Settings > Limit job
authorization scope to referenced repositories**), the `reviewed` repository line from step 2 is what lets the
pipeline see that repository. Keep it. See [Troubleshooting](08-troubleshooting.md) if you get a *not found* error.

## Step 6: First run by hand, as a dry run

Before involving a branch policy, run it once yourself on a real pull request.

1. Open the pipeline and choose **Run pipeline**.
2. Fill in the parameters: **Pull request number** = the number of an existing pull request in the reviewed
   repository, and tick **Dry run**.
3. Choose **Run**. If Azure DevOps says the pipeline *needs permission to access a resource*, choose **View > Permit**.
4. Open the run and click the step named **AI PR review (comments only)** to see its log.

**You should see** the same kind of log as on [page 4](04-try-it-locally.md), ending with
`DRY RUN: nothing posted`, and then the review text. The run also publishes an artifact called `review-result`
(open it from the run's summary page) with a small `review.json` holding the findings.

**Is the step orange instead of green?** The step is allowed to fail without failing the run, so a review problem
can never block a pull request. An orange step means it failed. Search the log for `Review failed` or `##[error]`.

## Step 7: Add the branch policy

This is what makes it run on every push.

1. **Project settings > Repositories >** the reviewed repository **> Policies**, and open the target branch (for
   example `main`).
2. Under **Build validation**, choose **+** and fill in:

   | Field | Value |
   | --- | --- |
   | Build pipeline | the pipeline from step 3 |
   | Trigger | **Automatic** |
   | Policy requirement | **Optional** |
   | Build expiration | **Immediately when the branch is updated** (or leave the default) |
   | Display name | `AI PR review` |

3. Save.

**Keep the requirement on Optional.** That is what guarantees the reviewer can never hold up a merge, even if it
fails or the model is down.

**You should see:** a new pull request to that branch gets an *AI PR review* check that starts by itself, within a
minute or so.

## Step 8: Go live

1. Edit the pipeline variables and set `AI_REVIEW_POST` to `1`. Save.
2. Push a new commit to a test pull request. (Or run the pipeline by hand with the pull request number and tick
   **Review even if this commit was already reviewed**.)
3. Open the pull request.

**You should see:**

* in the **Files** tab, inline comment threads on the changed lines, each starting like
  `[major] SEC-2: ...`, with a suggested fix and a line telling reviewers how to react;
* in the **Overview** tab, one summary comment with the story's acceptance criteria and a count of findings.

Push another commit. The existing comments are **updated**, not repeated:

* an issue that is still reported keeps its thread;
* an issue that is gone gets a reply and the thread is closed;
* a thread someone set to *Won't fix* or *By design* is left alone;
* a thread the reviewer closed that comes back is reopened.

Reviewers can reply `/ai wrong: <reason>` or `/ai good` on a comment. [Page 7](07-measure-and-improve.md) shows what
to do with that feedback.

## Run it by hand on an existing pull request

**Pipelines > the pipeline > Run pipeline** has three parameters:

| Parameter | Use |
| --- | --- |
| **Pull request number** | The pull request to review. Leave `0` only when a branch policy starts the run. |
| **Dry run** | Review and print, post nothing. Overrides the `AI_REVIEW_POST` variable. |
| **Review even if this commit was already reviewed** | Redo a commit. Existing comments are updated. |

Without a pull request number a manual run stops with `ADO_PR_ID is not set`. That is expected.

## Skip a pull request or stop the reviewer

* **One pull request:** mark it as a draft, or add the label `skip-ai-review`.
* **Everything, temporarily:** set `AI_REVIEW_POST` to `0` (reviews are printed, not posted), or disable the branch policy.
* **Permanently:** remove the branch policy. Nothing else needs to change.

## Review pull requests from more than one repository

The tested setup is **one pipeline per reviewed repository**: copy the pipeline, point the `reviewed` line at the
other repository, and add a branch policy there.

Serving several repositories from a single pipeline needs no code change, because the reviewer finds the repository from
the pull request number. It is **experimental and untested**. The steps, the limits and a list of what has not been
verified are in the README section
[Reviewing several repositories from one pipeline](../README.md#reviewing-several-repositories-from-one-pipeline-experimental-not-tested).

## Keep your standards in a separate private repository

If your standards are company-internal and this project is public, keep them out of this repository. In
`azure-pipelines-ai-review.yml`, uncomment the `knowledge` repository resource and the `checkout: knowledge` step, point
the resource at your private repository, and add a pipeline variable
`KNOWLEDGE_DIR` = `$(Pipeline.Workspace)/knowledge`. Give the build identity *Read* on that repository too. See
[Write your standards](06-write-your-standards.md).

## Update to a newer version of this project

Azure Repos imports a copy once. To pick up changes later, in a clone of your imported repository:

```bash
git remote add upstream <this project's GitHub URL>      # once
git fetch upstream
git merge upstream/main                                   # resolve conflicts, usually only your edited line
git push origin HEAD
```

Read `CHANGELOG.md` first.

## The weekly feedback report (optional)

`azure-pipelines-ai-feedback.yml` summarises how reviewers reacted to the comments (accepted, rejected, ignored, by
rule). Create it the same way as steps 3 and 5, edit its two marked lines, and **do not** attach it to a branch
policy. Details on [page 7](07-measure-and-improve.md#use-reviewer-feedback).

## Optional variables

| Variable | Default | Meaning |
| --- | --- | --- |
| `MAX_CONTEXT_CHARS` | `24000` | Budget for your standards in the prompt. Raise it (for example `40000`) as you add files |
| `MAX_DIFF_CHARS` | `60000` | Total diff size sent to the model |
| `MAX_FILE_CHARS` | `20000` | Diff size per file |
| `MAX_INLINE_COMMENTS` | `15` | Open inline threads kept per pull request. The rest go into the summary |
| `AI_REVIEW_INLINE` | `1` | `0` puts every finding in the summary instead of inline threads |
| `AI_REVIEW_STRICT` | `0` | `1` makes the step fail when the review fails, instead of an orange warning |
| `AZURE_OPENAI_TEMPERATURE` | `0.1` | `none` for reasoning models |
| `AZURE_OPENAI_API_VERSION` | `2024-10-21` | API version used for the model call |
| `AZURE_OPENAI_JSON_MODE` | `1` | `0` if the deployment rejects `response_format` |
| `KNOWLEDGE_DIR` | next to the script | Folder with your standards |

Next: [Write your standards](06-write-your-standards.md).
