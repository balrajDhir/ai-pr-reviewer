---
status: accepted
applies_to: *.java
triggers: <a call or type that shows up in code this decision governs, for example \.publish\w*\(|KafkaTemplate>
priority: 60
description: <one line: the decision in plain words>
---
# ADR-<number> <Short decision title>

**Decision:** <One or two sentences, imperative. For example: "Services write domain events to the Outbox table in the same transaction as the state change.">

**Applies when:** <The situation in which the reviewer should check this. For example: "the added code publishes a domain event or message.">

**Reviewer check (severity: major):**
- Flag: <The pattern that violates the decision.>
- Accept: <The pattern that follows the decision.>

**Why:** <Two sentences of context, so the reviewer can explain the finding.>
