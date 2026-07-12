from __future__ import annotations

import asyncio
import os
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from typing import Any, cast
from uuid import uuid4

import httpx
import pytest
from aiokafka import AIOKafkaConsumer

from sentinelrisk.canonical.serialization import transaction_to_event
from sentinelrisk.shared.kafka import EventPublisher, decode_event
from sentinelrisk.shared.retry import RetryPolicy, build_retry_envelope
from sentinelrisk.shared.settings import Settings
from sentinelrisk.simulator.generator import Scenario, generate_transaction

pytestmark = pytest.mark.docker


def _local_env() -> dict[str, str]:
    values: dict[str, str] = {}
    env_file = Path(".env")
    if not env_file.exists():
        return values
    for line in env_file.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip()
    return values


async def _matching_message(
    consumer: AIOKafkaConsumer,
    predicate: Callable[[dict[str, Any]], bool],
    *,
    timeout_seconds: float = 30,
) -> dict[str, Any]:
    deadline = monotonic() + timeout_seconds
    while monotonic() < deadline:
        batches = await consumer.getmany(timeout_ms=1000, max_records=100)
        for messages in batches.values():
            for message in messages:
                payload = decode_event(message.value)
                if predicate(payload):
                    return payload
    raise AssertionError("Matching Kafka event was not observed before timeout")


async def _wait_for_risk(
    client: httpx.AsyncClient, transaction_id: str, headers: dict[str, str]
) -> dict[str, Any]:
    deadline = monotonic() + 30
    while monotonic() < deadline:
        response = await client.get(f"/api/v1/transactions/{transaction_id}/risk", headers=headers)
        if response.status_code == 200:
            return cast(dict[str, Any], response.json())
        await asyncio.sleep(0.5)
    raise AssertionError(f"Risk result for {transaction_id} was not persisted")


