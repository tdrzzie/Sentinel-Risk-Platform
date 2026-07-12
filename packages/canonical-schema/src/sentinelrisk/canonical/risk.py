from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_serializer


class RiskLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class RecommendedAction(StrEnum):
    ALLOW = "ALLOW"
    REVIEW = "REVIEW"
    ESCALATE = "ESCALATE"


class AlertStatus(StrEnum):
    OPEN = "OPEN"
    IN_REVIEW = "IN_REVIEW"
    CONFIRMED = "CONFIRMED"
    DISMISSED = "DISMISSED"
    CLOSED = "CLOSED"


class RiskReason(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=500)
    contribution: float = Field(ge=0, le=1)


class RiskResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transactionId: str
    riskScore: float = Field(ge=0, le=100)
    riskLevel: RiskLevel
    recommendedAction: RecommendedAction
    modelVersion: str
    reasons: list[RiskReason]
    rulesTriggered: list[str]
    scoredAt: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_serializer("scoredAt")
    def serialize_datetime(self, value: datetime) -> str:
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
