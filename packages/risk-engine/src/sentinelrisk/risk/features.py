from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sentinelrisk.canonical.models import CanonicalTransaction


def _metadata_bool(metadata: dict[str, Any], key: str) -> bool:
    value = metadata.get(key)
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in {"1", "true", "yes", "y"}
    return bool(value)


def _metadata_int(metadata: dict[str, Any], key: str, default: int = 0) -> int:
    value = metadata.get(key, default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class RiskFeatures:
    transaction_id: str
    amount_minor_units: int
    currency: str
    country: str
    location_country: str | None
    channel: str
    hour_utc: int
    device_id: str | None
    is_cross_border: bool
    is_new_device: bool
    unusual_location: bool
    duplicate_indicator: bool
    transactions_last_minute: int
    beneficiaries_last_hour: int
    failed_attempts_last_hour: int
    account_recent_average_minor_units: int | None
    previous_currency: str | None
    available_balance_minor_units: int | None
    expected_balance_after_minor_units: int | None

    @property
    def amount_to_average_ratio(self) -> float:
        if not self.account_recent_average_minor_units:
            return 1.0
        return self.amount_minor_units / max(self.account_recent_average_minor_units, 1)


def build_features(transaction: CanonicalTransaction) -> RiskFeatures:
    metadata = transaction.metadata
    location_country = transaction.location.country if transaction.location else None
    is_cross_border = _metadata_bool(metadata, "isCrossBorder") or (
        location_country is not None and location_country != transaction.country
    )

    return RiskFeatures(
        transaction_id=transaction.transactionId,
        amount_minor_units=transaction.amount_minor_units,
        currency=transaction.currency,
        country=transaction.country,
        location_country=location_country,
        channel=transaction.channel,
        hour_utc=transaction.occurredAt.hour,
        device_id=transaction.device.deviceId if transaction.device else None,
        is_cross_border=is_cross_border,
        is_new_device=_metadata_bool(metadata, "isNewDevice"),
        unusual_location=_metadata_bool(metadata, "isUnusualLocation"),
        duplicate_indicator=_metadata_bool(metadata, "isDuplicateRequest"),
        transactions_last_minute=_metadata_int(metadata, "transactionsLastMinute"),
        beneficiaries_last_hour=_metadata_int(metadata, "beneficiariesLastHour"),
        failed_attempts_last_hour=_metadata_int(metadata, "failedAttemptsLastHour"),
        account_recent_average_minor_units=metadata.get("accountRecentAverageMinorUnits"),
        previous_currency=metadata.get("previousCurrency"),
        available_balance_minor_units=metadata.get("availableBalanceMinorUnits"),
        expected_balance_after_minor_units=metadata.get("expectedBalanceAfterMinorUnits"),
    )
