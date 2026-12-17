---
status: accepted
applies_to: *.java
priority: 80
description: Core Java coding standards
---
# Java Coding Standards

Version 1.0 · Java 17+ services and libraries · rule ids are stable: cite them in review comments, never renumber.

## 0. How the reviewer applies this standard

- Review only the changed lines; use surrounding code for context. Do not demand refactors of untouched legacy code.
- Cite the rule id (for example `ERR-1`). If a real issue matches no rule, cite `general best practice`.
- On conflict the order is: ADRs and service design documents, then this standard, then general best practice.
- Severity: `major` = defect or security, data-integrity or reliability risk, fix before merge. `minor` = maintainability or convention gap. `nit` = optional polish. Security, correctness and data rules are never downgraded.
- Do not flag: formatting or import order (Spotless/Checkstyle enforce it), generated code, unchanged lines, `var` where the type is obvious, patterns the project already standardised on (Lombok, MapStruct), micro-optimisations without evidence, or an issue already mitigated elsewhere in the diff.
- Prefer few, high-confidence findings. State the risk and a concrete fix.

## 1. Language baseline (LNG)

- **LNG-1** (minor) Use modern Java where it simplifies code: records for immutable data carriers, sealed types, switch expressions, text blocks, pattern matching for `instanceof`.
- **LNG-2** (minor) No raw types and no unchecked casts without a comment explaining why they are safe. Keep `@SuppressWarnings` narrow and justified. Avoid `@SneakyThrows`.
- **LNG-3** (minor) Prefer `final` fields and immutability; do not reassign method parameters.
- **LNG-4** (nit) Use `var` only when the type is obvious from the right-hand side.

## 2. Design and structure (DES)

- **DES-1** (major) Layering: controllers and handlers only map and delegate (no business logic, no repository access). Services own business rules and transactions. Repositories only access data.
- **DES-2** (major) Constructor injection with `final` fields. No field or setter injection, no service locators, no `new` for collaborators in business code.
- **DES-3** (minor) Methods do one thing: guideline at most 50 lines, cyclomatic complexity at most 10, at most 5 parameters (use a record or parameter object). A method over 100 lines is `major`.
- **DES-4** (minor) Classes have one responsibility (guideline at most 400 lines). Prefer composition over inheritance and avoid hierarchies deeper than two levels.
- **DES-5** (major) Do not expose mutable internals: return unmodifiable views or copies, and copy incoming mutable collections, arrays or dates before storing them.
- **DES-6** (major) No mutable static state and no stateful singletons outside framework-managed beans.
- **DES-7** (major) `Optional` is for return types only: never a field, parameter or collection element. Never call `get()` without checking; prefer `orElseThrow`.
- **DES-8** (minor) Never return `null` for collections, arrays or strings meant to be empty; return empty values or `Optional`.
- **DES-9** (major) Override `equals` and `hashCode` together, on stable fields only. Never use mutable objects as map keys. JPA entities compare by id or business key (see DAT-6).
- **DES-10** (minor) Use enums, sealed types or value objects instead of raw strings or ints for closed sets of values (status, type codes).

## 3. API and contracts (API)

- **API-1** (major) Never expose persistence entities in APIs; use dedicated request and response DTOs (records).
- **API-2** (major) Validate all external input at the boundary (`@Valid` with Bean Validation constraints, explicit checks elsewhere) and reject invalid values with 4xx.
- **API-3** (major) Correct HTTP semantics and status codes. Return errors as RFC 9457 Problem Details (or the org error schema) from one global handler. Never leak stack traces, SQL or internal class names.
- **API-4** (major) Stay backward compatible for existing consumers: additive fields only, no removed, retyped or re-meant fields. Breaking changes need a new version.
- **API-5** (major) List endpoints and queries are paginated with an enforced maximum page size; no unbounded result sets.
- **API-6** (major) Mutations with external side effects (payments, refunds, orders, notifications) are idempotent or accept an idempotency key, because clients and gateways retry.
- **API-7** (minor) Update the OpenAPI spec or annotations together with any API change.

## 4. Error handling (ERR)

