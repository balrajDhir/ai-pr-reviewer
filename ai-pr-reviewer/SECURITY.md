# Security policy

## Reporting a vulnerability

Please report security problems **privately**, not in a public issue.

<!-- TODO before publishing: enable "Private vulnerability reporting" on the GitHub repository
     (Settings > Code security) or replace this comment with a contact address. -->
Use GitHub's **Report a vulnerability** button on the Security tab of this repository. Include what you found, how to
reproduce it, and what you think the impact is. Please do not include real secrets or customer data.

## Supported versions

Only the latest release receives fixes while the project is in its early (0.x) stage.

## What this tool does with your data

* It sends the changed files of a pull request (after best-effort secret redaction), the linked work item text and
  your knowledge files to the model endpoint **you** configure. It sends nothing to the maintainers and has no
  telemetry.
* In Azure DevOps it reads pull requests, files and work items, and writes comments. It does not vote, complete or
  merge pull requests.
* Check that your organization allows sending source code to your model provider before you use it on private code.

## Known limits and how to reduce the risk

* **Untrusted input.** A pull request can contain text written to manipulate a model (prompt injection). The reviewer
  treats pull request content, work items and knowledge files as data and validates the model's JSON answer, but this
  reduces the risk and does not remove it. Keep the branch policy **Optional**, keep human approval, and never give the
  pipeline permissions beyond reading code and writing pull request comments.
* **Secret redaction is best effort.** It catches common patterns (keys, connection strings, tokens, private keys). Do
  not rely on it. Keep secrets out of source control.
* **Pipeline permissions.** Give the build identity only *Read* and *Contribute to pull requests* on the reviewed
  repository. Store the model key as a secret pipeline variable. Prefer Microsoft Entra ID (no key) where you can.
* **Pull requests from forks** run with reduced permissions in Azure DevOps. Do not enable secrets for fork builds.
* **Model output is posted as comments.** It is plain Markdown. Review the first runs in dry-run mode.

## For contributors

Never commit real keys, tokens, endpoints, internal documents or code from a private repository, including in test
cases and examples. CI scans for secrets.
