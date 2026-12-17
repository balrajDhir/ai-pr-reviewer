# Contributing

Thanks for helping. This project is small on purpose: one reviewer script, some knowledge-file tooling, and test tools.

## Ground rules

* **No private material.** Do not add real company code, internal standards, architecture documents, keys, tokens
  or endpoints, even in examples and test cases. Use invented examples.
* **Keep it advisory.** The reviewer must never vote on, complete or merge a pull request.
* **Measure, don't guess.** Changes to prompts or standards should come with before/after numbers from
  `python eval/run_eval.py`. Changes to document selection need routing cases (`python eval/run_routing.py`).

## Set up

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
python -m pip install -r ai-review/requirements.txt
```

## Check your change

From the repository root:

```bash
python -m unittest discover -s tests -v     # unit tests: standard library only, no network, a few seconds
```

From the `ai-review` folder:

```bash
python eval/run_routing.py                  # no model needed
python knowledge_check.py                   # validates the knowledge files
python eval/run_eval.py --runs 3            # needs the Azure OpenAI settings; costs a few cents
```

CI runs the unit tests on Python 3.9 to 3.12, the routing tests, a check of the pipeline files and a secret scan.
`pip install -r requirements-dev.txt` adds `pytest` (which also runs the tests) and `ruff`.

## Documentation

The user documentation is in `docs/` (start at `docs/README.md`). Keep it short, in the order a newcomer needs it, and say
what the reader should *see* after each step. `tests/test_docs.py` fails when a page links to a missing page or heading,
names a setting, command-line flag or file that does not exist, documents a pipeline variable the YAML does not pass on,
or states a default that differs from the code. Change the docs in the same pull request as the behavior.

## Writing tests

* Tests live in `tests/` and use `unittest`. `tests/support.py` has a fake Azure DevOps client (`FakeAdo`), helpers
  to build a configuration and to isolate the environment, and sample data.
* Test behavior, not wording: *what is posted, which documents load, which comments are kept or closed*.
* A bug fix needs a test that fails without the fix. Tests must not need the network or a real model.
* Test data must be invented. The redaction tests contain fake secrets on purpose, so `.gitleaks.toml` allows that
  one file. Do not add real values anywhere.

## Style

* Python 3.9+ compatible, type hints on new functions, short docstrings that say *why*.
* One concern per function. Prefer plain functions and dataclasses over frameworks.
* Log messages must never contain secrets, keys or raw diffs.

## Pull requests

1. Describe the problem and how you tested it.
2. Keep changes focused; update the README or the knowledge-templates guide when behavior changes.
3. Add an entry to `CHANGELOG.md`.

## Ideas that would help

Standards and examples for other languages, support for other model providers, support for other Git hosts, and more
routing and harness cases.