- **ERR-1** (major) Never swallow exceptions: no empty catch blocks and no catch-and-ignore. If ignoring is intentional, catch the narrowest type and comment why.
- **ERR-2** (major) Do not catch `Throwable` or `Error`. Catch `Exception` only at boundaries (global handler, thread or job entry point).
- **ERR-3** (major) Preserve the cause when wrapping or rethrowing: `new XyzException("context", e)`.
- **ERR-4** (minor) Log or rethrow, not both. Log once, at the boundary that handles the error.
- **ERR-5** (major) Use try-with-resources for every `AutoCloseable` (streams, connections, readers, HTTP responses); no manual close in `finally`.
- **ERR-6** (major) On `InterruptedException`, restore the flag (`Thread.currentThread().interrupt()`) or rethrow. Never ignore it.
- **ERR-7** (minor) Use domain-specific unchecked exceptions for business and programming errors; checked exceptions only when callers can recover. Messages carry context ids, never secrets or PII/PHI.
- **ERR-8** (minor) Fail fast: validate arguments of public methods early (`Objects.requireNonNull`, `IllegalArgumentException`, `IllegalStateException`).
- **ERR-9** (major) No `e.printStackTrace()`, no `System.out`/`System.err`, and no exceptions for normal control flow.

## 5. Concurrency (CON)

- **CON-1** (major) Shared mutable state must be thread-safe: prefer immutability, then `ConcurrentHashMap`, atomics or confinement. A `HashMap`, `ArrayList` or `SimpleDateFormat` field in a singleton bean is a defect.
- **CON-2** (major) No raw `new Thread`. Use managed executors (or virtual threads where the platform standard allows) with bounded queues, named threads and orderly shutdown. No unbounded pools for request work.
- **CON-3** (major) `CompletableFuture`: pass an explicit executor, handle failures (`handle` or `exceptionally`) and set timeouts (`orTimeout`). Never `join` or `get` without a timeout on a request thread.
- **CON-4** (major) Keep `synchronized` and lock sections tiny. No blocking I/O or remote calls while holding a lock. Never lock on publicly reachable objects, strings or boxed values.
- **CON-5** (major) `@Transactional` is not applied to private methods or self-invocation. Never hold a transaction open across a remote call.
- **CON-6** (minor) Scheduled jobs in multi-instance deployments need a distributed lock or single-leader guarantee and must be idempotent.

## 6. Data access (DAT)

- **DAT-1** (major) Parameterised statements only (`PreparedStatement`, named parameters, Spring Data). Never concatenate or format user input into SQL or JPQL (see SEC-2).
- **DAT-2** (major) Avoid N+1 queries: no repository or remote calls inside loops; use joins, fetch joins, `IN` batches or projections.
- **DAT-3** (major) Declare transactions at the service layer, keep them short, and use `readOnly = true` for queries.
- **DAT-4** (major) Schema changes go through the migration tool (Flyway or Liquibase), stay backward compatible (expand, then contract), and applied migrations are never edited.
- **DAT-5** (minor) No `SELECT *` in hand-written SQL. A new filter or sort column needs an index decision noted in the PR.
- **DAT-6** (major) JPA: collections are `LAZY`; `@Enumerated(EnumType.STRING)`; no Lombok `@Data` on entities; `toString`, `equals` and `hashCode` must not touch lazy associations.
- **DAT-7** (major) Queries on tenant, customer or patient data always include the ownership or tenant filter.

## 7. Security (SEC)

- **SEC-1** (major) No hardcoded secrets (passwords, keys, tokens, connection strings, certificates) in code, tests or committed config. Use Key Vault, managed identity or environment injection.
- **SEC-2** (major) No injection: user input must never reach SQL, JPQL, OS commands, `ProcessBuilder`, LDAP or SpEL/template engines unescaped or unparameterised. Use allow-lists.
- **SEC-3** (major) Every endpoint enforces authentication and authorisation (`@PreAuthorize` or equivalent), including object-level checks so callers only read or change their own resources (no IDOR).
- **SEC-4** (major) Validate file paths and names from input (`normalize`, then confirm the path stays inside the base directory). Validate URLs from input against an allow-list (SSRF).
- **SEC-5** (major) Never disable TLS or hostname verification: no trust-all `TrustManager`, no `HostnameVerifier` that returns true.
- **SEC-6** (major) Cryptography uses vetted JCA or library primitives only (AES-GCM, SHA-256 or stronger, RSA-OAEP, ECDSA). No MD5, SHA-1, DES, ECB mode or custom crypto for security purposes. Use `SecureRandom` for tokens and ids. Never reuse IVs or nonces.
- **SEC-7** (major) No Java deserialization of untrusted data (`ObjectInputStream`). Keep Jackson default typing disabled. Disable external entities (XXE) on every XML parser.
- **SEC-8** (major) Passwords are never stored or compared in plain text; use the framework password encoder (bcrypt or argon2) and constant-time comparison.
- **SEC-9** (major) Sensitive personal and health data (PII/PHI) is minimised, never placed in URLs, logs or error messages, and encrypted in transit and at rest per policy.
- **SEC-10** (major) New or upgraded dependencies must not introduce known critical or high CVEs. Pin versions and justify new libraries.
- **SEC-11** (major) CORS: no wildcard origin with credentials. Keep CSRF protection on for browser-session flows.
- **SEC-12** (minor) Log security events (auth failure, access denied, privilege change) without sensitive values.

