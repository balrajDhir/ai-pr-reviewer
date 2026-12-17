---
status: accepted
applies_to: *.ts, *.tsx, *.js, *.jsx, *.mjs, *.cjs
priority: 80
description: TypeScript and JavaScript (Node and React) starter standards. Use together with general.md.
---
# TypeScript and JavaScript standards

Version 1.0. Rule ids are stable. Use together with `general.md`, which holds the language-neutral rules. Rules about
types apply to TypeScript only.

## 1. Types and language (TS)

- **TS-1** (major) `strict` mode stays on. No `any` in new code (use `unknown` and narrow it). No `@ts-ignore` or `@ts-expect-error` without a comment that says why.
- **TS-2** (minor) Do not use `!` or `as Type` on data that comes from outside. Validate it with a schema (zod, ajv or similar) at the boundary.
- **TS-3** (minor) Model closed sets with union types or `as const`, and make a `switch` exhaustive with a `never` check.
- **TS-4** (minor) Exported functions declare their return types, and exported object shapes are named types.
- **TS-5** (major) Use `===` and `!==`. Loose equality only for a deliberate `== null`.
- **TS-6** (minor) `const` by default, `let` when reassigned, never `var`.

## 2. Async (TS)

- **TS-7** (major) Every promise is awaited, returned or handled with `.catch`. No floating promises.
- **TS-8** (major) No `async` callback where the result is ignored (`array.forEach(async ...)`). Use `for...of` with `await`, or `Promise.all`.
- **TS-9** (major) Independent calls run in parallel with `Promise.all` or `allSettled`, with bounded concurrency for long lists. No `await` of a remote call inside a tight loop.
- **TS-10** (major) A `try/catch` around `await` rethrows or returns a typed error. No empty catch. Keep the cause (`new Error(message, { cause })`).
- **TS-11** (major) `fetch` and other HTTP calls set a timeout (`AbortSignal.timeout`) and check `response.ok` before reading the body.

## 3. Security (TS)

- **TS-12** (major) No `eval`, `new Function` or `setTimeout` with a string.
- **TS-13** (major) No unsanitised HTML: avoid `innerHTML`, `dangerouslySetInnerHTML` and `document.write`. Use framework escaping or a sanitiser such as DOMPurify.
- **TS-14** (major) No secrets in client-side code or in public environment variables (`NEXT_PUBLIC_`, `VITE_`). Keep session tokens in `httpOnly` cookies rather than `localStorage`.
- **TS-15** (major) Database queries use parameters or the ORM's query builder, never template strings with user input.
- **TS-16** (major) Validate request bodies, params and queries on the server with a schema, and authorise on the server, not only in the UI.
- **TS-17** (major) Node: no `child_process.exec` with interpolated input (use `execFile` with an argument array), and validate file paths (resolve them and check the base directory).
- **TS-18** (major) CORS never uses a wildcard origin with credentials. Cookies set `httpOnly`, `secure` and `sameSite`.
- **TS-19** (major) Do not disable TLS verification (`rejectUnauthorized: false`, `NODE_TLS_REJECT_UNAUTHORIZED=0`).
- **TS-20** (major) Use `crypto.randomUUID` or `crypto.randomBytes`, not `Math.random`, for tokens and ids.

## 4. Correctness (TS)

- **TS-21** (major) Money is held in integer minor units or a decimal library, never floating-point arithmetic. Beware the rounding of `toFixed`.
- **TS-22** (major) Dates are exchanged as UTC ISO-8601. Do not parse other string formats with `new Date(string)`.
- **TS-23** (major) Do not mutate function arguments or shared state, in particular React props and state or Redux state. Copy, or use immutable updates.
- **TS-24** (minor) `sort` and `reverse` mutate, so copy first. Do not use `map` for side effects. Use `Number.isNaN`, not `isNaN`.
- **TS-25** (major) Parse numbers from input with validation and check for `NaN`. Wrap `JSON.parse` of external data and validate the result.

## 5. React and front end (TS), when the change uses it

- **TS-26** (major) Hooks follow the rules: top level only, complete dependency arrays, and effects clean up subscriptions, timers and listeners.
- **TS-27** (minor) List items have stable `key`s (not the array index when the order can change). Do not copy props into state.
- **TS-28** (minor) Interactive elements are real `button` or `a` elements, images have `alt` text and form controls have labels.
- **TS-29** (major) No secrets or personal data in logs, error boundaries or analytics events.

## 6. Structure and tests (TS)

- **TS-30** (minor) No leftover `console.log` or `debugger`. Application code uses the project logger.
- **TS-31** (minor) Naming: `camelCase` variables and functions, `PascalCase` types and components, `UPPER_SNAKE_CASE` constants.
- **TS-32** (minor) No deep imports into another package's internals, and no circular dependencies.
- **TS-33** (minor) Tests use fake timers instead of real waits, await promise assertions (`await expect(...).rejects`), make no network calls and reset mocks between tests.
- **TS-34** (major) The lockfile is committed and dependencies are not `latest`. Check a new package for maintenance and known vulnerabilities.
- **TS-35** (major) No committed `it.only`, `describe.only`, `it.skip` or `test.only`.
