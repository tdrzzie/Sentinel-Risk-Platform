# ADR 0003: Redpanda for Local Kafka-Compatible Development

## Status

Accepted

## Context

Phase 1 must run locally with Docker Compose. Running a full Apache Kafka and ZooKeeper stack is heavier than necessary for a local demo.

## Decision

Use Redpanda as the default Docker Compose broker because it is Kafka-compatible and lightweight. Topic names and bootstrap servers are configuration values, so standard Apache Kafka can be used outside the local demo.

## Consequences

- Local setup is simpler for contributors.
- Kafka-specific behavior such as consumer groups, at-least-once delivery and idempotent persistence remains explicit in the code and docs.
- Operators can replace Redpanda with Apache Kafka by changing deployment configuration.

