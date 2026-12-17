---
status: accepted
applies_to: *.py, *.cs, *.ts, *.tsx, *.js, *.jsx, *.mjs, *.cjs, *.go, *.rb, *.php, *.kt, *.swift, *.rs, *.c, *.cc, *.cpp, *.h
priority: 85
description: Language-neutral starter standards. Use alone, or next to a language file (python, csharp, typescript).
---
# General standards (any language)

Version 1.0. Rule ids are stable: cite them in review comments and never renumber them.

## 0. How the reviewer applies this standard

- Review only the changed lines; use the surrounding code for context. Do not demand refactors of untouched code.
- Cite the rule id (for example `GEN-3`). If a real issue matches no rule, cite `general best practice`.
- When a language standard has a more specific rule for the same issue, cite that rule and report the issue once.
- On conflict the order is: ADRs and design documents, then language standards, then this file.
- Severity: `major` is a defect or a security, data-integrity or reliability risk, to fix before merge. `minor` is a maintainability or convention gap. `nit` is optional polish. Security and data rules are never downgraded.
- Do not flag formatting or import order (a formatter enforces it), generated code, unchanged lines, or an issue already handled elsewhere in the diff.
- Prefer a few high-confidence findings. State the risk and a concrete fix.

## 1. Security (GEN)

- **GEN-1** (major) No hard-coded secrets (passwords, keys, tokens, connection strings, certificates) in code, tests or committed configuration. Use a secret store or environment injection.
- **GEN-2** (major) No injection: untrusted input never reaches SQL, shell commands, template engines or file paths unescaped or unparameterised. Use parameterised queries and allow-lists.
- **GEN-3** (major) Every handler that exposes data or changes state checks authentication and authorisation, including that the caller may access that particular object (no insecure direct object reference).
- **GEN-4** (major) Validate all external input (HTTP, queues, files, environment) at the boundary: type, size, range and format. Reject what is invalid.
- **GEN-5** (major) Never disable TLS or certificate verification, and never accept every certificate.
- **GEN-6** (major) Use vetted cryptography libraries only. No MD5 or SHA-1 for security, no ECB mode, no home-made schemes. Use the platform's secure random source for tokens and ids.
- **GEN-7** (major) Passwords are hashed with a slow, salted algorithm (bcrypt, scrypt, Argon2). They are never stored, logged or compared in plain text.
- **GEN-8** (major) Never deserialize untrusted data with a mechanism that can create arbitrary objects. Prefer plain data formats such as JSON, and validate the result.
- **GEN-9** (major) Personal, financial and health data is minimised, kept out of URLs, logs and error messages, and protected in transit and at rest.
- **GEN-10** (minor) A new dependency is justified, version-pinned and free of known critical vulnerabilities.

## 2. Errors and resources (GEN)

- **GEN-11** (major) Never swallow errors: no empty catch or except blocks and no catch-and-ignore. If ignoring is intentional, catch the narrowest type and say why.
- **GEN-12** (major) Keep the cause and the stack trace when wrapping or rethrowing an error.
- **GEN-13** (major) Release files, connections, locks and streams deterministically with the language's scoped construct, on error paths too.
- **GEN-14** (major) Every call to another service, database or queue has a timeout. Retries are bounded, back off, and apply only to operations that are safe to repeat.
- **GEN-15** (minor) Fail fast: validate arguments and state early, with errors that say what was wrong and carry no secrets or personal data.
- **GEN-16** (major) Responses to callers never expose stack traces, SQL, internal paths or class names.

## 3. Correctness and data (GEN)

- **GEN-17** (major) Money and exact decimals use a decimal or integer minor-unit type, never binary floating point. Round explicitly.
- **GEN-18** (major) Store and exchange timestamps in UTC with an explicit zone, and never compare naive local times. Inject a clock into business logic so it can be tested.
- **GEN-19** (major) State shared by several threads, tasks or requests is protected or avoided. Prefer immutable data.
- **GEN-20** (major) Do not modify a collection while iterating over it.
- **GEN-21** (major) Operations with external side effects (payments, refunds, emails, orders) are idempotent or take an idempotency key, because clients and networks retry.
- **GEN-22** (major) Database changes are compatible with the version that is still running: add before you remove, and never edit a migration that has been applied.
- **GEN-23** (major) Queries are bounded: list endpoints paginate, nothing loads an unbounded result into memory, and there are no queries inside loops.
- **GEN-24** (major) The acceptance criteria of the linked user story are implemented completely, including boundaries (limits, thresholds, date cut-offs) and error paths.

## 4. Logging (GEN)

- **GEN-25** (major) Never log secrets, tokens, passwords, full request or response bodies, or personal data. Log identifiers instead.
- **GEN-26** (minor) Use the project's logger, not print or console output. Levels: error needs action, warning is unexpected but handled, info is a business milestone, debug is diagnostics.
- **GEN-27** (minor) Log an error once, with its stack trace and the ids needed to find the cause. Do not log and rethrow at every layer.

## 5. Tests (GEN)

- **GEN-28** (major) New or changed behavior has automated tests. A bug fix includes a regression test that fails without the fix.
- **GEN-29** (major) Each acceptance criterion maps to at least one test. Cover boundaries, empty input and error paths.
- **GEN-30** (major) Tests are deterministic: no fixed sleeps, real clocks, unseeded randomness, shared state between tests or live network calls.
- **GEN-31** (minor) A test name states the behavior, a test has one reason to fail, and tests contain no loops or conditions. Mock collaborators, not the code under test.

## 6. Design and readability (GEN)

- **GEN-32** (minor) Keep functions small and single-purpose (guideline: at most 50 lines and 5 parameters). Prefer composition to deep inheritance.
- **GEN-33** (minor) Handlers and controllers only map input and delegate. Business rules live in services, and data access lives in one place.
- **GEN-34** (minor) Names express intent. No magic numbers or strings: use named constants or configuration.
- **GEN-35** (minor) Comments explain why, not what. No commented-out code. A TODO names a ticket.
- **GEN-36** (major) Configuration is external. No environment-specific URLs, ids or credentials in code.
- **GEN-37** (minor) Changed code has no dead code, unused parameters or unused imports.
- **GEN-38** (minor) Public interfaces stay backward compatible: no removed or retyped fields and no changed meaning without a new version.
