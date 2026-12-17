---
status: accepted
applies_to: *.java
triggers: \.publish\w*\(|KafkaTemplate|MessageBus|EventPublisher|convertAndSend
priority: 60
description: Domain events go through the transactional outbox
---
# ADR-014 Use the transactional outbox for domain events

**Decision:** Services must not publish to the message broker inside a request. They write the event to the Outbox table in the same database transaction as the state change, and a relay publishes it.

**Applies when:** the added code publishes a domain event or a message to a broker.

**Reviewer check (severity: major):**
- Flag: a broker or event-bus publish call made directly from a service, controller or listener after the database save.
- Accept: a call that inserts into the Outbox table inside the same transaction as the change; the outbox relay itself may call the broker.

**Why:** Publishing after the commit can lose the event if the process fails in between. The outbox guarantees the event is sent if and only if the change is saved.
