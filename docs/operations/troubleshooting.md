# Troubleshooting

## Kafka Startup

Check Redpanda:

```bash
docker compose logs redpanda
docker compose logs kafka-topics
```

The local bootstrap address is `localhost:19092` from the host and `redpanda:9092` inside Compose.

## Topic Creation

Topics are created by the `kafka-topics` service. Topic names come from environment variables and default to `sentinelrisk.*`.

## Database Migrations

The API container runs:

```bash
alembic upgrade head
```

If migration state is inconsistent in a local demo, reset volumes:

```bash
docker compose down -v
docker compose up --build
```

## Model Loading

Docker images train and load the seeded Phase 1 Scikit-learn artifact by default. To generate the same artifact locally:

```bash
make train-model
```

The artifact and metrics manifest are written under `ml/models/` and are intentionally ignored by Git. Set `SENTINELRISK_MODEL_ARTIFACT_PATH` and `SENTINELRISK_MODEL_MANIFEST_PATH` when using another location. A missing artifact produces an explicit warning and activates the deterministic fallback.

## End-to-End Acceptance

With the stack running, execute:

```bash
make test-docker
```

The test uses unique event IDs and does not delete local volumes. CI runs the same test against an isolated stack and removes its volumes afterward.

## Docker Networking

Inside Compose, services use container DNS names such as `postgres`, `redpanda` and `api`. From the host, use published ports such as `localhost:8000` and `localhost:19092`.

## Port Conflicts

Change host ports in `docker-compose.yml` if `8000`, `5173`, `5432`, `9090`, `3000` or `19092` are already in use.

## Dashboard Connectivity

The dashboard reads `VITE_SENTINELRISK_API_URL`. In local Compose it points to `http://localhost:8000` so the browser can call the API from the host.
