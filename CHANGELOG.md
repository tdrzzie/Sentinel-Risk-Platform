# Changelog

## 0.1.0 - Unreleased

- Added Phase 1 SentinelRisk monorepo scaffold.
- Added canonical transaction schema v1.0.
- Added FastAPI ingestion, lookup, health, readiness and metrics endpoints.
- Added validation and scoring Kafka workers.
- Added PostgreSQL persistence, Alembic migration and idempotency constraints.
- Added synthetic transaction simulator.
- Added baseline risk engine with model score, rules and reason codes.
- Added React dashboard, Prometheus and Grafana configuration.
- Added tests, documentation and open-source project files.
- Added a reproducibly trained Scikit-learn baseline artifact and metrics manifest to Docker builds.
- Added structured API error responses and administrative protection for dead-letter replay.
- Added persistent idempotent Kafka producers, correlation propagation and duplicate alert suppression.
- Added Docker end-to-end acceptance coverage for valid, invalid and duplicate Kafka events.
