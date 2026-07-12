from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from sentinelrisk.shared.kafka import EventPublisher, consume_forever, run
from sentinelrisk.shared.logging import configure_logging, logger_for
from sentinelrisk.shared.metrics import RETRY_ATTEMPTS, start_metrics_server
from sentinelrisk.shared.retry import restore_retry_payload, retry_due_at
from sentinelrisk.shared.settings import get_settings

SERVICE_NAME = "retry-service"
settings = get_settings()
configure_logging(SERVICE_NAME, settings.log_level)
logger = logger_for(SERVICE_NAME)
publisher = EventPublisher(settings)


async def handle_retry_event(envelope: dict[str, Any], key: str | None) -> None:
    payload, target_topic, attempt = restore_retry_payload(envelope)
    delay = max(0.0, (retry_due_at(envelope) - datetime.now(UTC)).total_seconds())
    if delay:
        await asyncio.sleep(delay)
    await publisher.publish(topic=target_topic, payload=payload, key=key)
    RETRY_ATTEMPTS.labels(service=SERVICE_NAME).inc()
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
