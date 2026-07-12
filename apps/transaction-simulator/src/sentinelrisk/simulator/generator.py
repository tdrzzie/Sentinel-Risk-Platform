from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from uuid import uuid4

from sentinelrisk.canonical.models import CanonicalTransaction, Device, Location


class Scenario(StrEnum):
    NORMAL = "normal"
    HIGH_AMOUNT = "high_amount"
    RAPID_BURST = "rapid_burst"
    NEW_DEVICE = "new_device"
    UNUSUAL_LOCATION = "unusual_location"
    UNUSUAL_HOUR = "unusual_hour"
    MULTIPLE_BENEFICIARIES = "multiple_beneficiaries"
    FAILED_ATTEMPTS = "failed_attempts"
    CURRENCY_CHANGE = "currency_change"
    CROSS_BORDER = "cross_border"
    DUPLICATE = "duplicate"
    BALANCE_ANOMALY = "balance_anomaly"


SCENARIO_WEIGHTS = [
    (Scenario.NORMAL, 60),
    (Scenario.HIGH_AMOUNT, 8),
    (Scenario.RAPID_BURST, 5),
    (Scenario.NEW_DEVICE, 6),
    (Scenario.UNUSUAL_LOCATION, 4),
    (Scenario.UNUSUAL_HOUR, 3),
    (Scenario.MULTIPLE_BENEFICIARIES, 4),
    (Scenario.FAILED_ATTEMPTS, 3),
    (Scenario.CURRENCY_CHANGE, 2),
    (Scenario.CROSS_BORDER, 3),
    (Scenario.DUPLICATE, 1),
    (Scenario.BALANCE_ANOMALY, 1),
]


def choose_scenario() -> Scenario:
    scenarios: list[Scenario] = [scenario for scenario, _weight in SCENARIO_WEIGHTS]
    weights: list[int] = [weight for _scenario, weight in SCENARIO_WEIGHTS]
    return random.choices(scenarios, weights=weights, k=1)[0]


def generate_transaction(scenario: Scenario | None = None) -> CanonicalTransaction:
    selected = scenario or choose_scenario()
    now = datetime.now(UTC)
    amount = Decimal(str(round(random.uniform(8, 250), 2)))
    currency = "USD"
    country = "ZW"
    location_country = "ZW"
    hour_offset = 0
    metadata: dict[str, object] = {
        "reference": "synthetic-demo-payment",
        "scenario": selected.value,
        "accountRecentAverageMinorUnits": random.randint(2_000, 30_000),
    }

    if selected == Scenario.HIGH_AMOUNT:
        amount = Decimal(str(round(random.uniform(1_500, 7_500), 2)))
    elif selected == Scenario.RAPID_BURST:
        metadata["transactionsLastMinute"] = random.randint(9, 25)
    elif selected == Scenario.NEW_DEVICE:
        metadata["isNewDevice"] = True
    elif selected == Scenario.UNUSUAL_LOCATION:
        metadata["isUnusualLocation"] = True
        location_country = "ZA"
    elif selected == Scenario.UNUSUAL_HOUR:
        hour_offset = -((now.hour - random.choice([1, 2, 3])) % 24)
    elif selected == Scenario.MULTIPLE_BENEFICIARIES:
        metadata["beneficiariesLastHour"] = random.randint(4, 9)
    elif selected == Scenario.FAILED_ATTEMPTS:
        metadata["failedAttemptsLastHour"] = random.randint(3, 8)
    elif selected == Scenario.CURRENCY_CHANGE:
        currency = "EUR"
        metadata["previousCurrency"] = "USD"
    elif selected == Scenario.CROSS_BORDER:
        location_country = "ZA"
        metadata["isCrossBorder"] = True
    elif selected == Scenario.DUPLICATE:
        metadata["isDuplicateRequest"] = True
        metadata["idempotencyKey"] = f"idem_{random.randint(1, 20)}"
    elif selected == Scenario.BALANCE_ANOMALY:
        amount = Decimal("900.00")
        metadata["availableBalanceMinorUnits"] = 100_000
        metadata["expectedBalanceAfterMinorUnits"] = 50_000

    occurred_at = now + timedelta(hours=hour_offset)
    suffix = uuid4().hex[:12]
    return CanonicalTransaction(
        schemaVersion="1.0",
        eventId=f"evt_{suffix}",
        transactionId=f"txn_{suffix}",
        sourceSystem="demo-simulator",
        organizationId="demo-organisation",
        accountId=f"acc_{random.randint(1000, 9999)}",
        customerId=f"customer_{random.randint(1000, 9999)}",
        beneficiaryId=f"beneficiary_{random.randint(1000, 9999)}",
        transactionType="TRANSFER",
        amount=amount,
        currency=currency,
        channel=random.choice(["MOBILE", "WEB", "API", "POS"]),
        country=country,
        location=Location(
            city="Harare" if location_country == "ZW" else "Johannesburg",
            country=location_country,
            latitude=-17.8252 if location_country == "ZW" else -26.2041,
            longitude=31.0335 if location_country == "ZW" else 28.0473,
        ),
        device=Device(
            deviceId=f"device_{random.randint(1000, 9999)}",
            deviceType=random.choice(["ANDROID", "IOS", "WEB"]),
            ipAddress=f"192.0.2.{random.randint(1, 240)}",
        ),
        occurredAt=occurred_at,
        receivedAt=now,
        metadata=metadata,
    )
