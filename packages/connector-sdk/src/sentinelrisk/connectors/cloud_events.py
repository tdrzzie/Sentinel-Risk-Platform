from __future__ import annotations

from decimal import Decimal
from typing import Any

from sentinelrisk.canonical.models import CanonicalTransaction
from sentinelrisk.connectors.base import ConnectorError, InputAdapter


class CloudEventsTransactionAdapter(InputAdapter):
    source_system = "cloudevents"
    supported_versions = frozenset({"1.0"})

    def validate_payload(self, payload: dict[str, Any]) -> None:
        normalized = {**payload, "version": payload.get("specversion")}
        super().validate_payload(normalized)

    def idempotency_key(self, payload: dict[str, Any]) -> str | None:
        event_id = payload.get("id")
        return f"cloudevent:{event_id}" if event_id else None

    def to_canonical(self, payload: dict[str, Any]) -> CanonicalTransaction:
        self.validate_payload(payload)
        data = payload.get("data")
        if not isinstance(data, dict):
            raise ConnectorError("CloudEvent data must be an object")
        event_id = str(payload["id"])
        return _map_cloud_transaction(
            data=data,
            event_id=event_id,
            occurred_at=payload["time"],
            source_system=self.source_system,
            metadata={
                "cloudEventSource": payload["source"],
                "cloudEventType": payload["type"],
                "cloudEventSpecVersion": payload["specversion"],
                "idempotencyKey": self.idempotency_key(payload),
            },
        )


class AwsEventBridgeTransactionAdapter(InputAdapter):
    source_system = "aws-eventbridge"
    supported_versions = frozenset({"0"})

    def idempotency_key(self, payload: dict[str, Any]) -> str | None:
        event_id = payload.get("id")
        return f"eventbridge:{event_id}" if event_id else None

    def to_canonical(self, payload: dict[str, Any]) -> CanonicalTransaction:
        self.validate_payload(payload)
        detail = payload.get("detail")
        if not isinstance(detail, dict):
            raise ConnectorError("EventBridge detail must be an object")
        return _map_cloud_transaction(
            data=detail,
            event_id=str(payload["id"]),
            occurred_at=payload["time"],
            source_system=self.source_system,
            metadata={
                "eventBridgeSource": payload["source"],
                "eventBridgeDetailType": payload["detail-type"],
                "eventBridgeRegion": payload.get("region"),
                "idempotencyKey": self.idempotency_key(payload),
            },
        )


def _map_cloud_transaction(
    *,
    data: dict[str, Any],
    event_id: str,
    occurred_at: Any,
    source_system: str,
    metadata: dict[str, Any],
) -> CanonicalTransaction:
    return CanonicalTransaction(
        schemaVersion="1.0",
        eventId=event_id,
        transactionId=str(data["transactionId"]),
        sourceSystem=source_system,
        organizationId=str(data["organizationId"]),
        accountId=str(data["accountId"]),
        customerId=str(data["customerId"]) if data.get("customerId") else None,
        beneficiaryId=str(data["beneficiaryId"]) if data.get("beneficiaryId") else None,
        transactionType=str(data.get("transactionType", "TRANSFER")),
        amount=Decimal(str(data["amount"])),
        currency=str(data["currency"]),
        channel=str(data.get("channel", "CLOUD_EVENT")),
        country=str(data["country"]),
        occurredAt=occurred_at,
        metadata=metadata,
    )
