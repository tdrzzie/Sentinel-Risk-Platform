from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import perf_counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from sentinelrisk.canonical.models import CanonicalTransaction
from sentinelrisk.risk.engine import RiskEngine
from sentinelrisk.shared.database import (
    StoredRiskDecision,
    TransactionRecord,
    persist_scored_transaction,
)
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
        enriched_transaction = enrich_with_history(session, transaction)
        risk_result = self.risk_engine.score(enriched_transaction)
        CURRENT_MODEL_VERSION.labels(version=risk_result.modelVersion).set(1)
        MODEL_INFERENCE_LATENCY.labels(service=service_name).observe(perf_counter() - start)
        decision = persist_scored_transaction(
            session,
            transaction=transaction,
            feature_transaction=enriched_transaction,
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


def enrich_with_history(
    session: Session, transaction: CanonicalTransaction
) -> CanonicalTransaction:
    history = list(
        session.scalars(
            select(TransactionRecord)
            .where(
                TransactionRecord.source_system == transaction.sourceSystem,
                TransactionRecord.account_id == transaction.accountId,
                TransactionRecord.occurred_at <= transaction.occurredAt,
            )
            .order_by(TransactionRecord.occurred_at.desc())
            .limit(500)
        )
    )
    if not history:
        return transaction

    enriched = transaction.model_copy(deep=True)
    metadata = enriched.metadata
    minute_start = transaction.occurredAt - timedelta(minutes=1)
    hour_start = transaction.occurredAt - timedelta(hours=1)
    recent_amounts = [record.amount_minor_units for record in history]
    metadata.setdefault(
        "transactionsLastMinute",
        sum(_as_utc(record.occurred_at) >= minute_start for record in history),
    )
    beneficiaries = {
        record.beneficiary_id
        for record in history
        if _as_utc(record.occurred_at) >= hour_start and record.beneficiary_id is not None
    }
    if transaction.beneficiaryId is not None:
        beneficiaries.add(transaction.beneficiaryId)
    metadata.setdefault("beneficiariesLastHour", len(beneficiaries))
    metadata.setdefault(
        "accountRecentAverageMinorUnits",
        round(sum(recent_amounts) / len(recent_amounts)),
    )
    metadata.setdefault("previousCurrency", history[0].currency)
    if transaction.device and transaction.device.deviceId:
        known_devices = {
            str(record.device_json.get("deviceId"))
            for record in history
            if record.device_json and record.device_json.get("deviceId")
        }
        metadata.setdefault("isNewDevice", transaction.device.deviceId not in known_devices)
    if transaction.location:
        known_countries = {
            str(record.location_json.get("country"))
            for record in history
            if record.location_json and record.location_json.get("country")
        }
        if known_countries:
            metadata.setdefault(
                "isUnusualLocation", transaction.location.country not in known_countries
            )
    return enriched


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