@pytest.mark.asyncio
async def test_complete_kafka_pipeline() -> None:
    if os.getenv("SENTINELRISK_RUN_DOCKER_TESTS") != "1":
        pytest.skip("set SENTINELRISK_RUN_DOCKER_TESTS=1 to run Docker acceptance tests")

    env = _local_env()
    settings = Settings.from_env()
    api_base_url = os.getenv("SENTINELRISK_E2E_API_URL", "http://localhost:8000")
    api_key = env.get("SENTINELRISK_INTEGRATION_API_KEYS", "demo-integration-key").split(",")[0]
    admin_key = env.get("SENTINELRISK_ADMIN_API_KEYS", "demo-admin-key").split(",")[0]
    headers = {"X-API-Key": api_key}
    group_suffix = uuid4().hex

    scored_consumer = AIOKafkaConsumer(
        settings.topics.scored,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=f"sentinelrisk-e2e-scored-{group_suffix}",
        auto_offset_reset="latest",
    )
    alert_consumer = AIOKafkaConsumer(
        settings.topics.alerts,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=f"sentinelrisk-e2e-alert-{group_suffix}",
        auto_offset_reset="latest",
    )
    dlq_consumer = AIOKafkaConsumer(
        settings.topics.dlq,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=f"sentinelrisk-e2e-dlq-{group_suffix}",
        auto_offset_reset="latest",
    )
    publisher = EventPublisher(settings)
    await asyncio.gather(
        scored_consumer.start(), alert_consumer.start(), dlq_consumer.start(), publisher.start()
    )
    try:
        topics = await scored_consumer.topics()
        expected_topics = set(settings.topics.__dict__.values())
        assert expected_topics <= topics

        transaction = generate_transaction(Scenario.BALANCE_ANOMALY)
        transaction.metadata.update(
            {
                "correlationId": f"corr-{group_suffix}",
                "isNewDevice": True,
                "transactionsLastMinute": 15,
                "beneficiariesLastHour": 6,
                "failedAttemptsLastHour": 5,
                "previousCurrency": "EUR",
                "isCrossBorder": True,
                "isUnusualLocation": True,
                "isDuplicateRequest": True,
            }
        )
        event = transaction_to_event(transaction)
        await publisher.publish(
            topic=settings.topics.raw, payload=event, key=transaction.transactionId
        )

        async with httpx.AsyncClient(base_url=api_base_url, timeout=10) as client:
            health = await client.get("/health")
            ready = await client.get("/ready")
            metrics = await client.get("/metrics")
            assert health.status_code == ready.status_code == metrics.status_code == 200
            assert "sentinelrisk_events_received_total" in metrics.text

            risk = await _wait_for_risk(client, transaction.transactionId, headers)
            assert risk["transactionId"] == transaction.transactionId
            assert risk["modelVersion"]
            assert risk["reasons"]
            assert risk["riskLevel"] in {"HIGH", "CRITICAL"}

            scored = await _matching_message(
                scored_consumer,
                lambda item: (
                    item.get("transaction", {}).get("transactionId") == transaction.transactionId
                ),
            )
            alert = await _matching_message(
                alert_consumer,
                lambda item: item.get("transactionId") == transaction.transactionId,
            )
            assert scored["correlationId"] == transaction.metadata["correlationId"]
            assert alert["correlationId"] == transaction.metadata["correlationId"]

            await publisher.publish(
                topic=settings.topics.raw, payload=event, key=transaction.transactionId
            )
            await asyncio.sleep(2)

            invalid_correlation = f"invalid-{group_suffix}"
            invalid_event: dict[str, Any] = {
                "schemaVersion": "9.0",
                "eventId": f"evt-invalid-{group_suffix}",
                "metadata": {"correlationId": invalid_correlation},
            }
            await publisher.publish(
                topic=settings.topics.raw,
                payload=invalid_event,
                key=str(invalid_event["eventId"]),
            )
            dead_letter = await _matching_message(
                dlq_consumer,
                lambda item: item.get("correlationId") == invalid_correlation,
            )
            assert dead_letter["processingStage"] == "VALIDATION"

            deadline = monotonic() + 20
            dead_letter_record: dict[str, Any] | None = None
            while monotonic() < deadline:
                response = await client.get("/api/v1/dead-letter-events", headers=headers)
                response.raise_for_status()
                dead_letter_record = next(
                    (
                        item
                        for item in response.json()["items"]
                        if item["correlationId"] == invalid_correlation
                    ),
                    None,
                )
                if dead_letter_record:
                    break
                await asyncio.sleep(0.5)
            assert dead_letter_record is not None

            unauthorized = await client.post(
                f"/api/v1/dead-letter-events/{dead_letter_record['id']}/replay"
            )
            assert unauthorized.status_code == 403
            replayed = await client.post(
                f"/api/v1/dead-letter-events/{dead_letter_record['id']}/replay",
                headers={"X-API-Key": admin_key},
            )
            assert replayed.status_code == 200

            retry_transaction = generate_transaction(Scenario.HIGH_AMOUNT)
            retry_correlation = f"retry-{group_suffix}"
            retry_transaction.metadata["correlationId"] = retry_correlation
            retry_event = transaction_to_event(retry_transaction)
            retry_envelope = build_retry_envelope(
                payload=retry_event,
                target_topic=settings.topics.raw,
                processing_stage="E2E_TEST",
                correlation_id=retry_correlation,
                failure_reason="synthetic transient failure",
                attempt=1,
                policy=RetryPolicy(base_delay_seconds=0),
                now=datetime.now(UTC),
            )
            await publisher.publish(
                topic=settings.topics.retry,
                payload=retry_envelope,
                key=retry_transaction.transactionId,
            )
            retried_risk = await _wait_for_risk(client, retry_transaction.transactionId, headers)
            assert retried_risk["transactionId"] == retry_transaction.transactionId

            detail_response = await client.get(
                f"/api/v1/transactions/{transaction.transactionId}", headers=headers
            )
            detail_response.raise_for_status()
            detail = detail_response.json()
            assert detail["featureSetVersion"] == "features-v1"
            assert detail["risk"]["reasons"]
            assert (
                sum(attempt["status"] == "SCORED" for attempt in detail["processingTimeline"]) == 1
            )
            assert (
                sum(attempt["status"] == "DUPLICATE" for attempt in detail["processingTimeline"])
                >= 1
            )

            alerts_response = await client.get("/api/v1/alerts", headers=headers)
            alerts_response.raise_for_status()
            transaction_alerts = [
                item
                for item in alerts_response.json()["items"]
                if transaction.transactionId in item["description"]
            ]
            assert len(transaction_alerts) == 1

        async with httpx.AsyncClient(timeout=10) as client:
            validation_metrics = await client.get("http://localhost:9101/metrics")
            scoring_metrics = await client.get("http://localhost:9102/metrics")
            retry_metrics = await client.get("http://localhost:9103/metrics")
            assert (
                validation_metrics.status_code
                == scoring_metrics.status_code
                == retry_metrics.status_code
                == 200
            )
            assert "sentinelrisk_events_validated_total" in validation_metrics.text
            assert "sentinelrisk_events_scored_total" in scoring_metrics.text
            assert "sentinelrisk_retry_events_total" in retry_metrics.text
    finally:
        await publisher.stop()
        await asyncio.gather(scored_consumer.stop(), alert_consumer.stop(), dlq_consumer.stop())
