---
status: accepted
applies_to: *.java
---
# <System or service> architecture

## Layers and allowed dependencies
- Controllers call application services only. They never use repositories or the database directly.
- Application services own business rules and transactions. They use repositories and ports.
- Repositories only access data. They contain no business rules.

## Boundaries
- <Service A> talks to <Service B> only through <the API or the event>. No shared database tables.

## Integration patterns
- <For example: outbound calls go through the shared HTTP client with timeouts and retries.>

## Naming and packages
- <For example: packages are organised by feature: com.<org>.<service>.<feature>.>
