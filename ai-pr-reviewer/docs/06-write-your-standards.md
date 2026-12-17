# 6. Write your standards

**Goal:** make the reviewer use *your* rules, decisions and architecture notes, and only when they matter for the
change at hand.

The reviewer is only as good as the rules you give it. The file `ai-review/standards-java.md` is an **example** for
Java. Replace or extend it.

## How the reviewer finds your files

It reads markdown files from the folder that holds `pr-review-with-model.py` (or from `KNOWLEDGE_DIR`). A file counts
as knowledge when **either** of these is true:

* its name starts with `standards`, `adr`, `arch` or `design` (for example `standards-sql.md`, `adr-014-outbox.md`);
* it sits in a folder called `standards`, `adr` (or `adrs`, `decisions`), `architecture` or `design`.

```text
ai-review/
  standards/java.md          rules, one per line
  standards/sql.md
  adr/014-outbox.md          one architecture decision per file
  architecture/orders.md     design notes
```

Other markdown files are ignored. So are the folders `docs`, `eval`, `tests` and `knowledge-templates`, which is why
the templates and these pages can never end up in a prompt. The document's id is its path without `.md`, for example
`adr/014-outbox`.

## Write a rule

Put each rule on one line, in this exact shape:

```markdown
- **SEC-1** (major) Never hard-code secrets, keys or connection strings.
- **LOG-3** (minor) Use parameterised log messages, never string concatenation.
```

| Part | Rule |
| --- | --- |
| `SEC-1` | A short, **unique** id: letters, a dash, a number. Use a different prefix per file or topic. Comments cite it. |
| `(major)` | `major` for defects and security or data risks, `minor` for maintainability, `nit` for optional polish. |
| the text | One **checkable** statement. Say what to flag, and what is fine. |

What makes a rule good:

* **Checkable on a diff.** "Controllers call application services only" can be checked. "Write clean code" cannot.
* **Specific about the exception.** "No empty catch blocks. Catching the narrowest type with a comment is fine."
* **Numbers are literal.** "Methods are at most 50 lines" is applied as written.
* **No duplicates across files.** Ids must be unique everywhere.

## Decide when a file is used

A change should not drag in rules that cannot apply to it. Add a few lines at the very top of a file, between two
`---` lines, to say when it applies:

```text
---
status: accepted
applies_to: *.java, src/payments/*
triggers: \.publish\w*\(|KafkaTemplate
priority: 60
description: Domain events go through the transactional outbox
---
```

| Key | What it does | Default |
| --- | --- | --- |
| `status` | `deprecated`, `superseded`, `rejected`, `proposed` and `draft` files are skipped. Use this instead of deleting. | `accepted` |
| `applies_to` | File patterns. The file is used only if the pull request changes a matching file. | every pull request |
| `triggers` | Words or regular expressions. The file is used only if one appears in the **added code**. | always |
| `priority` | A number. Higher goes first in the prompt and survives when space is short. | `50` |
| `description` | A one-line note for people. | none |

They are applied in this order: status, then `applies_to`, then `triggers`, then the files that remain are packed by
`priority` until the budget is used up.

### Writing triggers

Triggers are matched against the lines the pull request **adds**, after comments and the contents of strings are
removed. A word in `// no retry needed` or in `log.info("uses WebClient")` never loads a file.

* Write **calls and types**, not loose words: `\.publish\w*\(` instead of `publish`, which also matches
  `getPublisher`. `RestTemplate|WebClient` instead of `retry`.
* Use `|` for "or" inside one trigger. Separate independent triggers with a comma.
* A trigger that is too narrow fails quietly: a call through a wrapper with an unusual name will not match. If a
  file must **never** be missed, give it **no triggers**: it then loads for every pull request that matches
  `applies_to`, and costs its size each time.

### The budget

All selected files together may not exceed `MAX_CONTEXT_CHARS` (default `24000` characters, about 6000 tokens). A
file that does not fit is skipped with a warning in the log, and files with a lower `priority` go first to be
skipped. The example Java standards use about three quarters of the default, so **raise the budget** (for example to
`40000`) before you add more large files. Prefer sending less: scope files with `applies_to` and `triggers`.

## See what a pull request would load

You do not need a model or Azure DevOps for this. From the `ai-review` folder:

```bash
python knowledge_check.py --code path/to/SomeFile.java
```

`--code` pretends a pull request adds the code in that file (and changes a file of that name). The output lists every
document with its priority, size and decision:

```text
Document            Type       Prio  Chars  Rules  Result
standards-java      standards    80  18475    103  loaded (applies_to matched)
adr/014-outbox      architecture 60    731      -  SKIPPED: no trigger found in the added code (...)
```

Other options: `--paths /src/A.java /db/x.sql` to simulate changed file names only (triggers are then not checked),
and `--max-chars 40000` to try another budget. The checker also reports ids defined twice, rule lines without a
severity, and markdown files that are ignored because of their name.

It exits with a failure code when it finds a problem, so you can run it in a pipeline too.

## A worked example: add an architecture decision

