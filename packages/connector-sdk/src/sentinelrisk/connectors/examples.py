from __future__ import annotations

from decimal import Decimal
from typing import Any

from sentinelrisk.canonical.models import CanonicalTransaction
from sentinelrisk.connectors.base import InputAdapter


class ExamplePaymentAdapter(InputAdapter):
    source_system = "example-payment-system"
    supported_versions = frozenset({"1"})

    def to_canonical(self, payload: dict[str, Any]) -> CanonicalTransaction:
        self.validate_payload(payload)
        return CanonicalTransaction(
            schemaVersion="1.0",
            eventId=str(payload["event_id"]),
            transactionId=str(payload["payment_id"]),
            sourceSystem=self.source_system,
            organizationId=str(payload["merchant_id"]),
            accountId=str(payload["account_id"]),
            beneficiaryId=str(payload["beneficiary_id"]) if payload.get("beneficiary_id") else None,
            transactionType=str(payload.get("type", "PAYMENT")),
            amount=Decimal(str(payload["amount"])),
            currency=str(payload["currency"]),
            channel=str(payload.get("channel", "WEBHOOK")),
            country=str(payload["country"]),
            occurredAt=payload["occurred_at"],
            receivedAt=payload.get("received_at"),
            metadata={
                "sourcePayloadVersion": payload["version"],
                "idempotencyKey": self.idempotency_key(payload),
            },
        )
