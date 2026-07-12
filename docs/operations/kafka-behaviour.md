# Kafka Behavior

SentinelRisk uses at-least-once Kafka consumption. Consumers commit offsets after a handler successfully completes. If a worker fails after database persistence but before publishing or committing, the event may be delivered again. Database idempotency constraints prevent duplicate predictions and alerts.

## Consumer Groups

- `sentinelrisk-validation-service` consumes the raw topic.
- `sentinelrisk-scoring-service` consumes the validated topic.

## Offset Management

Workers disable auto-commit and commit after handler success.

## Partitioning Strategy

Transaction ID is used as the Kafka message key where available. This keeps events for the same transaction on the same partition when the broker uses key-based partitioning.

## Ordering Guarantees

Kafka preserves ordering only within a partition. Cross-account or cross-transaction ordering is not assumed.

## Backpressure

Phase 1 relies on Kafka retention and consumer lag visibility. Rich backpressure controls and lag dashboards are Phase 3 work.

## Producer and Offset Safety

Validation and scoring workers keep one idempotent Kafka producer open for their process lifetime. Consumers disable automatic offset commits and commit only after the handler has either completed normal processing or durably routed a permanent validation failure to PostgreSQL and the dead-letter topic. An unexpected broker, database or handler failure leaves the offset uncommitted so Kafka can redeliver it after recovery.

Repeated valid deliveries are safe because PostgreSQL uniqueness constraints and application-level lookup enforce one transaction and one prediction. High-risk duplicates do not create or publish a second alert.

Correlation IDs travel in canonical event metadata and are copied into scored events, alerts, processing attempts and dead-letter records.