1. Copy `ai-review/knowledge-templates/adr-template.md` to `ai-review/adr/014-outbox.md`. A finished example of this
   very decision is in `ai-review/knowledge-templates/examples/adr/014-outbox.md`.
2. Fill it in. Keep **Decision**, **Applies when** and **Reviewer check** short and concrete, and set `triggers` to the
   calls that show the decision matters (for example `\.publish\w*\(`).
3. Check what loads:

   ```bash
   python knowledge_check.py --code path/to/CodeThatPublishes.java      # should load it
   python knowledge_check.py --code path/to/OrdinaryCode.java           # should skip it
   ```
4. Pin that behavior with a routing case, so nobody breaks it later. In `ai-review/eval/routing/project.json`:

   ```json
   {
     "name": "code that publishes an event loads the outbox decision",
     "paths": ["/src/A.java"],
     "code": "eventBus.publish(new Evt());",
     "must_load": ["adr/014-outbox"]
   },
   {
     "name": "ordinary code does not",
     "paths": ["/src/A.java"],
     "code": "int total = a + b;",
     "must_not_load": ["adr/014-outbox"]
   }
   ```

   Run them with `python eval/run_routing.py`. Always add the look-alike that must **not** load. That is where
   bugs hide. A failure message says why, for example *expected adr/014-outbox to load, but it was skipped: no
   trigger found in the added code*.
5. Check the quality of the reviews themselves with [page 7](07-measure-and-improve.md).

## Start from an example (other languages)

The Java standards are active out of the box. For other languages, copy a starter set from
`ai-review/knowledge-templates/examples/standards/`. That folder is never scanned by the reviewer, so nothing changes
until you copy a file out of it.

| File | Covers | Used for these files | Rules |
| --- | --- | --- | --- |
| `general.md` | The language-neutral essentials: security, errors, data, logging, tests, design | Python, C#, TypeScript and JavaScript, Go, Ruby, PHP, Kotlin, Swift, Rust, C and C++ (not Java, SQL or documentation) | 38 |
| `python.md` | Python idioms, async, and Python security pitfalls | `*.py` | 35 |
| `csharp.md` | C#, async, ASP.NET Core and EF Core | `*.cs` | 34 |
| `typescript.md` | TypeScript, JavaScript, Node and React | `*.ts`, `*.tsx`, `*.js`, `*.jsx`, `*.mjs`, `*.cjs` | 35 |
| `sql.md` | SQL scripts and migrations | `*.sql` and migration folders | 6 |

Use `general.md` together with one language file. The language file adds the details. When both have a rule for the same
problem, the reviewer is told to cite the more specific one and report the problem once. Each file has its own id
prefix (`GEN`, `PY`, `CS`, `TS`, `SQL`), so they never clash with each other or with the Java file.

1. **Copy what you need** into a `standards` folder next to the script (here for a Python team):

   ```bash
   mkdir -p ai-review/standards
   cp ai-review/knowledge-templates/examples/standards/general.md ai-review/knowledge-templates/examples/standards/python.md ai-review/standards/
   ```

   ```powershell
   New-Item -ItemType Directory -Force ai-review/standards
   Copy-Item ai-review/knowledge-templates/examples/standards/general.md, ai-review/knowledge-templates/examples/standards/python.md ai-review/standards/
   ```

2. **See it load.** From the `ai-review` folder: `python knowledge_check.py --code path/to/some_file.py`. You should see
   `standards/general` and `standards/python` as *loaded*, and no Java rules.
3. **Make it yours.** These are **starting points**, drafted from widely accepted practice. They are not an official
   standard. Read every rule. Delete what does not fit your team, change severities, tighten the wording, and add your own
   rules under a new prefix. Do not renumber a rule once comments have cited it.
4. **Mind the budget.** General plus one language is about 12,000 characters. Three languages together are about 22,000,
   close to the default `MAX_CONTEXT_CHARS` of 24,000. Raise it if you mix more, and scope files with `applies_to`.
5. **Pin the scoping with routing cases.** `ai-review/eval/routing/examples.json` tests the shipped examples and is a
   pattern for your own cases.
6. **Measure before you trust it.** The examples are checked for format, scoping and size, but they have **not** been
   measured against a model for the quality of the findings. The quality test cases that ship (`eval/cases`) are Java. Add
   a bad and a clean case for your language (see [page 7](07-measure-and-improve.md)) before relying on the reviews.

## Keep company standards out of a public repository

If this project is public and your standards are internal, put them in a **separate private repository** and point
`KNOWLEDGE_DIR` at it. Steps are in [Set up the pipeline](05-set-up-the-pipeline.md#keep-your-standards-in-a-separate-private-repository).
For local runs, set `KNOWLEDGE_DIR` in your `.env`. Never commit real internal documents here.

## Templates and examples

`ai-review/knowledge-templates/` has a standards template, an ADR template and an architecture template, and an
`examples/` folder with the starter standards above and an outbox ADR. Its `README.md` is the compact reference for everything
on this page.

Next: [Measure and improve](07-measure-and-improve.md).
