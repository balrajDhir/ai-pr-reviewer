# Changelog

## 0.1.0 (unreleased)

First public version.

* Azure DevOps pipeline that reviews pull requests with an Azure OpenAI / Foundry model and posts comments only.
* Reads the linked work item (user story and acceptance criteria), including the parent story of a task.
* Inline comments on exact changed lines plus one summary comment, kept in sync across pushes.
* Standards, ADR and architecture files with front matter (`applies_to`, `triggers`, `priority`, `status`) so only the
  relevant documents reach the prompt. Triggers match code, not comments or strings.
* Tools: `knowledge_check.py`, routing tests, a model-quality harness and a reviewer feedback report with a weekly
  pipeline.
* Manual runs with a pull request number, dry run and force options. `--env-file` for local trials.
* README section with steps and a caution for reviewing several repositories from one pipeline (experimental, not
  tested), commented examples in the pipeline file, and a test that the reviewer follows the pull request's repository.
* Starter standards in `ai-review/knowledge-templates/examples/standards/`: a language-neutral set (`GEN`), Python (`PY`),
  C# (`CS`) and TypeScript and JavaScript (`TS`), next to the SQL example. They are scoped by file type, have distinct id
  prefixes, and are covered by tests and routing cases. The SQL and outbox examples moved into `examples/`.
* Documentation pages for newcomers in `docs/`: how it works, prerequisites, model setup, a local trial, pipeline
  setup, writing standards, measuring quality, troubleshooting and a FAQ. A test keeps them in step with the code.
* The pipeline now passes `AZURE_OPENAI_JSON_MODE` to the script (it was documented but not mapped).
* Unit tests (`tests/`, standard library only) covering configuration, diffs, document selection, review parsing,
  comment threads, the full run flow, the Azure DevOps client and the helper tools.
* GitHub Actions CI: tests on Python 3.9 to 3.12, routing tests, pipeline file check, secret scan and an informational
  lint job. Dependabot for the workflow actions and Python dependencies.
