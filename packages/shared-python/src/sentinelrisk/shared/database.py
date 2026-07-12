from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    and_,
    create_engine,
    or_,
    select,
)
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)

from sentinelrisk.canonical.models import CanonicalTransaction
from sentinelrisk.canonical.risk import (
    AlertStatus,
    RecommendedAction,
    RiskLevel,
    RiskReason,
    RiskResult,
)
from sentinelrisk.canonical.serialization import transaction_to_event
from sentinelrisk.risk.features import build_features
from sentinelrisk.risk.rules import DEFAULT_RULE_CONFIG


def _uuid() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class TransactionRecord(Base, TimestampMixin):
    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint("event_id", name="uq_transactions_event_id"),
        UniqueConstraint("source_system", "transaction_id", name="uq_transactions_source_txn"),
        UniqueConstraint(
            "source_system", "idempotency_key", name="uq_transactions_source_idempotency"
        ),
        Index("ix_transactions_source_external", "source_system", "transaction_id"),
        Index("ix_transactions_occurred_at", "occurred_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False)
    event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    transaction_id: Mapped[str] = mapped_column(String(128), nullable=False)
    source_system: Mapped[str] = mapped_column(String(128), nullable=False)
    organization_id: Mapped[str] = mapped_column(String(128), nullable=False)
    account_id: Mapped[str] = mapped_column(String(128), nullable=False)
    customer_id: Mapped[str | None] = mapped_column(String(128))
    beneficiary_id: Mapped[str | None] = mapped_column(String(128))
    transaction_type: Mapped[str] = mapped_column(String(64), nullable=False)
    amount_minor_units: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    channel: Mapped[str] = mapped_column(String(64), nullable=False)
    country: Mapped[str] = mapped_column(String(2), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    location_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    device_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    raw_event: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(256))
    correlation_id: Mapped[str | None] = mapped_column(String(128))

    features: Mapped[TransactionFeatureRecord | None] = relationship(
        back_populates="transaction", cascade="all, delete-orphan"
    )
    prediction: Mapped[RiskPredictionRecord | None] = relationship(
        back_populates="transaction", cascade="all, delete-orphan"
    )


class TransactionFeatureRecord(Base, TimestampMixin):
    __tablename__ = "transaction_features"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    transaction_record_id: Mapped[str] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), unique=True
    )
    feature_set_version: Mapped[str] = mapped_column(
        String(32), default="features-v1", nullable=False
    )
    features_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    transaction: Mapped[TransactionRecord] = relationship(back_populates="features")


class RiskPredictionRecord(Base, TimestampMixin):
    __tablename__ = "risk_predictions"
    __table_args__ = (Index("ix_risk_predictions_level", "risk_level"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    transaction_record_id: Mapped[str] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), unique=True
    )
    transaction_id: Mapped[str] = mapped_column(String(128), nullable=False)
    risk_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)
    recommended_action: Mapped[str] = mapped_column(String(16), nullable=False)
    model_version: Mapped[str] = mapped_column(String(128), nullable=False)
    rules_triggered: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    scored_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    transaction: Mapped[TransactionRecord] = relationship(back_populates="prediction")
    reasons: Mapped[list[RiskReasonRecord]] = relationship(
        back_populates="prediction", cascade="all, delete-orphan"
    )


class RiskReasonRecord(Base, TimestampMixin):
    __tablename__ = "risk_reasons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    prediction_id: Mapped[str] = mapped_column(
        ForeignKey("risk_predictions.id", ondelete="CASCADE")
    )
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    contribution: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)

    prediction: Mapped[RiskPredictionRecord] = relationship(back_populates="reasons")


