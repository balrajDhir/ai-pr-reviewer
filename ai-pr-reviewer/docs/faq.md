# FAQ

## What it is

**Can it approve or merge a pull request?** No. It only writes comments. It never votes, sets auto-complete or merges,
and with the branch policy set to *Optional* it cannot block a merge either.

**Is it a replacement for human review?** No. It is a second pair of eyes that is consistent about your written rules
and the acceptance criteria. A model can miss real problems and can report wrong ones.

**Does it work with GitHub or GitLab pull requests?** Not yet. It uses the Azure DevOps API.

**Which models can it use?** Chat models deployed in Azure AI Foundry or Azure OpenAI. Other providers are not supported
in this version.

**Which programming languages?** Any text-based language can be reviewed. Java standards are active by default. Starter
standards for Python, C#, TypeScript and JavaScript, SQL and a language-neutral set are in
`ai-review/knowledge-templates/examples/`: copy and adapt them
([page 6](06-write-your-standards.md#start-from-an-example-other-languages)). For any other language, bring your own
rules. The comment handling that keeps triggers precise understands Java, C#,
Kotlin, Go, JavaScript and TypeScript, C and C++, Python, shell, YAML and SQL, among others.

## Cost and privacy

**How much does it cost?** Only the model tokens. A small change used about 5,400 input and 900 output tokens in a
measured run, a fraction of a cent at the list price of a small model. Large pull requests cost more.
See [Prerequisites](02-prerequisites.md#what-it-costs).

**Does my code leave my network?** The changed files, the linked work item's text and your knowledge files go to the model
endpoint you configure, and nowhere else. There is no telemetry. See [How it works](01-how-it-works.md#what-is-sent-and-what-is-posted)
and [SECURITY.md](../SECURITY.md).

**What is stored?** Comments in the pull request, and a pipeline artifact `review-result` with a small `review.json`
(findings, file names, documents used, token counts). The diff itself is not stored.

**Are secrets removed before sending?** Common patterns (keys, tokens, connection strings, private keys) are removed on a
best-effort basis. Keep secrets out of your repository. Do not rely on this.

## Using it

**How do I skip one pull request?** Make it a draft, or add the label `skip-ai-review`.

**How do I stop it everywhere?** Disable or remove the branch policy. To keep it running without posting, set `AI_REVIEW_POST` to `0`.

**Can I exclude folders or files?** Lock files, images, binaries, generated code, `bin/`, `obj/`, `node_modules/`, `dist/`
and migrations are always excluded. Other exclusions are not configurable yet.

**Does it review every push?** Yes, but it skips a commit it has already reviewed, and it updates its comments instead of
adding new ones.

**Why did two runs give different results?** Models are not deterministic. Lower `AZURE_OPENAI_TEMPERATURE`, and judge
changes with several runs ([page 7](07-measure-and-improve.md)).

**How do reviewers tell it that it was wrong?** Reply `/ai wrong: <reason>` and set the thread to *Won't fix*. Reply
`/ai good` when it helped. The weekly feedback report collects these.

**Can I run it on several repositories?** One pipeline per repository is the tested way. Serving several from one pipeline is
experimental and untested. See [Review pull requests from more than one repository](05-set-up-the-pipeline.md#review-pull-requests-from-more-than-one-repository).

**How do I update to a newer version?** See [Update to a newer version](05-set-up-the-pipeline.md#update-to-a-newer-version-of-this-project).

## Writing rules

**Where do my standards go, and what format?** See [Write your standards](06-write-your-standards.md).

**Can I keep our internal standards out of this public repository?** Yes: use a separate private repository and
`KNOWLEDGE_DIR`. See [Set up the pipeline](05-set-up-the-pipeline.md#keep-your-standards-in-a-separate-private-repository).

**Why is one of my documents not used?** Run `python knowledge_check.py --code <file>` and read the *Result* column.
