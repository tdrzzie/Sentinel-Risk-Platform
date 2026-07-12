# Phase 3 Reliability

Phase 3 completes the local production-style reliability baseline. It does not claim cloud
resilience, multi-region operation, or suitability for real financial decisions.

## Retry And Dead Letters

Scoring failures classified as transient are sent to `sentinelrisk.transactions.retry` with the
original payload, correlation ID, processing stage, attempt number, target topic, failure reason,
and UTC due time. Delays use bounded exponential backoff. The defaults are three attempts, a
one-second base delay, and a 30-second maximum delay.

The retry worker republishes due events and commits the retry-topic offset only after publishing
succeeds. Malformed retry envelopes are routed to the DLQ instead of poison-looping. Permanent
scoring failures and exhausted retries are persisted and published to the DLQ.

Administrative dead-letter replay publishes to the recorded source topic before setting
`replayedAt`. A successful replay also creates an audit event. Failed publishing leaves the record
unmodified and increments the failed-replay metric.

## Observability

Service logs are JSON where `python-json-logger` is available and include a UTC timestamp, service
name, correlation ID, severity, logger, and message. The reliability dashboard includes pipeline
throughput, retry outcomes, dead letters, replay outcomes, p95 latency, failures, database errors,
and duplicates.

Prometheus scrapes the API, validation, scoring, and retry services. Useful metrics include:

- `sentinelrisk_retry_events_total{outcome=...}`
- `sentinelrisk_dead_letter_events_total`
- `sentinelrisk_dead_letter_replays_total{outcome=...}`
- `sentinelrisk_api_latency_seconds`
- `sentinelrisk_model_inference_latency_seconds`
- `sentinelrisk_end_to_end_latency_seconds`

## Measured Local Baseline

Measured on 2026-07-12 against the local Docker Compose REST scoring path using synthetic
transactions. The bounded run used 100 requests and concurrency 10.

| Result | Value |
| --- | ---: |
| Successful requests | 100 |
| Failed requests | 0 |
| Elapsed time | 49.342 s |
| Throughput | 2.03 requests/s |
| p50 latency | 495.56 ms |
| p95 latency | 698.61 ms |
| p99 latency | 795.96 ms |

The result includes synchronous feature calculation, model scoring, explanation generation, and
database persistence on one developer machine. It is a reproducible regression baseline, not a
capacity target or service-level objective. Reports are written to the ignored
`artifacts/load-test-report.json` path by default.

## Verification

```bash
make verify
docker compose up -d --build
make test-docker
make load-test REQUESTS=100 CONCURRENCY=10
```

GitHub Actions runs linting, formatting, strict typing, tests, frontend builds, ML workflow tests,
Docker acceptance tests, dependency auditing, secret scanning, SBOM generation, and container
vulnerability scanning.
