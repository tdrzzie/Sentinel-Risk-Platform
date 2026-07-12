# Building Connectors

Connectors translate external payloads into `CanonicalTransaction` events. They must remain outside
the risk engine and must not expose provider-specific fields as core risk-engine dependencies.

## Input Adapter Contract

Implement `sentinelrisk.connectors.InputAdapter` and declare the source payload versions accepted by
the adapter:

```python
from sentinelrisk.connectors import InputAdapter
from sentinelrisk.canonical import CanonicalTransaction


class MyAdapter(InputAdapter):
    source_system = "my-external-system"
    supported_versions = frozenset({"1"})

    def to_canonical(self, payload: dict) -> CanonicalTransaction:
        self.validate_payload(payload)
        return CanonicalTransaction(...)
```

Register adapters under a stable lowercase name with `AdapterRegistry`. Registration rejects
duplicates so startup cannot silently replace one connector implementation with another.

Adapters must:

- Set `sourceSystem` to a stable provider identifier.
- Reject unsupported payload versions before mapping.
- Preserve only useful, non-sensitive source fields in `metadata`.
- Forward a stable idempotency key when the source supports one.
- Normalize timestamps to timezone-aware values and currencies/countries to canonical codes.
- Avoid real personal data unless the adopting organization has approved governance controls.
- Raise connector or validation errors for incomplete payloads instead of guessing required fields.

## Signed Webhooks

The example route is `POST /api/v1/webhooks/example-payments`. Configure secrets as a JSON mapping:

```text
SENTINELRISK_WEBHOOK_SECRETS_JSON={"example-payments":"replace-with-a-random-secret"}
SENTINELRISK_WEBHOOK_TOLERANCE_SECONDS=300
```

Send these headers:

- `X-SentinelRisk-Timestamp`: current Unix timestamp in seconds.
- `X-SentinelRisk-Signature`: `sha256=<hex digest>`.

The signed message is the ASCII timestamp, a period, and the exact raw HTTP body:

```python
from sentinelrisk.connectors import sign_webhook

signature = sign_webhook(secret, timestamp, raw_body)
```

The API verifies freshness and uses constant-time signature comparison before parsing JSON. Any
whitespace or byte change after signing invalidates the request. Use a secrets manager in deployed
environments, rotate secrets through a controlled configuration rollout, require TLS, and never log
the secret or signature.

## Contract Tests

Every connector should test:

- Supported and unsupported source versions.
- Required-field failures and numeric/date normalization.
- Stable event, transaction and idempotency identifiers.
- Exact canonical output for representative fixtures.
- Duplicate delivery behavior.
- Signature tampering and stale timestamp rejection for webhook adapters.

The bundled `ExamplePaymentAdapter` is intentionally synthetic. Reference adapters are also
included for a documented Apache Fineract transaction envelope, CloudEvents 1.0 structured events,
and AWS EventBridge envelopes. They are dependency-free payload mappings, not network clients:
deployments must configure provider authentication, event subscriptions, tenant rules, country
defaults, secret storage, and source-specific acceptance fixtures before enabling them.

Enable any registered webhook adapter by adding its route name and secret to
`SENTINELRISK_WEBHOOK_SECRETS_JSON`. Registered names are `example-payments`, `fineract`,
`cloudevents`, and `aws-eventbridge`.
