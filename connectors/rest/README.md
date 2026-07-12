# REST Connector

The Phase 1 REST adapter is implemented by the API service:

```text
POST /api/v1/transactions
POST /api/v1/transactions/batch
```

Use `X-API-Key` when `SENTINELRISK_INTEGRATION_API_KEYS` is configured. Use `Idempotency-Key` for source systems that can provide a stable request key.

