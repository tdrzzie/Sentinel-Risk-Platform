from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from sentinelrisk.canonical.models import CanonicalTransaction
from sentinelrisk.canonical.risk import RiskResult


class InputAdapter(ABC):
    """Maps source-system payloads into the SentinelRisk canonical transaction model."""

    source_system: str

    @abstractmethod
    def to_canonical(self, payload: dict[str, Any]) -> CanonicalTransaction:
        raise NotImplementedError


class OutputAdapter(ABC):
    """Delivers risk decisions or alerts to an external system."""

    destination: str

    @abstractmethod
    async def deliver_risk_result(self, result: RiskResult) -> None:
        raise NotImplementedError
