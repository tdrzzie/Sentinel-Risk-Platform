from __future__ import annotations

from decimal import Decimal
from typing import Any

from sentinelrisk.canonical.models import CanonicalTransaction
from sentinelrisk.connectors.base import InputAdapter


class SimpleJsonAdapter(InputAdapter):
    source_system = "example-json-system"

    def to_canonical(self, payload: dict[str, Any]) -> CanonicalTransaction:
        return CanonicalTransaction(
            schemaVersion="1.0",
            eventId=str(payload["event_id"]),
            transactionId=str(payload["transaction_id"]),
            sourceSystem=self.source_system,
            organizationId=str(payload.get("organization_id", "demo-organisation")),
            accountId=str(payload["account_id"]),
            customerId=payload.get("customer_id"),
            beneficiaryId=payload.get("beneficiary_id"),
            transactionType=str(payload.get("type", "TRANSFER")),
            amount=Decimal(str(payload["amount"])),
            currency=str(payload.get("currency", "USD")),
            channel=str(payload.get("channel", "API")),
            country=str(payload.get("country", "ZW")),
            occurredAt=payload["occurred_at"],
            receivedAt=payload.get("received_at"),
            metadata={"sourcePayloadVersion": payload.get("version", "unknown")},
        )
