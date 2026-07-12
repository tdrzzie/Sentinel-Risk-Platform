from __future__ import annotations

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

SUPPORTED_SCHEMA_VERSIONS = {"1.0"}
DEFAULT_MINOR_UNIT_EXPONENT = 2


class Location(BaseModel):
    model_config = ConfigDict(extra="forbid")

    city: str | None = Field(default=None, max_length=120)
    country: str = Field(min_length=2, max_length=2)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("country")
    @classmethod
    def uppercase_country(cls, value: str) -> str:
        return value.upper()


class Device(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deviceId: str | None = Field(default=None, max_length=128)
    deviceType: str | None = Field(default=None, max_length=64)
    ipAddress: str | None = Field(default=None, max_length=64)


class CanonicalTransaction(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schemaVersion: str = Field(default="1.0")
    eventId: str = Field(min_length=1, max_length=128)
    transactionId: str = Field(min_length=1, max_length=128)
    sourceSystem: str = Field(min_length=1, max_length=128)
    organizationId: str = Field(min_length=1, max_length=128)
    accountId: str = Field(min_length=1, max_length=128)
    customerId: str | None = Field(default=None, max_length=128)
    beneficiaryId: str | None = Field(default=None, max_length=128)
    transactionType: str = Field(min_length=1, max_length=64)
    amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3)
    channel: str = Field(min_length=1, max_length=64)
    country: str = Field(min_length=2, max_length=2)
    location: Location | None = None
    device: Device | None = None
    occurredAt: datetime
    receivedAt: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("schemaVersion")
    @classmethod
    def supported_schema_version(cls, value: str) -> str:
        if value not in SUPPORTED_SCHEMA_VERSIONS:
            supported = ", ".join(sorted(SUPPORTED_SCHEMA_VERSIONS))
            raise ValueError(
                f"Unsupported schemaVersion '{value}'. Supported versions: {supported}"
            )
        return value

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        normalized = value.upper()
        if not normalized.isalpha():
            raise ValueError("currency must be an ISO 4217 alphabetic code")
        return normalized

    @field_validator("country")
    @classmethod
    def normalize_country(cls, value: str) -> str:
        normalized = value.upper()
        if not normalized.isalpha():
            raise ValueError("country must be an ISO 3166-1 alpha-2 code")
        return normalized

    @field_validator("occurredAt", "receivedAt")
    @classmethod
    def require_utc_datetime(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("timestamps must include a timezone")
        return value.astimezone(UTC)

    @field_validator("metadata")
    @classmethod
    def require_object_metadata(cls, value: dict[str, Any]) -> dict[str, Any]:
        for key in value:
            if not isinstance(key, str) or len(key) > 120:
                raise ValueError("metadata keys must be strings no longer than 120 characters")
        return value

    @model_validator(mode="after")
    def validate_received_at(self) -> CanonicalTransaction:
        if self.receivedAt is not None and self.receivedAt < self.occurredAt:
            raise ValueError("receivedAt cannot be earlier than occurredAt")
        return self

    @field_serializer("amount")
    def serialize_amount(self, value: Decimal) -> str:
        return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    @field_serializer("occurredAt", "receivedAt")
    def serialize_datetime(self, value: datetime | None) -> str | None:
        if value is None:
            return None
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")

    @property
    def amount_minor_units(self) -> int:
        multiplier = Decimal(10) ** DEFAULT_MINOR_UNIT_EXPONENT
        return int((self.amount * multiplier).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    @property
    def effective_received_at(self) -> datetime:
        return self.receivedAt or datetime.now(UTC)


class CanonicalBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transactions: list[CanonicalTransaction] = Field(min_length=1, max_length=1000)


SchemaVersion = Literal["1.0"]
