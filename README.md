# AI PR Reviewer for Azure DevOps

An advisory code reviewer that runs in an Azure DevOps pipeline. When a pull request is pushed, it reads the diff and
the linked work item (user story and acceptance criteria), applies **your own** standards, architecture notes and
ADRs, and posts review comments using an Azure OpenAI / Azure AI Foundry model.

* **Comments only.** It never votes, never sets auto-complete and never merges. A person always decides.
* **Grounded in your rules.** Findings cite rule ids from your markdown standards, so reviewers can check them.
* **Checks the story.** Each acceptance criterion gets a verdict: Covered, Partial, Missing or Unclear.
* **Inline comments** on the exact changed lines, plus one summary comment. Pushing again updates them instead of
  duplicating them.
* **Loads only the documents that matter** for each pull request, by file type and by what the code does.
* **Tools to keep it honest:** routing tests, a model-quality test and a reviewer feedback report.

> Status: early release (0.1.0). Developed and tested on Python 3.12. Azure DevOps and Azure OpenAI only for now.

## How it works

```text
push to a pull request
  -> branch policy starts the pipeline (optional, never blocks a merge)
  -> read the diff and the linked work item
  -> pick the relevant standards / ADR / architecture files
  -> ask the model for a structured review
  -> post inline comments and one summary comment
  -> a human reviews and merges
```

## Documentation

Start with **[ai-pr-reviewer/docs/README.md](ai-pr-reviewer/docs/README.md)**. The pages, in the order to read them:

1. [How it works](ai-pr-reviewer/docs/01-how-it-works.md): what it does, what it sends, what it never does
2. [Prerequisites](ai-pr-reviewer/docs/02-prerequisites.md): accounts, permissions, tools, cost
3. [Set up the model](ai-pr-reviewer/docs/03-model-setup.md): a model deployment and three values
4. [Try it on your machine](ai-pr-reviewer/docs/04-try-it-locally.md): review one pull request with nothing posted
5. [Set up the pipeline](ai-pr-reviewer/docs/05-set-up-the-pipeline.md): run it on every push
6. [Write your standards](ai-pr-reviewer/docs/06-write-your-standards.md): teach it your rules and decisions
7. [Measure and improve](ai-pr-reviewer/docs/07-measure-and-improve.md): tests, tuning and reviewer feedback
8. [Troubleshooting](ai-pr-reviewer/docs/08-troubleshooting.md) and the [FAQ](ai-pr-reviewer/docs/faq.md)

## At a glance: getting it running

