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

Phase 1 uses a built-in baseline scorer. To train a local scikit-learn artifact:

```bash
make train-model
```

## Docker Networking

Inside Compose, services use container DNS names such as `postgres`, `redpanda` and `api`. From the host, use published ports such as `localhost:8000` and `localhost:19092`.

## Port Conflicts

Change host ports in `docker-compose.yml` if `8000`, `5173`, `5432`, `9090`, `3000` or `19092` are already in use.

## Dashboard Connectivity

The dashboard reads `VITE_SENTINELRISK_API_URL`. In local Compose it points to `http://localhost:8000` so the browser can call the API from the host.

