from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from aiokafka.errors import KafkaError
from sqlalchemy.exc import DBAPIError, OperationalError

RETRY_ATTEMPT_METADATA_KEY = "sentinelriskRetryAttempt"


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 30.0

    def delay_seconds(self, attempt: int) -> float:
        if attempt < 1:
            raise ValueError("attempt must be at least 1")
        delay = self.base_delay_seconds * (2 ** (attempt - 1))
        return float(min(delay, self.max_delay_seconds))


def retry_attempt(payload: dict[str, Any]) -> int:
    metadata = payload.get("metadata")
    if not isinstance(metadata, dict):
        return 0
    value = metadata.get(RETRY_ATTEMPT_METADATA_KEY, 0)
    return value if isinstance(value, int) and value >= 0 else 0


def build_retry_envelope(
    *,
    payload: dict[str, Any],
    target_topic: str,
    processing_stage: str,
    correlation_id: str,
    failure_reason: str,
    attempt: int,
    policy: RetryPolicy,
    now: datetime | None = None,
) -> dict[str, Any]:
    timestamp = now or datetime.now(UTC)
    retry_at = timestamp + timedelta(seconds=policy.delay_seconds(attempt))
    return {
        "originalPayload": payload,
        "targetTopic": target_topic,
        "processingStage": processing_stage,
        "attemptCount": attempt,
        "correlationId": correlation_id,
        "failureReason": failure_reason,
        "retryAt": retry_at.isoformat(),
    }


def restore_retry_payload(envelope: dict[str, Any]) -> tuple[dict[str, Any], str, int]:
    payload = envelope.get("originalPayload")
    target_topic = envelope.get("targetTopic")
    attempt = envelope.get("attemptCount")
    correlation_id = envelope.get("correlationId")
    if not isinstance(payload, dict):
        raise ValueError("retry envelope originalPayload must be an object")
    if not isinstance(target_topic, str) or not target_topic:
        raise ValueError("retry envelope targetTopic must be a non-empty string")
    if not isinstance(attempt, int) or attempt < 1:
        raise ValueError("retry envelope attemptCount must be a positive integer")

    restored = dict(payload)
    raw_metadata = restored.get("metadata")
    metadata = dict(raw_metadata) if isinstance(raw_metadata, dict) else {}
    metadata[RETRY_ATTEMPT_METADATA_KEY] = attempt
    if isinstance(correlation_id, str) and correlation_id:
        metadata["correlationId"] = correlation_id
    restored["metadata"] = metadata
    return restored, target_topic, attempt


def is_transient_failure(exc: Exception) -> bool:
    if isinstance(exc, (OperationalError, KafkaError, TimeoutError, ConnectionError)):
        return True
    if isinstance(exc, DBAPIError):
        return bool(exc.connection_invalidated)
    return isinstance(exc, OSError)


def retry_due_at(envelope: dict[str, Any]) -> datetime:
    raw = envelope.get("retryAt")
    if not isinstance(raw, str):
        raise ValueError("retry envelope retryAt must be an ISO timestamp")
    due = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if due.tzinfo is None:
        raise ValueError("retry envelope retryAt must include a timezone")
    return due.astimezone(UTC)
