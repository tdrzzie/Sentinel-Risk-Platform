from __future__ import annotations

from typing import Any
from uuid import uuid4

from pydantic import ValidationError

from sentinelrisk.canonical.serialization import parse_transaction, transaction_to_event
from sentinelrisk.shared.database import (
    make_engine,
    make_session_factory,
    persist_dead_letter,
)
from sentinelrisk.shared.kafka import EventPublisher, consume_forever, run
from sentinelrisk.shared.logging import configure_logging, logger_for
from sentinelrisk.shared.metrics import (
    DEAD_LETTER_EVENTS,
    EVENTS_RECEIVED,
    EVENTS_VALIDATED,
    VALIDATION_FAILURES,
    start_metrics_server,
)
from sentinelrisk.shared.settings import get_settings

SERVICE_NAME = "validation-service"
settings = get_settings()
configure_logging(SERVICE_NAME, settings.log_level)
logger = logger_for(SERVICE_NAME)
engine = make_engine(settings.database_url)
SessionLocal = make_session_factory(engine)
publisher = EventPublisher(settings)


def _correlation_id(payload: dict[str, Any]) -> str:
    metadata = payload.get("metadata")
    metadata_id = metadata.get("correlationId") if isinstance(metadata, dict) else None
    return str(metadata_id or payload.get("correlationId") or uuid4())


async def handle_raw_event(payload: dict[str, Any], key: str | None) -> None:
    correlation_id = _correlation_id(payload)
    EVENTS_RECEIVED.labels(service=SERVICE_NAME).inc()
    try:
        transaction = parse_transaction(payload)
        event = transaction_to_event(transaction)
        event.setdefault("metadata", {})["correlationId"] = correlation_id
        await publisher.publish(
            topic=settings.topics.validated,
            payload=event,
            key=transaction.transactionId,
        )
        EVENTS_VALIDATED.labels(service=SERVICE_NAME).inc()
        logger.info(
            "validated transaction",
            extra={"correlation_id": correlation_id, "transaction_id": transaction.transactionId},
        )
    except (ValidationError, ValueError, TypeError) as exc:
        VALIDATION_FAILURES.labels(service=SERVICE_NAME).inc()
        DEAD_LETTER_EVENTS.labels(service=SERVICE_NAME).inc()
        with SessionLocal() as session:
            persist_dead_letter(
                session,
                original_payload=payload,
                failure_reason=str(exc),
                source="kafka",
                source_topic=settings.topics.raw,
                processing_stage="VALIDATION",
                correlation_id=correlation_id,
            )
            session.commit()
        await publisher.publish(
            topic=settings.topics.dlq,
            payload={
                "originalPayload": payload,
                "failureReason": str(exc),
                "processingStage": "VALIDATION",
                "correlationId": correlation_id,
            },
            key=key,
        )
        logger.warning("dead-lettered invalid event", extra={"correlation_id": correlation_id})


async def main() -> None:
    start_metrics_server(9101)
    logger.info("starting validation service", extra={"correlation_id": "-"})
    await publisher.start()
    try:
        await consume_forever(
            settings=settings,
            topic=settings.topics.raw,
            group_id="sentinelrisk-validation-service",
            handler=handle_raw_event,
        )
    finally:
        await publisher.stop()


if __name__ == "__main__":
    run(main())