## 8. Logging and observability (LOG)

- **LOG-1** (major) Use SLF4J (`private static final Logger`). No `System.out`, `printStackTrace` or direct use of other logging frameworks.
- **LOG-2** (major) Never log secrets, tokens, passwords, full request or response bodies, or PII/PHI. Log identifiers (orderId, correlationId) instead.
- **LOG-3** (minor) Parameterised messages (`log.info("Refund {} created", id)`), never string concatenation. Guard only expensive argument computation.
- **LOG-4** (minor) Levels: ERROR needs action; WARN is unexpected but handled; INFO is a business milestone (not per loop iteration); DEBUG is diagnostics.
- **LOG-5** (minor) Log an exception once, with the stack trace as the last argument, and include the context needed to find the entity.
- **LOG-6** (minor) Propagate correlation and trace ids (MDC or OpenTelemetry) across threads, async calls and outbound requests.
- **LOG-7** (minor) New external calls and critical flows expose metrics (latency, error count) and a health signal.

## 9. Performance and resilience (PRF)

- **PRF-1** (major) Every outbound call (HTTP, DB, queue, cache) has explicit connect and read timeouts.
- **PRF-2** (major) Retry only idempotent operations, bounded, with exponential backoff and jitter. Use a circuit breaker or bulkhead for flaky dependencies. No infinite retry loops.
- **PRF-3** (major) Bound memory: stream or page large files and result sets; never load unbounded data into memory.
- **PRF-4** (major) No I/O or remote calls inside tight loops; batch instead. Reuse HTTP clients and connection pools; never create a client per request.
- **PRF-5** (major) Caches have a size limit, a TTL and an invalidation story. Keys include tenant or user scope when the data is scoped.
- **PRF-6** (minor) Precompile `Pattern`s, use `StringBuilder` in loops, avoid boxing in hot paths. Do not optimise without evidence.
- **PRF-7** (minor) Streams: no side effects in `map` or `filter`; avoid `parallelStream()` on request paths; prefer a plain loop when clearer.

## 10. Correctness (COR)

- **COR-1** (major) Money and exact decimals use `BigDecimal` (built from `String` or `valueOf`, with explicit scale and `RoundingMode`) or integer minor units; never `float` or `double`. Compare with `compareTo`, not `equals`.
- **COR-2** (major) Use `java.time` only (`Instant`, `LocalDate`, `ZonedDateTime`); store and transmit UTC. Inject a `Clock` instead of calling `Instant.now()` in business logic. No `Date`, `Calendar` or `SimpleDateFormat`.
- **COR-3** (major) Compare strings with `equals`. Specify `StandardCharsets.UTF_8`, and `Locale.ROOT` for case conversion and formatting of identifiers.
- **COR-4** (major) Prevent null pitfalls: unboxing nulls, chained calls on possibly-null results, `Optional.get`. Annotate nullability on public APIs.
- **COR-5** (minor) A `switch` over enums or sealed types is exhaustive, without a silent `default` that hides new values.
- **COR-6** (major) Do not modify a collection while iterating it. `List.of` and `Stream.toList()` return unmodifiable lists; do not mutate them.
- **COR-7** (minor) Guard against integer overflow on counters, sizes and minor-unit amounts (`Math.addExact`, `long`).
- **COR-8** (major) Business rules from the linked story and acceptance criteria are implemented completely, including boundaries (limits, thresholds, date cut-offs) and error paths.

## 11. Messaging and events (MSG)

- **MSG-1** (major) Consumers are idempotent (deduplicate by message or business key): delivery is at-least-once and may reorder.
- **MSG-2** (major) State change and event publication must be atomic. Use the transactional outbox (or the pattern in the service ADR); do not publish directly to the broker as a separate step after the database commit.
- **MSG-3** (major) Poison messages go to a dead-letter queue after bounded retries; a consumer never blocks a queue or partition forever.
- **MSG-4** (minor) Event schemas are versioned and backward compatible. No PII/PHI in events unless the contract requires it.

## 12. Testing (TST)

