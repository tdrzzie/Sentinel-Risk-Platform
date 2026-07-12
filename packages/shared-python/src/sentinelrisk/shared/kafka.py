from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Coroutine
from typing import Any, cast

from sentinelrisk.shared.settings import Settings


def encode_event(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, separators=(",", ":"), default=str).encode("utf-8")


def decode_event(payload: bytes) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(payload.decode("utf-8")))


async def publish_event(
    *,
    settings: Settings,
    topic: str,
    payload: dict[str, Any],
    key: str | None = None,
) -> None:
    from aiokafka import AIOKafkaProducer

    producer = AIOKafkaProducer(bootstrap_servers=settings.kafka_bootstrap_servers)
    await producer.start()
    try:
        await producer.send_and_wait(
            topic,
            encode_event(payload),
            key=key.encode("utf-8") if key else None,
        )
    finally:
        await producer.stop()


async def consume_forever(
    *,
    settings: Settings,
    topic: str,
    group_id: str,
    handler: Callable[[dict[str, Any], str | None], Awaitable[None]],
) -> None:
    from aiokafka import AIOKafkaConsumer

    consumer = AIOKafkaConsumer(
        topic,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=group_id,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
    )
    await consumer.start()
    try:
        async for message in consumer:
            key = message.key.decode("utf-8") if message.key else None
            await handler(decode_event(message.value), key)
            await consumer.commit()
    finally:
        await consumer.stop()


def run(coro: Coroutine[Any, Any, None]) -> None:
    asyncio.run(coro)
