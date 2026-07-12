from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sentinelrisk.canonical.models import CanonicalTransaction
from sentinelrisk.connectors.base import ConnectorError, InputAdapter


class FineractTransactionAdapter(InputAdapter):
    """Maps a documented Fineract transaction webhook envelope to the canonical schema."""

    source_system = "apache-fineract"
    supported_versions = frozenset({"1"})

    def idempotency_key(self, payload: dict[str, Any]) -> str | None:
        event_id = payload.get("event_id")
        return f"fineract:{event_id}" if event_id else None

    def to_canonical(self, payload: dict[str, Any]) -> CanonicalTransaction:
        self.validate_payload(payload)
        transaction = payload.get("transaction")
        if not isinstance(transaction, dict):
            raise ConnectorError("Fineract payload transaction must be an object")
        currency = transaction.get("currency")
        transaction_type = transaction.get("transactionType")
        if not isinstance(currency, dict) or not isinstance(transaction_type, dict):
            raise ConnectorError("Fineract currency and transactionType must be objects")
        occurred_at = _fineract_date(transaction.get("date"))
        transaction_id = str(transaction["id"])
        account_id = str(payload["account_id"])
        return CanonicalTransaction(
            schemaVersion="1.0",
            eventId=str(payload["event_id"]),
            transactionId=transaction_id,
            sourceSystem=self.source_system,
            organizationId=str(payload["tenant_id"]),
            accountId=account_id,
            customerId=str(payload["client_id"]) if payload.get("client_id") else None,
            transactionType=str(transaction_type["value"]).upper().replace(" ", "_"),
            amount=Decimal(str(transaction["amount"])),
            currency=str(currency["code"]),
            channel="FINERACT_WEBHOOK",
            country=str(payload.get("country", "ZW")),
            occurredAt=occurred_at,
            metadata={
                "sourcePayloadVersion": payload["version"],
                "fineractAccountId": account_id,
                "fineractTransactionId": transaction_id,
                "datePrecision": "DAY",
                "idempotencyKey": self.idempotency_key(payload),
            },
        )


def _fineract_date(value: Any) -> datetime:
    if (
        not isinstance(value, list)
        or len(value) != 3
        or not all(isinstance(item, int) for item in value)
    ):
        raise ConnectorError("Fineract transaction date must be [year, month, day]")
    return datetime(value[0], value[1], value[2], tzinfo=UTC)
