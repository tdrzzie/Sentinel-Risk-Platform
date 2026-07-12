from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select

from sentinelrisk.canonical.risk import RiskReason
from sentinelrisk.risk.engine import RiskEngine
from sentinelrisk.risk.features import RiskFeatures
from sentinelrisk.shared.database import (
    AlertRecord,
    ProcessingAttemptRecord,
    RiskPredictionRecord,
    TransactionRecord,
    init_database,
    make_engine,
    make_session_factory,
)
from sentinelrisk.shared.processing import TransactionProcessor
from sentinelrisk.simulator.generator import Scenario, generate_transaction


@dataclass
class HighRiskScorer:
    model_version: str = "test-model:1"

    def score(self, _features: RiskFeatures) -> float:
        return 100.0

    def explain(self, _features: RiskFeatures) -> list[RiskReason]:
        return []


def test_duplicate_transaction_does_not_create_duplicate_prediction() -> None:
    engine = make_engine("sqlite+pysqlite:///:memory:")
    init_database(engine)
    session_factory = make_session_factory(engine)
    processor = TransactionProcessor(RiskEngine(model_scorer=HighRiskScorer()))
    transaction = generate_transaction(Scenario.BALANCE_ANOMALY)
    transaction.metadata["isNewDevice"] = True
    transaction.metadata["transactionsLastMinute"] = 20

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
        alert_count = session.scalar(select(func.count()).select_from(AlertRecord))
        attempt_count = session.scalar(select(func.count()).select_from(ProcessingAttemptRecord))

    assert first.duplicate is False
    assert second.duplicate is True
    assert transaction_count == 1
    assert prediction_count == 1
    assert alert_count == 1
    assert attempt_count == 2
