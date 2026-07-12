# Building Connectors

Connectors translate external payloads into `CanonicalTransaction` events. They should not call risk rules directly or depend on Kafka internals.

## Input Adapter Contract

Implement `sentinelrisk.connectors.InputAdapter`:

```python
from sentinelrisk.connectors import InputAdapter
from sentinelrisk.canonical import CanonicalTransaction

class MyAdapter(InputAdapter):
    source_system = "my-external-system"

    def to_canonical(self, payload: dict) -> CanonicalTransaction:
        ...
```

Adapters must:

- Set `sourceSystem`.
- Preserve source-specific fields in `metadata`.
- Avoid sending real personal data unless the adopting organisation has approved governance controls.
- Generate or forward an idempotency key when the source system supports one.
- Validate unsupported source payload versions before publishing events.

Future adapters such as Apache Fineract, Mojaloop, ISO 8583 gateways, ISO 20022 payment systems, RabbitMQ, AWS Kinesis, AWS SQS, Google Pub/Sub and Azure Event Hubs should target this contract.

