---
status: accepted
applies_to: *.cs
priority: 80
description: C# and ASP.NET Core starter standards. Use together with general.md.
---
# C# standards

Version 1.0. Rule ids are stable. Use together with `general.md`, which holds the language-neutral rules.

## 1. Language and async (CS)

- **CS-1** (minor) Nullable reference types are enabled in new code and nulls are handled explicitly. The null-forgiving `!` is not used to silence a warning without a reason.
- **CS-2** (major) No `async void` except for event handlers. Async methods return `Task` or `ValueTask`, end in `Async`, and pass a `CancellationToken` through.
- **CS-3** (major) Never block on async code with `.Result`, `.Wait()` or `.GetAwaiter().GetResult()`. Use `await` all the way up.
- **CS-4** (major) No fire-and-forget tasks. Background work goes through `BackgroundService` or `IHostedService`, with its errors handled.
- **CS-5** (minor) Library code uses `ConfigureAwait(false)`. ASP.NET Core application code does not need it.
- **CS-6** (major) Never `lock` on `this`, a `Type` or a string. Use `SemaphoreSlim` for asynchronous locking.
- **CS-7** (major) Shared mutable state in singletons and static fields is thread-safe (immutable types, `ConcurrentDictionary`, locks).
- **CS-8** (minor) Use records for immutable data carriers and `var` only when the type is obvious.

## 2. Errors and resources (CS)

- **CS-9** (major) No empty catch blocks and no swallowed exceptions. `catch (Exception)` belongs only at boundaries such as global handlers.
- **CS-10** (major) Rethrow with `throw;`, never `throw ex;`, which resets the stack trace. Wrap with an inner exception when adding context.
- **CS-11** (major) Dispose `IDisposable` and `IAsyncDisposable` with `using` or `await using`.
- **CS-12** (major) Do not create an `HttpClient` per request. Use `IHttpClientFactory`, typed clients or one shared instance, with a timeout and a resilience policy (Polly or `Microsoft.Extensions.Http.Resilience`).

## 3. Security (CS)

- **CS-13** (major) Queries are parameterised (`SqlParameter`, Dapper parameters). In EF Core use `FromSql` or `FromSqlInterpolated` with interpolated values, and never concatenate into `FromSqlRaw`.
- **CS-14** (major) Endpoints require `[Authorize]` or a policy by default. `[AllowAnonymous]` needs a reason, and handlers check that the caller owns the resource.
- **CS-15** (major) Do not bind request bodies directly to EF entities (over-posting). Use DTOs or records and validate them (`[ApiController]`, data annotations or FluentValidation).
- **CS-16** (major) No `BinaryFormatter` or `NetDataContractSerializer`, and no Json.NET `TypeNameHandling` other than `None`, on untrusted data.
- **CS-17** (major) Secrets come from user secrets, Key Vault or environment variables, never from a committed `appsettings.json`.
- **CS-18** (major) Do not disable certificate validation (`DangerousAcceptAnyServerCertificateValidator`, callbacks that return `true`).
- **CS-19** (major) Use `RandomNumberGenerator`, not `Random`, for tokens and secrets. Hash passwords with ASP.NET Core Identity or another vetted library.
- **CS-20** (major) CORS lists explicit origins. Never `AllowAnyOrigin()` together with credentials.

## 4. Data access (CS)

- **CS-21** (major) No N+1 queries: use `Include` or a projection (`Select`) instead of loading related data in a loop. Read-only queries use `AsNoTracking()`.
- **CS-22** (major) Filter and paginate in the database. Do not call `ToList()` on a whole table or before `Where`.
- **CS-23** (major) A `DbContext` is scoped to one request or unit of work. It is not shared across threads or stored in a singleton.
- **CS-24** (major) Money uses `decimal`, never `float` or `double`. Round with `Math.Round` and an explicit `MidpointRounding`.
- **CS-25** (major) Use `DateTimeOffset` or UTC. No `DateTime.Now` in business logic: inject `TimeProvider`.

## 5. Structure and logging (CS)

- **CS-26** (major) Constructor injection. No service locator (`GetService` in business code), and no captive dependency (a singleton must not take a scoped service).
- **CS-27** (minor) Controllers and minimal-API handlers map and delegate. Business rules live in services.
- **CS-28** (minor) Configuration uses the options pattern (`IOptions<T>`) with validation, not `Configuration["..."]` scattered through business code.
- **CS-29** (minor) Log with `ILogger<T>` and message templates (`LogInformation("Order {OrderId} created", id)`), never string interpolation. Never log secrets or personal data.
- **CS-30** (minor) Errors reach callers as `ProblemDetails` from one exception-handling middleware, without exception messages or stack traces.

## 6. Style and tests (CS)

- **CS-31** (minor) Naming: `PascalCase` for types, methods and properties, `camelCase` for locals and parameters, `_camelCase` for private fields, and an `I` prefix for interfaces.
- **CS-32** (minor) Do not return `null` for collections. Expose `IReadOnlyList<T>` instead of a public mutable list.
- **CS-33** (minor) Compare and parse identifiers and stored data with `StringComparison.Ordinal` and `CultureInfo.InvariantCulture`.
- **CS-34** (minor) Tests are deterministic: no `Thread.Sleep`, an injected `TimeProvider`, and `[Theory]` for data-driven cases.
