from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from sentinelrisk.shared.kafka import EventPublisher, consume_forever, run
from sentinelrisk.shared.logging import configure_logging, logger_for
from sentinelrisk.shared.metrics import (
    DEAD_LETTER_EVENTS,
    RETRY_ATTEMPTS,
    RETRY_EVENTS,
    start_metrics_server,
)
from sentinelrisk.shared.retry import restore_retry_payload, retry_due_at
from sentinelrisk.shared.settings import get_settings

SERVICE_NAME = "retry-service"
settings = get_settings()
configure_logging(SERVICE_NAME, settings.log_level)
logger = logger_for(SERVICE_NAME)
publisher = EventPublisher(settings)


async def handle_retry_event(envelope: dict[str, Any], key: str | None) -> None:
    try:
        payload, target_topic, attempt = restore_retry_payload(envelope)
        due_at = retry_due_at(envelope)
    except ValueError as exc:
        correlation_id = str(envelope.get("correlationId") or "-")
        await publisher.publish(
            topic=settings.topics.dlq,
            payload={
                "originalPayload": envelope,
                "failureReason": str(exc),
                "processingStage": "RETRY",
                "correlationId": correlation_id,
            },
            key=key,
        )
        DEAD_LETTER_EVENTS.labels(service=SERVICE_NAME).inc()
        RETRY_EVENTS.labels(service=SERVICE_NAME, outcome="invalid").inc()
        logger.warning(
            "dead-lettered invalid retry envelope",
            extra={"correlation_id": correlation_id, "failure_type": type(exc).__name__},
        )
        return

    delay = max(0.0, (due_at - datetime.now(UTC)).total_seconds())
    if delay:
        await asyncio.sleep(delay)
    await publisher.publish(topic=target_topic, payload=payload, key=key)
    RETRY_ATTEMPTS.labels(service=SERVICE_NAME).inc()
    RETRY_EVENTS.labels(service=SERVICE_NAME, outcome="republished").inc()
    logger.info(
        "republished retry event",
        extra={
            "correlation_id": envelope.get("correlationId", "-"),
            "attempt": attempt,
            "target_topic": target_topic,
        },
    )


async def main() -> None:
    start_metrics_server(9103)
    logger.info("starting retry service", extra={"correlation_id": "-"})
    await publisher.start()
    try:
        await consume_forever(
            settings=settings,
            topic=settings.topics.retry,
            group_id="sentinelrisk-retry-service",
            handler=handle_retry_event,
        )
    finally:
        await publisher.stop()


if __name__ == "__main__":
    run(main())
