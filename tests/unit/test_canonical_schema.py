from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from sentinelrisk.canonical.models import CanonicalTransaction


def valid_payload() -> dict[str, object]:
    return {
        "schemaVersion": "1.0",
        "eventId": "evt_test_1",
        "transactionId": "txn_test_1",
        "sourceSystem": "unit-test",
        "organizationId": "demo-org",
        "accountId": "acc_1",
        "transactionType": "TRANSFER",
        "amount": "123.45",
        "currency": "usd",
        "channel": "MOBILE",
        "country": "zw",
        "occurredAt": "2026-07-12T08:30:00Z",
        "metadata": {"reference": "unit-test"},
    }


def test_valid_transaction_normalizes_currency_country_and_amount() -> None:
    transaction = CanonicalTransaction.model_validate(valid_payload())

    assert transaction.currency == "USD"
    assert transaction.country == "ZW"
    assert transaction.amount == Decimal("123.45")
    assert transaction.amount_minor_units == 12345


def test_unsupported_schema_version_is_rejected() -> None:
    payload = valid_payload()
    payload["schemaVersion"] = "9.0"

    with pytest.raises(ValidationError, match="Unsupported schemaVersion"):
        CanonicalTransaction.model_validate(payload)


def test_naive_timestamp_is_rejected() -> None:
    payload = valid_payload()
    payload["occurredAt"] = "2026-07-12T08:30:00"

    with pytest.raises(ValidationError, match="timezone"):
        CanonicalTransaction.model_validate(payload)
