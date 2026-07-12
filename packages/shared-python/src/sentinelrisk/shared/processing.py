from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

from sqlalchemy.orm import Session

from sentinelrisk.canonical.models import CanonicalTransaction
from sentinelrisk.risk.engine import RiskEngine
from sentinelrisk.shared.database import StoredRiskDecision, persist_scored_transaction
from sentinelrisk.shared.metrics import (
    ALERTS_GENERATED,
    CURRENT_MODEL_VERSION,
    DUPLICATE_EVENTS,
    EVENTS_SCORED,
    MODEL_INFERENCE_LATENCY,
)


@dataclass(frozen=True)
class ProcessingResult:
    decision: StoredRiskDecision

    @property
    def duplicate(self) -> bool:
        return self.decision.duplicate


class TransactionProcessor:
    def __init__(self, risk_engine: RiskEngine | None = None) -> None:
        self.risk_engine = risk_engine or RiskEngine()
        CURRENT_MODEL_VERSION.labels(version=self.risk_engine.model_scorer.model_version).set(1)

    def process(
        self,
        session: Session,
        *,
        transaction: CanonicalTransaction,
        source_adapter: str,
        correlation_id: str | None,
        idempotency_key: str | None = None,
        service_name: str = "processor",
    ) -> ProcessingResult:
        start = perf_counter()
        risk_result = self.risk_engine.score(transaction)
        MODEL_INFERENCE_LATENCY.labels(service=service_name).observe(perf_counter() - start)
        decision = persist_scored_transaction(
            session,
            transaction=transaction,
            risk_result=risk_result,
            source_adapter=source_adapter,
            correlation_id=correlation_id,
            idempotency_key=idempotency_key,
        )
        if decision.duplicate:
            DUPLICATE_EVENTS.labels(service=service_name).inc()
        else:
            EVENTS_SCORED.labels(service=service_name).inc()
            if decision.risk_result.riskLevel.value in {"HIGH", "CRITICAL"}:
                ALERTS_GENERATED.labels(service=service_name).inc()
        session.commit()
        return ProcessingResult(decision=decision)
