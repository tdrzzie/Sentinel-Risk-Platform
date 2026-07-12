from __future__ import annotations

from sqlalchemy import func, select

from sentinelrisk.shared.database import (
    RiskPredictionRecord,
    TransactionRecord,
    init_database,
    make_engine,
    make_session_factory,
)
from sentinelrisk.shared.processing import TransactionProcessor
from sentinelrisk.simulator.generator import Scenario, generate_transaction


def test_duplicate_transaction_does_not_create_duplicate_prediction() -> None:
    engine = make_engine("sqlite+pysqlite:///:memory:")
    init_database(engine)
    session_factory = make_session_factory(engine)
    processor = TransactionProcessor()
    transaction = generate_transaction(Scenario.HIGH_AMOUNT)

    with session_factory() as session:
        first = processor.process(
            session,
            transaction=transaction,
            source_adapter="unit-test",
            correlation_id="corr-1",
            idempotency_key="idem-1",
            service_name="test",
        )
        second = processor.process(
            session,
            transaction=transaction,
            source_adapter="unit-test",
            correlation_id="corr-2",
            idempotency_key="idem-1",
            service_name="test",
        )

        transaction_count = session.scalar(select(func.count()).select_from(TransactionRecord))
        prediction_count = session.scalar(select(func.count()).select_from(RiskPredictionRecord))

    assert first.duplicate is False
    assert second.duplicate is True
    assert transaction_count == 1
    assert prediction_count == 1
