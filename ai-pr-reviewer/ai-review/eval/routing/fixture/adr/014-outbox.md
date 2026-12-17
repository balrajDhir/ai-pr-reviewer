---
status: accepted
applies_to: *.java
triggers: \.publish\w*\(|KafkaTemplate|MessageBus
priority: 60
description: Domain events use the transactional outbox
---
# ADR-014 Outbox

**Applies when:** the added code publishes an event or message.
**Reviewer check (severity: major):** flag a direct broker publish after the database save.