1. Create a chat model deployment and note its endpoint, name and key ([page 3](ai-pr-reviewer/docs/03-model-setup.md)).
2. Import this repository into Azure Repos and edit one line of `azure-pipelines-ai-review.yml`
   ([page 5](ai-pr-reviewer/docs/05-set-up-the-pipeline.md#step-1-import-this-project-into-azure-repos)).
3. Create the pipeline from that file and add four variables, one of them secret
   ([page 5](ai-pr-reviewer/docs/05-set-up-the-pipeline.md#step-4-add-the-variables)).
4. Give the build identity *Read* and *Contribute to pull requests* on the reviewed repository
   ([page 5](ai-pr-reviewer/docs/05-set-up-the-pipeline.md#step-5-give-the-pipeline-access-to-the-reviewed-repository)).
5. Run it by hand on a pull request as a **dry run**, and read the log
   ([page 5](ai-pr-reviewer/docs/05-set-up-the-pipeline.md#step-6-first-run-by-hand-as-a-dry-run)).
6. Add an **Optional** branch policy, then switch posting on
   ([page 5](ai-pr-reviewer/docs/05-set-up-the-pipeline.md#step-7-add-the-branch-policy)).

Prefer to look before you commit to a pipeline? Review a pull request from your own machine first, with nothing
posted: [page 4](ai-pr-reviewer/docs/04-try-it-locally.md).

## Make it yours

`ai-review/standards-java.md` is an **example**. Replace or extend it with your own files: one rule per line
(`- **SEC-1** (major) Never hard-code secrets.`), plus a few front matter lines so that, for example, an events
decision is used only when the code publishes events. Everything is on [page 6](ai-pr-reviewer/docs/06-write-your-standards.md), and
`ai-review/knowledge-templates/` has templates and examples, including starter standards for Python, C#, TypeScript and
JavaScript, and SQL, and a language-neutral base.

## Keep quality measurable

Unit tests run from the repository root. The other tools run from the `ai-review` folder.

| Command | What it does | Needs the model? |
| --- | --- | --- |
| `python -m unittest discover -s tests` | Unit tests for the reviewer and its tools (standard library only; `pytest` also runs them) | no |
| `python knowledge_check.py --code File.java` | Shows which documents a pull request would load, and why | no |
| `python eval/run_routing.py` | Routing tests: the right documents for the right change | no |
| `python eval/run_eval.py` | Scores the reviewer on saved samples with planted problems and clean code | yes (a few cents) |
| `python feedback_report.py --repo MyRepo` | How reviewers reacted to its comments (`/ai wrong`, `/ai good`) | no |

Details and how to read the results: [page 7](ai-pr-reviewer/docs/07-measure-and-improve.md).

## Data handling and security

* **What leaves your network:** the changed files (after best-effort secret removal), the linked work item's text and
  your knowledge files, all sent to the model endpoint you configure. Nothing is sent anywhere else. There is no
  telemetry.
* **What it can do in Azure DevOps:** read the pull request, its files and work items, and write comments. It does
  not vote, complete or merge.
* **Treat pull request content as untrusted.** Prompt injection is reduced, not eliminated. Keep the branch policy
  *Optional* and keep humans as the final reviewers.
* Secret removal is a safety net, not a guarantee. Keep secrets out of source control.
* Read [SECURITY.md](ai-pr-reviewer/SECURITY.md) before using this on private code, and check your organization's rules about
  sending code to a model provider.

## Limitations

* Azure DevOps pull requests only (not GitHub or GitLab). Azure OpenAI and Azure AI Foundry chat models only.
* Advisory: a model can miss real issues and can report wrong ones. Measure it on your own code
  ([page 7](ai-pr-reviewer/docs/07-measure-and-improve.md)).
* The standards that are active by default cover Java. Starter standards for Python, C#, TypeScript and JavaScript, SQL and
  a language-neutral base are in `ai-review/knowledge-templates/examples/` to copy and adapt. Their format, scoping and size
  are tested, but they have not yet been measured against a model.
* Large pull requests are cut to a size limit (`MAX_DIFF_CHARS`), and the summary says so.
* One pipeline per reviewed repository is the tested setup. Serving several repositories from one pipeline is possible
  but untested: see the experimental section below.

## Reviewing several repositories from one pipeline (experimental, not tested)

> **Caution.** This setup has **not been tested** in this project. The tested setup is **one pipeline per reviewed
> repository** ([page 5](ai-pr-reviewer/docs/05-set-up-the-pipeline.md)). Try the steps below on test repositories first, keep
> `AI_REVIEW_POST` at `0` (dry run) until each repository behaves, and go back to one pipeline per repository if
> anything surprises you.

**Why it should work, and what it needs.** The reviewer is never told which repository a pull request is in. It looks
the pull request up by its number (Azure DevOps' *Get Pull Request By Id* call takes only a project and a number) and
then reads and writes in the repository that the pull request belongs to. A unit test confirms this on the reviewer's
side, so **no code change is needed**. What changes is configuration: which repositories the pipeline may read, and
which repositories start it.

**Limits to know first**

* **One project only.** A branch policy can only use a pipeline from its own project.
* **One set of standards for all the repositories.** Use `applies_to` patterns to tell them apart by folder or file
  type. They match file paths, not repository names.
* **One set of pipeline variables**, so one model deployment and key for all of them.

**Steps**

1. **Check how your project restricts pipelines.** Open *Project settings > Pipelines > Settings* and look at
   **Limit job authorization scope to referenced Azure DevOps repositories** (some versions call it *Protect access to
   repositories in YAML pipelines*).
   * **On:** the pipeline can read only repositories that a `checkout` step references. Do step 2.
   * **Off:** the pipeline can reach any repository in the project that its identity has permission for. Skip step 2.
2. **List every extra repository in `azure-pipelines-ai-review.yml`**, with a resource and a checkout step each. The file
   already contains commented-out examples to copy. The rest of the file stays as it is.

   ```yaml
   resources:
     repositories:
       - repository: reviewed
         type: git
         name: MyProject/ServiceA
       - repository: reviewed2
         type: git
         name: MyProject/ServiceB

   steps:
     - checkout: self
       path: reviewer
     - checkout: reviewed
       path: reviewed
       fetchDepth: 1
     - checkout: reviewed2
       path: reviewed2
       fetchDepth: 1
   ```

   Every run checks out every repository listed, so list only the ones you need and keep `fetchDepth: 1`. The checkout
   exists to give the pipeline access. The reviewer reads the pull request through the Azure DevOps API, not from disk.
3. **Give the build identity access to each repository.** For every repository: *Project settings > Repositories >*
   the repository *> Security*, then `<Project name> Build Service (<Organization name>)` gets **Read** and
   **Contribute to pull requests**. To cover all repositories at once, set the same two permissions on the
   *All Repositories* entry at the top of the repository list. That is broader, so only do it if that is what you want.
4. **Add a branch policy on each repository**, pointing at the same pipeline, set to **Optional**
   ([page 5, step 7](ai-pr-reviewer/docs/05-set-up-the-pipeline.md#step-7-add-the-branch-policy)).
5. **Test each repository by hand with a dry run.** *Run pipeline*, enter a pull request number from that repository and tick
   **Dry run**. The first log line names the repository: `PR 17 '...' in repo 'ServiceB'`. Then set `AI_REVIEW_POST` to
   `1` and check that the comments appear in that repository's pull request.

**Not verified**

* That one pipeline can be the build-validation target of the policies of several repositories in your organization.
  It is expected to be.
* That a pull request number identifies exactly one pull request across the repositories of your project.
* That a `checkout` of each repository is enough for the pipeline's token to write comments there when the restriction is on.
* How long many checkouts take on large repositories, and how many runs queue at once on your agents.

If a run says `404 ... pull request was not found`, the pipeline most likely cannot read that repository: recheck steps 2
and 3 ([Troubleshooting](ai-pr-reviewer/docs/08-troubleshooting.md#it-cannot-read-the-pull-request)). To go back, remove the extra branch
policies.

## Repository layout

```text
README.md, LICENSE, SECURITY.md, CONTRIBUTING.md, CHANGELOG.md
docs/                              the documentation pages
azure-pipelines-ai-review.yml      the review pipeline
azure-pipelines-ai-feedback.yml    weekly feedback report pipeline
.env.example                       settings template for local runs
ai-review/
  pr-review-with-model.py          the reviewer
  standards-java.md                example standards (replace with yours)
  knowledge-templates/             templates and examples for standards, ADRs, architecture notes
  knowledge_check.py               shows which documents a pull request would load
  feedback_report.py               reports how reviewers reacted
  eval/                            routing tests, the model-quality test and their sample cases
tests/                             unit tests
.github/workflows/ci.yml           CI: tests on Python 3.9-3.12, routing tests, pipeline file check, secret scan
```

## Contributing and license

See [CONTRIBUTING.md](ai-pr-reviewer/CONTRIBUTING.md). Licensed under the [MIT License](ai-pr-reviewer/LICENSE).
