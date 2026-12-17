# Knowledge templates

The reviewer builds its prompt from markdown files ("knowledge documents"). For every pull request
it **selects** the documents that matter, so you can keep many standards, design documents and ADRs
without sending all of them every time.

## Where documents live

Put them next to `pr-review-with-model.py` (or in `KNOWLEDGE_DIR`), flat or in folders:

```text
ai-review/
  standards/
    java.md              # type: standards (from the folder name)
    sql.md
    security.md
  adr/
    014-outbox.md        # type: architecture
    020-caching.md
  architecture/
    orders-service.md
  standards-extra.md     # flat files work too: the name must start with standards, adr, arch or design
```

A file is a knowledge document when it sits in a folder named `standards`, `adr` (or `adrs`,
`decisions`), `architecture` or `design`, **or** its file name starts with `standards`, `adr`,
`arch` or `design`. The folders `knowledge-templates`, `eval`, `docs` and `tests` are never scanned.
Document ids are the path without `.md`, for example `adr/014-outbox`.

## How a document is selected

Optional front matter, the lines between the two `---` at the top of the file:

```text
---
status: accepted
applies_to: *.java, src/payments/*
triggers: publish, KafkaTemplate|MessageBus
priority: 60
description: Domain events go through the outbox
---
```

| Key | Meaning | Default |
| --- | --- | --- |
| `status` | `deprecated`, `superseded`, `rejected`, `proposed` and `draft` are skipped | `accepted` |
| `applies_to` | File globs. Used only if the pull request changes a matching file | every pull request |
| `triggers` | Words or regular expressions (comma separated, use `\|` for alternatives). Used only if one appears in the **added code** | always |
| `priority` | A number. Higher goes first in the prompt and survives when the budget is tight | `50` |
| `description` | One line of notes for people. It is not sent to the model | none |

The reviewer applies them in this order: status, then `applies_to`, then `triggers`, then it packs
the survivors by `priority` (standards before architecture on a tie) until `MAX_CONTEXT_CHARS`.
It logs the decision for every document ("Context plan: ..."), and the PR summary lists the documents used.

## Writing triggers that match real needs

Triggers decide whether a document is relevant, so precision matters in both directions.

* **What is matched.** Only the lines the pull request **adds**, after comments and the contents of
  string literals are removed (Java, C#, Kotlin, Scala, Go, JavaScript/TypeScript, C/C++, Rust, PHP;
  Python, shell, YAML, Ruby; SQL). A word in `// no retry needed` or in `log.info("uses WebClient")`
  therefore never loads a document. Other file types are matched as written.
* **Write calls and types, not loose words.** `\.publish\w*\(` instead of `publish` (which also matches
  `getPublisher`). `RestTemplate|WebClient` and `(client|sender|receiver)\s*\.\s*\w+\(` instead of `retry`,
  `complete` or `acknowledge`, which appear in unrelated code (`future.complete(x)`, `retryCount`).
* **A trigger that is too narrow fails quietly.** A call through a wrapper with an unusual name will not
  match. If a document must never be missed, give it **no triggers** and scope it with `applies_to` only:
  it then loads on every matching pull request and costs its size each time.
* **See what matched.** `python knowledge_check.py --code File.java` prints the exact code that triggered
  a load, for example `trigger 'receiver.complete(' found`.
* **Pin it with routing cases.** For every trigger add one case that must load and one look-alike that must
  not (see "Test your routing"). The look-alikes are where the real bugs hide.
* **A second safety net.** Even when a document loads, the reviewer is told to apply it only when the added
  code touches what it governs, so give every ADR and architecture document an "Applies when" line.

## Rules of thumb

1. **One topic per document.** Security, SQL and one decision per ADR stay easy to maintain and to scope.
2. **Standards: one rule per line** as `- **PREFIX-n** (major|minor|nit) rule text`. Ids must be unique
   across all files; use a different prefix per file (`JAV`, `SQL`, `SEC`, `PHI`, ...).
3. **Write checkable statements.** "Controllers call application services only" can be checked on a diff.
   "Write clean code" cannot.
4. **Scope with `applies_to` first, `triggers` second.** A SQL standard does not belong in a Java review.
   An events ADR belongs only when the code publishes events.
5. **State when an ADR applies** (the template has an "Applies when" line) so the model does not
   enforce it on unrelated code.
6. **Test before you commit.** From the `ai-review` folder:
   `python knowledge_check.py --code path/to/SomeFile.java` shows what a pull request that adds this
   code would load, and why. Then run `python eval/run_eval.py` to confirm the reviewer still behaves.
7. **Never put secrets or real customer data** in these files.

## Test your routing (no model, no cost)

Selection rules are easy to get subtly wrong: a trigger that never matches fails quietly, and a
too-wide `applies_to` just wastes tokens. Routing tests catch both in about a second:

```text
python eval/run_routing.py
```

Each case describes a pull request and what must load, in `eval/routing/project.json`:

```json
{
  "name": "Java code that publishes an event loads the outbox ADR",
  "paths": ["/src/A.java"],
  "code": "eventBus.publish(new Evt());",
  "must_load": ["standards-java", "adr/014-outbox"],
  "must_not_load": ["standards/sql"],
  "order": ["standards-java", "adr/014-outbox"]
}
```

Add one case per scoped document, plus one "must not load" case for the situation where it should
stay out. A failure says why, for example `expected adr/014-outbox to load, but it was skipped: no trigger
found in the added code`. `eval/routing/mechanism.json` tests the selection rules themselves on a
small fixture; keep it passing whenever the loader changes.

## Examples to copy

`examples/` holds finished files in the folder layout the reviewer understands, so you can copy them into your own
`standards/` or `adr/` folder:

| File | What it is |
| --- | --- |
| `examples/standards/general.md` | Language-neutral starter standards (ids `GEN-`). Use with a language file |
| `examples/standards/python.md` | Python (`PY-`) |
| `examples/standards/csharp.md` | C# and ASP.NET Core (`CS-`) |
| `examples/standards/typescript.md` | TypeScript, JavaScript, Node and React (`TS-`) |
| `examples/standards/sql.md` | SQL and migrations (`SQL-`) |
| `examples/adr/014-outbox.md` | An architecture decision with `applies_to` and `triggers` |

They are starting points, not an official standard: read every rule and adapt it. Each language file is scoped to its
own file types. See "Start from an example" in `docs/06-write-your-standards.md` for the steps.

The files in this folder are templates and examples. They are not scanned.
