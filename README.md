# SentinelRisk

SentinelRisk is a production-style real-time transaction risk platform built with synthetic financial data and extensible integration adapters.

It ingests transaction events, validates a versioned canonical schema, enriches events with derived features, produces explainable advisory risk scores, generates alerts and exposes operational metrics.

## What It Is Not

SentinelRisk is not a production banking fraud-detection system and does not include validated financial decisioning models. The repository does not require access to a real bank, proprietary transaction system or confidential customer data.

> SentinelRisk is an educational and engineering reference platform. Its bundled models, rules and synthetic datasets are not validated for real financial decision-making. Organisations adopting SentinelRisk must perform their own security assessment, regulatory review, model validation, fairness testing and operational testing.

## Who Can Use It

SentinelRisk is designed for engineers, architects, ML practitioners and open-source contributors who want to study or extend real-time transaction-risk architecture. Banks, fintechs, payment processors, mobile-money providers, e-commerce platforms, core banking systems and other transaction-producing applications can integrate with it through adapters, subject to their own governance and validation processes.

## Phase 1 Scope

Implemented in this repository:

- Canonical transaction schema version `1.0`
- REST ingestion and batch ingestion
- Kafka-compatible ingestion through Redpanda or Apache Kafka
- Validation service with dead-letter routing
- Scoring service with idempotent persistence
- Synthetic transaction simulator
- PostgreSQL storage and Alembic migration
- Basic rule engine and reproducibly trained Scikit-learn baseline model
- Explainable risk responses with reason codes
- Alerts for high and critical advisory results
- FastAPI health, readiness, metrics and operational endpoints
- Prometheus and Grafana local observability
- React dashboard for synthetic demo operations
- Unit, integration, contract and Docker end-to-end acceptance tests

The `0.4.0` development line completes the local connector ecosystem with signed webhook ingestion and reference mappings for Apache Fineract, CloudEvents 1.0 and AWS EventBridge. Provider deployment, account provisioning and cloud infrastructure remain deployment-specific work.

The `0.2.0` development line adds checkpointed dataset replay, historical features, three-candidate model comparison, persistent MLflow tracking and registry workflows, guarded SHAP/model-native explanations, controlled validation/promotion/rollback, hot model reload, and labelled evaluation metrics. See `docs/model-governance/phase-2-workflow.md`.

## Architecture

SentinelRisk follows a ports-and-adapters structure:

```text
External system / Simulator
          |
          v
REST or Kafka adapter
          |
          v
Canonical transaction schema
          |
          v
Validation service -> dead-letter topic/table on permanent failure
          |
          v
Scoring service -> PostgreSQL + scored topic + alerts topic
          |
          v
API and Dashboard
```

Core scoring code is independent of REST, Kafka and individual source systems. See `docs/architecture/phase-1-architecture.md` and `docs/architecture/adr`.

## Local Setup

```bash
git clone https://github.com/tdrzzie/Sentinel-Risk-Platform.git
cd sentinel-risk-platform
cp .env.example .env
docker compose up --build
```

Services:

- API: http://localhost:8000
- API docs: http://localhost:8000/docs
- Dashboard: http://localhost:5173
- Prometheus: http://localhost:9090
- Grafana: http://localhost:3000
- MLflow: http://localhost:5000
- Kafka-compatible bootstrap: `localhost:19092`

Default demo API keys are in `.env.example`. Do not use them outside local development.

## Demo Workflow

Start the stack:

```bash
docker compose up --build
```

Publish synthetic Kafka events:

```bash
docker compose --profile demo up transaction-simulator
```

Or submit a transaction through REST:

```bash
curl -X POST http://localhost:8000/api/v1/transactions \
  -H "Content-Type: application/json" \
  -H "X-API-Key: demo-integration-key" \
  -H "Idempotency-Key: demo-request-1" \
  --data @schemas/examples/valid-transfer.json
```

Fetch the risk result:

```bash
curl http://localhost:8000/api/v1/transactions/txn_019283/risk
```

## API Examples

REST endpoints include:

