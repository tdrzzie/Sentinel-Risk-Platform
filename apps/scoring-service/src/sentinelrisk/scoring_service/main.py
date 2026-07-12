from __future__ import annotations

from typing import Any
from uuid import uuid4

from sentinelrisk.canonical.serialization import parse_transaction
from sentinelrisk.risk.engine import RiskEngine
from sentinelrisk.risk.ml_model import load_model_scorer
from sentinelrisk.shared.database import (
    make_engine,
    make_session_factory,
    persist_dead_letter,
)
from sentinelrisk.shared.kafka import EventPublisher, consume_forever, run
from sentinelrisk.shared.logging import configure_logging, logger_for
from sentinelrisk.shared.metrics import (
    DEAD_LETTER_EVENTS,
    RETRY_ATTEMPTS,
    RETRY_EVENTS,
    SCORING_FAILURES,
    start_metrics_server,
)
from sentinelrisk.shared.processing import TransactionProcessor
from sentinelrisk.shared.retry import (
    RetryPolicy,
    build_retry_envelope,
    is_transient_failure,
    retry_attempt,
)
from sentinelrisk.shared.settings import get_settings

SERVICE_NAME = "scoring-service"
settings = get_settings()
configure_logging(SERVICE_NAME, settings.log_level)
logger = logger_for(SERVICE_NAME)
engine = make_engine(settings.database_url)
SessionLocal = make_session_factory(engine)
processor = TransactionProcessor(
    RiskEngine(
        model_scorer=load_model_scorer(
            settings.model_artifact_path, settings.active_model_manifest_path
        )
    )
)
publisher = EventPublisher(settings)
retry_policy = RetryPolicy(
    max_attempts=settings.retry_max_attempts,
    base_delay_seconds=settings.retry_base_delay_seconds,
    max_delay_seconds=settings.retry_max_delay_seconds,
)


async def handle_validated_event(payload: dict[str, Any], key: str | None) -> None:
    raw_metadata = payload.get("metadata")
    metadata: dict[str, Any] = raw_metadata if isinstance(raw_metadata, dict) else {}
    correlation_id = str(metadata.get("correlationId") or uuid4())
    try:
        transaction = parse_transaction(payload)
        idempotency_key = None
        raw_key = transaction.metadata.get("idempotencyKey")
        idempotency_key = str(raw_key) if raw_key else None
        with SessionLocal() as session:
            result = processor.process(
                session,
                transaction=transaction,
                source_adapter="kafka-scoring-service",
                correlation_id=correlation_id,
                idempotency_key=idempotency_key,
                service_name=SERVICE_NAME,
            )
        scored_payload = {
            "transaction": transaction.model_dump(mode="json"),
            "risk": result.decision.risk_result.model_dump(mode="json"),
            "duplicate": result.duplicate,
            "correlationId": correlation_id,
        }
        await publisher.publish(
            topic=settings.topics.scored,
            payload=scored_payload,
            key=transaction.transactionId,
        )
        if not result.duplicate and result.decision.risk_result.riskLevel.value in {
            "HIGH",
            "CRITICAL",
        }:
            await publisher.publish(
                topic=settings.topics.alerts,
                payload={
                    "transactionId": transaction.transactionId,
                    "riskLevel": result.decision.risk_result.riskLevel.value,
                    "riskScore": result.decision.risk_result.riskScore,
                    "correlationId": correlation_id,
                },
                key=transaction.transactionId,
            )
        logger.info(
            "scored transaction",
            extra={
                "correlation_id": correlation_id,
                "transaction_id": transaction.transactionId,
                "duplicate": result.duplicate,
            },
        )
    except Exception as exc:
        SCORING_FAILURES.labels(service=SERVICE_NAME).inc()
        current_attempt = retry_attempt(payload)
        next_attempt = current_attempt + 1
        if is_transient_failure(exc) and next_attempt <= retry_policy.max_attempts:
            envelope = build_retry_envelope(
                payload=payload,
                target_topic=settings.topics.validated,
                processing_stage="SCORING",
                correlation_id=correlation_id,
                failure_reason=str(exc),
                attempt=next_attempt,
                policy=retry_policy,
            )
            await publisher.publish(topic=settings.topics.retry, payload=envelope, key=key)
            RETRY_ATTEMPTS.labels(service=SERVICE_NAME).inc()
            RETRY_EVENTS.labels(service=SERVICE_NAME, outcome="scheduled").inc()
            logger.warning(
                "scheduled transient failure for retry",
                extra={
                    "correlation_id": correlation_id,
                    "attempt": next_attempt,
                    "max_attempts": retry_policy.max_attempts,
                    "failure_type": type(exc).__name__,
                },
            )
            return

        DEAD_LETTER_EVENTS.labels(service=SERVICE_NAME).inc()
        if current_attempt:
            RETRY_EVENTS.labels(service=SERVICE_NAME, outcome="exhausted").inc()
        with SessionLocal() as session:
            persist_dead_letter(
                session,
                original_payload=payload,
                failure_reason=str(exc),
                source="kafka",
                source_topic=settings.topics.validated,
                processing_stage="SCORING",
                attempt_count=max(1, current_attempt),
                correlation_id=correlation_id,
            )
            session.commit()
        await publisher.publish(
            topic=settings.topics.dlq,
            payload={
                "originalPayload": payload,
                "failureReason": str(exc),
                "processingStage": "SCORING",
                "attemptCount": max(1, current_attempt),
                "correlationId": correlation_id,
            },
            key=key,
        )
        logger.exception("dead-lettered scoring event", extra={"correlation_id": correlation_id})


async def main() -> None:
    start_metrics_server(9102)
    logger.info("starting scoring service", extra={"correlation_id": "-"})
    await publisher.start()
    try:
        await consume_forever(
            settings=settings,
            topic=settings.topics.validated,
            group_id="sentinelrisk-scoring-service",
            handler=handle_validated_event,
        )
    finally:
        await publisher.stop()


if __name__ == "__main__":
    run(main())