class RiskRuleRecord(Base, TimestampMixin):
    __tablename__ = "risk_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class RiskRuleVersionRecord(Base, TimestampMixin):
    __tablename__ = "risk_rule_versions"
    __table_args__ = (UniqueConstraint("rule_name", "version", name="uq_rule_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    rule_name: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class AlertRecord(Base, TimestampMixin):
    __tablename__ = "alerts"
    __table_args__ = (Index("ix_alerts_status", "status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    transaction_record_id: Mapped[str] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE")
    )
    prediction_id: Mapped[str] = mapped_column(
        ForeignKey("risk_predictions.id", ondelete="CASCADE")
    )
    status: Mapped[str] = mapped_column(String(20), default=AlertStatus.OPEN.value, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    assigned_to: Mapped[str | None] = mapped_column(String(128))


class ProcessingAttemptRecord(Base, TimestampMixin):
    __tablename__ = "processing_attempts"
    __table_args__ = (Index("ix_processing_attempts_correlation", "correlation_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    event_id: Mapped[str | None] = mapped_column(String(128))
    transaction_id: Mapped[str | None] = mapped_column(String(128))
    source_system: Mapped[str | None] = mapped_column(String(128))
    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    correlation_id: Mapped[str | None] = mapped_column(String(128))
    error_message: Mapped[str | None] = mapped_column(Text)


class DeadLetterEventRecord(Base, TimestampMixin):
    __tablename__ = "dead_letter_events"
    __table_args__ = (Index("ix_dead_letter_stage", "processing_stage"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    original_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    failure_reason: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(128), nullable=False)
    source_topic: Mapped[str | None] = mapped_column(String(256))
    processing_stage: Mapped[str] = mapped_column(String(64), nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    correlation_id: Mapped[str | None] = mapped_column(String(128))
    replayed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ModelVersionRecord(Base, TimestampMixin):
    __tablename__ = "model_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class AuditEventRecord(Base, TimestampMixin):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    actor: Mapped[str] = mapped_column(String(128), nullable=False)
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(128))
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    correlation_id: Mapped[str | None] = mapped_column(String(128))


class IntegrationSourceRecord(Base, TimestampMixin):
    __tablename__ = "integration_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    source_system: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    rate_limit_per_minute: Mapped[int] = mapped_column(Integer, default=600, nullable=False)


class ApiKeyRecord(Base, TimestampMixin):
    __tablename__ = "api_keys"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    integration_source_id: Mapped[str | None] = mapped_column(ForeignKey("integration_sources.id"))
    key_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)


@dataclass(frozen=True)
class StoredRiskDecision:
    transaction: TransactionRecord
    risk_result: RiskResult
    duplicate: bool


SessionFactory = Callable[[], Session]


def make_engine(database_url: str) -> Engine:
    connect_args: dict[str, Any] = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(database_url, future=True, pool_pre_ping=True, connect_args=connect_args)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_database(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    with make_session_factory(engine)() as session:
        seed_reference_data(session)
        session.commit()


def seed_reference_data(session: Session) -> None:
    for rule_name in DEFAULT_RULE_CONFIG.enabled_rules:
        existing = session.scalar(select(RiskRuleRecord).where(RiskRuleRecord.name == rule_name))
        if existing is None:
            session.add(
                RiskRuleRecord(
                    name=rule_name,
                    enabled=True,
                    description=f"SentinelRisk Phase 1 rule: {rule_name}",
                )
            )
    existing_version = session.scalar(
        select(RiskRuleVersionRecord).where(
            RiskRuleVersionRecord.rule_name == "DEFAULT_RULE_CONFIG",
            RiskRuleVersionRecord.version == DEFAULT_RULE_CONFIG.version,
        )
    )
    if existing_version is None:
        session.add(
            RiskRuleVersionRecord(
                rule_name="DEFAULT_RULE_CONFIG",
                version=DEFAULT_RULE_CONFIG.version,
                config_json={
                    "high_amount_minor_units": DEFAULT_RULE_CONFIG.high_amount_minor_units,
                    "high_amount_ratio": DEFAULT_RULE_CONFIG.high_amount_ratio,
                    "velocity_threshold": DEFAULT_RULE_CONFIG.velocity_threshold,
                    "beneficiary_threshold": DEFAULT_RULE_CONFIG.beneficiary_threshold,
                    "failed_attempt_threshold": DEFAULT_RULE_CONFIG.failed_attempt_threshold,
                    "enabled_rules": sorted(DEFAULT_RULE_CONFIG.enabled_rules),
                },
            )
        )
    existing_model = session.scalar(
        select(ModelVersionRecord).where(
            ModelVersionRecord.name == "baseline-risk-model",
            ModelVersionRecord.version == "1",
        )
    )
    if existing_model is None:
        metrics: dict[str, Any] = {
            "note": "Phase 1 deterministic fallback for synthetic demo data."
        }
        manifest_path = os.getenv("SENTINELRISK_MODEL_MANIFEST_PATH")
        if manifest_path:
            try:
                with open(manifest_path, encoding="utf-8") as manifest_file:
                    manifest = json.load(manifest_file)
                if isinstance(manifest, dict) and isinstance(manifest.get("metrics"), dict):
                    metrics = manifest["metrics"]
            except (OSError, ValueError):
                pass
        session.add(
            ModelVersionRecord(
                name="baseline-risk-model",
                version="1",
                status="ACTIVE",
                metrics_json=metrics,
            )
        )


def persist_dead_letter(
    session: Session,
    *,
    original_payload: dict[str, Any],
    failure_reason: str,
    source: str,
    processing_stage: str,
    attempt_count: int = 1,
    correlation_id: str | None = None,
    source_topic: str | None = None,
) -> DeadLetterEventRecord:
    record = DeadLetterEventRecord(
        original_payload=original_payload,
        failure_reason=failure_reason,
        source=source,
        source_topic=source_topic,
        processing_stage=processing_stage,
        attempt_count=attempt_count,
        correlation_id=correlation_id,
    )
    session.add(record)
    session.add(
        ProcessingAttemptRecord(
            event_id=original_payload.get("eventId"),
            transaction_id=original_payload.get("transactionId"),
            source_system=original_payload.get("sourceSystem"),
            stage=processing_stage,
            status="DEAD_LETTERED",
            attempt_count=attempt_count,
            correlation_id=correlation_id,
            error_message=failure_reason,
        )
    )
    return record


def find_existing_transaction(
    session: Session, transaction: CanonicalTransaction, idempotency_key: str | None
) -> TransactionRecord | None:
    conditions = [
        TransactionRecord.event_id == transaction.eventId,
        and_(
            TransactionRecord.source_system == transaction.sourceSystem,
            TransactionRecord.transaction_id == transaction.transactionId,
        ),
    ]
    if idempotency_key:
        conditions.append(
            and_(
                TransactionRecord.source_system == transaction.sourceSystem,
                TransactionRecord.idempotency_key == idempotency_key,
            )
        )
    return session.scalar(select(TransactionRecord).where(or_(*conditions)).limit(1))


def persist_scored_transaction(
    session: Session,
    *,
    transaction: CanonicalTransaction,
    feature_transaction: CanonicalTransaction | None = None,
    risk_result: RiskResult,
    source_adapter: str,
    correlation_id: str | None,
    idempotency_key: str | None = None,
) -> StoredRiskDecision:
    existing = find_existing_transaction(session, transaction, idempotency_key)
    if existing is not None and existing.prediction is not None:
        session.add(
            ProcessingAttemptRecord(
                event_id=transaction.eventId,
                transaction_id=transaction.transactionId,
                source_system=transaction.sourceSystem,
                stage=source_adapter,
                status="DUPLICATE",
                attempt_count=1,
                correlation_id=correlation_id,
            )
        )
        return StoredRiskDecision(
            transaction=existing,
            risk_result=risk_result_from_record(existing.prediction),
            duplicate=True,
        )

    record = existing or _transaction_record(transaction, idempotency_key, correlation_id)
    if existing is None:
        session.add(record)
        session.flush()

    features = build_features(feature_transaction or transaction)
    if record.features is None:
        session.add(
            TransactionFeatureRecord(
                transaction_record_id=record.id,
                features_json=features.__dict__,
            )
        )

    prediction = RiskPredictionRecord(
        transaction_record_id=record.id,
        transaction_id=transaction.transactionId,
        risk_score=Decimal(str(risk_result.riskScore)),
        risk_level=risk_result.riskLevel.value,
        recommended_action=risk_result.recommendedAction.value,
        model_version=risk_result.modelVersion,
        rules_triggered=risk_result.rulesTriggered,
        scored_at=risk_result.scoredAt,
    )
    session.add(prediction)
    session.flush()
    for reason in risk_result.reasons:
        session.add(
            RiskReasonRecord(
                prediction_id=prediction.id,
                code=reason.code,
                description=reason.description,
                contribution=Decimal(str(reason.contribution)),
            )
        )

    if risk_result.riskLevel in {RiskLevel.HIGH, RiskLevel.CRITICAL}:
        session.add(
            AlertRecord(
                transaction_record_id=record.id,
                prediction_id=prediction.id,
                severity=risk_result.riskLevel.value,
                title=f"{risk_result.riskLevel.value} risk transaction",
                description=f"Transaction {transaction.transactionId} requires analyst review.",
            )
        )

    session.add(
        ProcessingAttemptRecord(
            event_id=transaction.eventId,
            transaction_id=transaction.transactionId,
            source_system=transaction.sourceSystem,
            stage=source_adapter,
            status="SCORED",
            attempt_count=1,
            correlation_id=correlation_id,
        )
    )

    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        existing_after_race = find_existing_transaction(session, transaction, idempotency_key)
        if existing_after_race is None or existing_after_race.prediction is None:
            raise
        return StoredRiskDecision(
            transaction=existing_after_race,
            risk_result=risk_result_from_record(existing_after_race.prediction),
            duplicate=True,
        )

    return StoredRiskDecision(transaction=record, risk_result=risk_result, duplicate=False)


def _transaction_record(
    transaction: CanonicalTransaction, idempotency_key: str | None, correlation_id: str | None
) -> TransactionRecord:
    return TransactionRecord(
        schema_version=transaction.schemaVersion,
        event_id=transaction.eventId,
        transaction_id=transaction.transactionId,
        source_system=transaction.sourceSystem,
        organization_id=transaction.organizationId,
        account_id=transaction.accountId,
        customer_id=transaction.customerId,
        beneficiary_id=transaction.beneficiaryId,
        transaction_type=transaction.transactionType,
        amount_minor_units=transaction.amount_minor_units,
        currency=transaction.currency,
        channel=transaction.channel,
        country=transaction.country,
        occurred_at=transaction.occurredAt,
        received_at=transaction.effective_received_at,
        location_json=transaction.location.model_dump(mode="json")
        if transaction.location
        else None,
        device_json=transaction.device.model_dump(mode="json") if transaction.device else None,
        metadata_json=transaction.metadata,
        raw_event=transaction_to_event(transaction),
        idempotency_key=idempotency_key,
        correlation_id=correlation_id,
    )


def risk_result_from_record(record: RiskPredictionRecord) -> RiskResult:
    return RiskResult(
        transactionId=record.transaction_id,
        riskScore=float(record.risk_score),
        riskLevel=RiskLevel(record.risk_level),
        recommendedAction=RecommendedAction(record.recommended_action),
        modelVersion=record.model_version,
        reasons=[
            RiskReason(
                code=reason.code,
                description=reason.description,
                contribution=float(reason.contribution),
            )
            for reason in record.reasons
        ],
        rulesTriggered=list(record.rules_triggered),
        scoredAt=record.scored_at,
    )


def transaction_summary(record: TransactionRecord) -> dict[str, Any]:
    prediction = record.prediction
    return {
        "id": record.id,
        "eventId": record.event_id,
        "transactionId": record.transaction_id,
        "sourceSystem": record.source_system,
        "accountId": record.account_id,
        "amountMinorUnits": record.amount_minor_units,
        "currency": record.currency,
        "channel": record.channel,
        "country": record.country,
        "occurredAt": record.occurred_at.isoformat(),
        "riskScore": float(prediction.risk_score) if prediction else None,
        "riskLevel": prediction.risk_level if prediction else None,
        "recommendedAction": prediction.recommended_action if prediction else None,
    }


def transaction_detail(record: TransactionRecord) -> dict[str, Any]:
    prediction = record.prediction
    return {
        **transaction_summary(record),
        "organizationId": record.organization_id,
        "customerId": record.customer_id,
        "beneficiaryId": record.beneficiary_id,
        "transactionType": record.transaction_type,
        "location": record.location_json,
        "device": record.device_json,
        "metadata": record.metadata_json,
        "rawEvent": record.raw_event,
        "correlationId": record.correlation_id,
        "risk": risk_result_from_record(prediction).model_dump(mode="json") if prediction else None,
        "processingTimeline": [
            {
                "stage": "INGESTED",
                "timestamp": record.created_at.isoformat(),
                "status": "STORED",
            },
            {
                "stage": "SCORED",
                "timestamp": prediction.scored_at.isoformat() if prediction else None,
                "status": "COMPLETED" if prediction else "PENDING",
            },
        ],
    }


def list_transaction_records(session: Session, limit: int = 100) -> list[TransactionRecord]:
    return list(
        session.scalars(
            select(TransactionRecord).order_by(TransactionRecord.created_at.desc()).limit(limit)
        )
    )


def get_transaction_record(session: Session, transaction_id: str) -> TransactionRecord | None:
    return session.scalar(
        select(TransactionRecord).where(TransactionRecord.transaction_id == transaction_id).limit(1)
    )


def list_alert_records(session: Session, limit: int = 100) -> list[AlertRecord]:
    return list(
        session.scalars(select(AlertRecord).order_by(AlertRecord.created_at.desc()).limit(limit))
    )


def alert_to_dict(alert: AlertRecord) -> dict[str, Any]:
    return {
        "id": alert.id,
        "transactionRecordId": alert.transaction_record_id,
        "predictionId": alert.prediction_id,
        "status": alert.status,
        "severity": alert.severity,
        "title": alert.title,
        "description": alert.description,
        "assignedTo": alert.assigned_to,
        "createdAt": alert.created_at.isoformat(),
        "updatedAt": alert.updated_at.isoformat(),
    }
