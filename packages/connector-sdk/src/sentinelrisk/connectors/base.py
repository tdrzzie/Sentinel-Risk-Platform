from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from sentinelrisk.canonical.models import CanonicalTransaction
from sentinelrisk.canonical.risk import RiskResult


class ConnectorError(ValueError):
    """Base error for payloads rejected at the connector boundary."""


class UnsupportedPayloadVersionError(ConnectorError):
    """Raised when a source payload version is not supported by an adapter."""


class InputAdapter(ABC):
    """Maps source-system payloads into the SentinelRisk canonical transaction model."""

    source_system: str
    supported_versions: frozenset[str] = frozenset()

    def validate_payload(self, payload: dict[str, Any]) -> None:
        if not self.supported_versions:
            return
        version = str(payload.get("version", ""))
        if version not in self.supported_versions:
            supported = ", ".join(sorted(self.supported_versions))
            raise UnsupportedPayloadVersionError(
                f"Unsupported {self.source_system} payload version '{version}'; "
                f"expected {supported}"
            )

    def idempotency_key(self, payload: dict[str, Any]) -> str | None:
        value = payload.get("idempotency_key") or payload.get("event_id")
        return str(value) if value else None

    @abstractmethod
    def to_canonical(self, payload: dict[str, Any]) -> CanonicalTransaction:
        raise NotImplementedError


class OutputAdapter(ABC):
    """Delivers risk decisions or alerts to an external system."""

    destination: str

    @abstractmethod
    async def deliver_risk_result(self, result: RiskResult) -> None:
        raise NotImplementedError