```text
POST /api/v1/transactions
POST /api/v1/transactions/batch
GET  /api/v1/transactions
GET  /api/v1/transactions/{transaction_id}
GET  /api/v1/transactions/{transaction_id}/risk
GET  /api/v1/alerts
GET  /api/v1/dead-letter-events
GET  /api/v1/models/active/performance
POST /api/v1/models/{registry_version}/validate
POST /api/v1/models/{registry_version}/promote
POST /api/v1/models/{registry_version}/rollback
GET  /health
GET  /ready
GET  /metrics
```

Example risk response:

```json
{
  "transactionId": "txn_019283",
  "riskScore": 62.4,
  "riskLevel": "HIGH",
  "recommendedAction": "REVIEW",
  "modelVersion": "baseline-risk-model:1",
  "reasons": [
    {
      "code": "UNUSUAL_AMOUNT",
      "description": "The amount is significantly higher than configured or recent-account thresholds.",
      "contribution": 0.24
    }
  ],
  "rulesTriggered": ["HIGH_AMOUNT"],
  "scoredAt": "2026-07-12T08:30:02Z"
}
```

## Kafka Event Examples

Default topics:

```text
sentinelrisk.transactions.raw
sentinelrisk.transactions.validated
sentinelrisk.transactions.scored
sentinelrisk.alerts
sentinelrisk.transactions.retry
sentinelrisk.transactions.dlq
```

Publish canonical events to `sentinelrisk.transactions.raw`. The schema is documented in `schemas/transaction-event-v1.json`, with an example at `schemas/examples/valid-transfer.json`.

## Model Limitations

Phase 1 builds a reproducible Scikit-learn baseline artifact from seeded synthetic data and loads it in the API and scoring containers. A deterministic scorer is retained only as an explicitly logged fallback when no artifact is configured. The generated manifest records precision, recall, F1, ROC-AUC, PR-AUC, false-positive rate, confusion matrix and measured inference latency. No included model is validated for real financial decision-making.

## Security Considerations

Local defaults include API-key support, request-size limits, simple rate limiting, secure HTTP headers, structured logging helpers and log redaction utilities. Production deployments should use TLS, a secrets manager, organisation-specific identity management, least-privilege database users, vulnerability scanning, secret scanning and model governance controls.

Never log authentication secrets, complete API keys, passwords, raw access tokens or sensitive customer details.

## Build a Connector

Implement `sentinelrisk.connectors.InputAdapter`, declare supported source versions and map payloads into `CanonicalTransaction`. The SDK includes adapter registration, idempotency hooks and timestamped HMAC webhook verification. Preserve approved source fields in `metadata` and keep source-system code outside the risk engine. See `docs/integrations/building-connectors.md`.

## Developer Commands

```bash
make setup
make start
make stop
make test
make lint
make format
make type-check
make train-model
make seed
make simulate
```

## Testing

```bash
python -m pytest
```

Fast tests use SQLite for idempotency and API behavior. To verify PostgreSQL and Kafka end to end against a running stack:

```bash
docker compose up -d --build
make test-docker
```

The Docker suite verifies topic creation, valid scoring, invalid-event dead lettering, administrative replay, retry-worker republishing, duplicate suppression, persisted features/predictions/reasons/alerts/attempts, metrics and API retrieval.

Phase 3 reliability behavior and the measured local load baseline are documented in
`docs/operations/phase-3-reliability.md`. Run the same bounded workload with:

```bash
make load-test REQUESTS=100 CONCURRENCY=10
```

## Known Phase 1 Limitations

- Historical risk features use up to 500 persisted account transactions rather than a dedicated online feature store.
- Retries are bounded and use exponential backoff, but the local retry worker sleeps per consumed partition; a production deployment should use partitioning and delayed-delivery infrastructure appropriate to its throughput target.
- Phase 2 model promotion is intended for local governance demonstrations; production adoption still requires independent validation, approval controls and a managed artifact store.
- Authentication uses local API keys; JWT and role-based dashboard access are not included.
- Local load results are reference measurements only and are not production capacity claims.

## Contributing

Read `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md` and `ROADMAP.md`. Good first contributions include adapters, contract tests, dashboard improvements, reliability hardening and documentation.

## License

Apache License 2.0. See `LICENSE`.
