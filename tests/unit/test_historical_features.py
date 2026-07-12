from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from sentinelrisk.canonical.models import Device, Location
from sentinelrisk.shared.database import (
    TransactionFeatureRecord,
    TransactionRecord,
    init_database,
    make_engine,
    make_session_factory,
)
from sentinelrisk.shared.processing import TransactionProcessor
from sentinelrisk.simulator.generator import Scenario, generate_transaction


def test_processor_derives_historical_features_without_changing_raw_event() -> None:
    engine = make_engine("sqlite+pysqlite:///:memory:")
    init_database(engine)
    session_factory = make_session_factory(engine)
    processor = TransactionProcessor()
    first = generate_transaction(Scenario.NORMAL)
    first.metadata = {}
    first.device = Device(deviceId="known-device", deviceType="WEB")
    first.location = Location(country="ZW", city="Harare")
    second = first.model_copy(deep=True)
    second.eventId = f"{first.eventId}-second"
    second.transactionId = f"{first.transactionId}-second"
    second.beneficiaryId = "new-beneficiary"
    second.currency = "EUR"
    second.device = Device(deviceId="new-device", deviceType="ANDROID")
    second.location = Location(country="ZA", city="Johannesburg")
    second.occurredAt = first.occurredAt + timedelta(seconds=30)
    second.receivedAt = second.occurredAt
    second.metadata = {}

    with session_factory() as session:
        processor.process(
            session,
            transaction=first,
            source_adapter="unit-test",
            correlation_id="history-1",
        )
        processor.process(
            session,
            transaction=second,
            source_adapter="unit-test",
            correlation_id="history-2",
        )
        record = session.scalar(
            select(TransactionRecord).where(
                TransactionRecord.transaction_id == second.transactionId
            )
        )
        assert record is not None
        feature_record = session.scalar(
            select(TransactionFeatureRecord).where(
                TransactionFeatureRecord.transaction_record_id == record.id
            )
        )
        assert feature_record is not None
        features = feature_record.features_json
        assert features["transactions_last_minute"] == 1
        assert features["beneficiaries_last_hour"] == 2
        assert features["previous_currency"] == "USD"
        assert features["is_new_device"] is True
        assert features["unusual_location"] is True
        assert "transactionsLastMinute" not in record.raw_event["metadata"]
