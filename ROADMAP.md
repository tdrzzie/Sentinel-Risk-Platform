# Roadmap

## Phase 1: Working Core Platform

Status: complete for the `0.1.0` local reference release, with automated Docker acceptance coverage.

- Canonical schema
- Synthetic transaction generator
- REST and Kafka ingestion
- Validation service
- PostgreSQL persistence
- Basic rule engine
- Baseline model score
- Risk result API
- Docker Compose
- Unit, integration, contract and Docker end-to-end tests

## Phase 2: Explainable ML

- Dataset replay for appropriately licensed synthetic datasets
- Feature engineering pipeline
- Model comparison
- MLflow experiment tracking and registry integration
- SHAP or model-native explanations
- Evaluation reports
- Controlled model promotion and rollback docs

## Phase 3: Production-Style Reliability

- Bounded retry workers with exponential backoff
- Dead-letter replay workflows
- Expanded Prometheus metrics and Grafana dashboards
- Structured logging hardening
- Load testing with measured results
- CI security scans and SBOM generation

## Phase 4: Integration Ecosystem

- Connector SDK expansion
- Webhook adapter with signatures
- Example external-system connector
- Connector-development guide
- Optional Apache Fineract connector
- Optional cloud event adapters
