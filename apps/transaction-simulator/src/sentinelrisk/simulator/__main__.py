from __future__ import annotations

import argparse
import asyncio
import json
import os
from typing import Literal

import httpx

from sentinelrisk.canonical.serialization import transaction_to_event
from sentinelrisk.shared.kafka import publish_event
from sentinelrisk.shared.settings import get_settings
from sentinelrisk.simulator.generator import Scenario, generate_transaction


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate synthetic SentinelRisk transactions.")
    parser.add_argument("--rate", type=int, default=1, choices=[1, 10, 100, 1000])
    parser.add_argument("--count", type=int, default=0, help="0 means run forever")
    parser.add_argument("--mode", choices=["kafka", "api", "stdout"], default="kafka")
    parser.add_argument("--scenario", choices=[scenario.value for scenario in Scenario])
    return parser.parse_args()


async def publish_api(payload: dict[str, object]) -> None:
    settings = get_settings()
    headers = {"X-Correlation-ID": str(payload.get("eventId"))}
    api_key = (
        settings.integration_api_keys[0]
        if settings.integration_api_keys
        else os.getenv("X_API_KEY")
    )
    if api_key:
        headers["X-API-Key"] = api_key
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.post(
            f"{settings.api_base_url}/api/v1/transactions",
            json=payload,
            headers=headers,
        )
        response.raise_for_status()


async def publish(mode: Literal["kafka", "api", "stdout"], payload: dict[str, object]) -> None:
    if mode == "stdout":
        print(json.dumps(payload, separators=(",", ":")))
        return
    if mode == "api":
        await publish_api(payload)
        return
    settings = get_settings()
    await publish_event(
        settings=settings,
        topic=settings.topics.raw,
        payload=payload,
        key=str(payload.get("transactionId")),
    )


async def main() -> None:
    args = parse_args()
    delay = 1 / args.rate
    produced = 0
    while args.count == 0 or produced < args.count:
        scenario = Scenario(args.scenario) if args.scenario else None
        transaction = generate_transaction(scenario)
        await publish(args.mode, transaction_to_event(transaction))
        produced += 1
        await asyncio.sleep(delay)


if __name__ == "__main__":
    asyncio.run(main())
