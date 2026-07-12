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
from sentinelrisk.shared.kafka import consume_forever, publish_event, run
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


async def handle_raw_event(payload: dict[str, Any], key: str | None) -> None:
    correlation_id = str(payload.get("correlationId") or uuid4())
    EVENTS_RECEIVED.labels(service=SERVICE_NAME).inc()
    try:
        transaction = parse_transaction(payload)
        event = transaction_to_event(transaction)
        event.setdefault("metadata", {})["correlationId"] = correlation_id
        await publish_event(
            settings=settings,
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
        await publish_event(
            settings=settings,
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
    await consume_forever(
        settings=settings,
        topic=settings.topics.raw,
        group_id="sentinelrisk-validation-service",
        handler=handle_raw_event,
    )


if __name__ == "__main__":
    run(main())