- **TST-1** (major) New or changed behaviour has automated tests. A bug fix includes a regression test that fails without the fix.
- **TST-2** (major) Each acceptance criterion in the linked story maps to at least one test. Cover boundaries, null or empty input and error paths.
- **TST-3** (major) Tests are deterministic: no `Thread.sleep`, real clock, unseeded randomness, shared state between tests or external network. Use `Clock`, Awaitility and fixed seeds.
- **TST-4** (minor) JUnit 5 and AssertJ. Mockito only for collaborators (never the class under test or simple value objects). Assertions verify behaviour, not just that code ran.
- **TST-5** (minor) Test names describe behaviour (`rejectsRefund_whenOrderOlderThan90Days`); arrange-act-assert; no loops or conditionals in tests.
- **TST-6** (minor) Integration tests for DB, messaging and HTTP boundaries use real dependencies (Testcontainers), not an in-memory database that behaves differently from production.
- **TST-7** (minor) Target at least 80% line coverage on new code, with branch coverage on critical logic. Do not add assertion-free tests to chase coverage.

## 13. Naming and documentation (NAM)

- **NAM-1** (minor) Java conventions: `PascalCase` types, `camelCase` methods and variables, `UPPER_SNAKE_CASE` constants, lowercase packages (`com.<org>.<service>.<feature>`).
- **NAM-2** (minor) Names express intent: methods are verbs, booleans read as predicates (`isActive`, `hasRefund`), collections are plural. No abbreviations or single-letter names beyond loop indices and lambdas.
- **NAM-3** (minor) No magic numbers or strings; use named constants, enums or configuration.
- **NAM-4** (minor) Comments explain why, not what. No commented-out code. A `TODO` references a ticket id. Shared libraries document their public API with Javadoc; do not ask for Javadoc on service or internal classes.
- **NAM-5** (nit) Avoid `Impl`, `Manager`, `Helper` and `Util` names that hide responsibility, and `I` prefixes on interfaces.

## 14. Dependencies and configuration (DEP)

- **DEP-1** (major) Versions come from the BOM or dependency management. No version ranges, `LATEST` or `SNAPSHOT` in release builds.
- **DEP-2** (minor) No unused dependencies and no duplicates of the same purpose (for example two JSON libraries).
- **DEP-3** (major) Configuration is externalised and typed (`@ConfigurationProperties` or equivalent). No environment-specific URLs, ids or credentials in code.
- **DEP-4** (minor) Feature flags have an owner and a removal plan.

## 15. Spring Boot specifics (SPR), only if the service uses Spring

- **SPR-1** (major) Constructor injection; no `@Autowired` on fields.
- **SPR-2** (major) Errors are mapped in one `@RestControllerAdvice`; controllers do not catch exceptions to build responses.
- **SPR-3** (major) Actuator endpoints beyond health and info are secured; never expose `env`, `heapdump` or `beans` publicly.
- **SPR-4** (minor) Prefer a validated `@ConfigurationProperties` class (`@Validated`) over scattered `@Value`.
- **SPR-5** (minor) No `@Transactional` on controllers. Do not combine `@Async` and `@Transactional` expecting the transaction to propagate.
- **SPR-6** (minor) Prefer slice tests (`@WebMvcTest`, `@DataJpaTest`) over `@SpringBootTest` when a full context is not needed.

## 16. Reference examples

ERR-1 and ERR-3:
```java
// Bad
try { client.send(request); } catch (Exception e) { }
// Good
try { client.send(request); }
catch (IOException e) { throw new NotificationException("send failed for order " + orderId, e); }
```

SEC-2 and DAT-1:
```java
// Bad
jdbc.query("SELECT * FROM users WHERE id = " + id, mapper);
// Good
jdbc.query("SELECT id, name FROM users WHERE id = ?", mapper, id);
```

COR-1:
```java
// Bad
double total = price * 1.0825;
// Good
BigDecimal total = price.multiply(new BigDecimal("1.0825")).setScale(2, RoundingMode.HALF_UP);
```

DES-2 and SPR-1:
```java
// Bad
@Autowired private RefundService refundService;
// Good
private final RefundService refundService;
public RefundController(RefundService refundService) { this.refundService = refundService; }
```

ERR-6:
```java
catch (InterruptedException e) {
    Thread.currentThread().interrupt();
    throw new IllegalStateException("interrupted while waiting", e);
}
```

LOG-2 and LOG-3:
```java
// Bad
log.info("Created refund for " + request);   // may contain PII/PHI
// Good
log.info("Created refund {} for order {}", refund.id(), orderId);
```
