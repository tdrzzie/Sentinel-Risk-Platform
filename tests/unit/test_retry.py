from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import OperationalError

from sentinelrisk.shared.retry import (
    RETRY_ATTEMPT_METADATA_KEY,
    RetryPolicy,
    build_retry_envelope,
    is_transient_failure,
    restore_retry_payload,
    retry_attempt,
    retry_due_at,
)


def test_retry_policy_uses_bounded_exponential_backoff() -> None:
    policy = RetryPolicy(base_delay_seconds=2, max_delay_seconds=5)
    assert [policy.delay_seconds(attempt) for attempt in range(1, 5)] == [2, 4, 5, 5]


def test_retry_envelope_preserves_payload_and_correlation() -> None:
    now = datetime(2026, 7, 12, tzinfo=UTC)
    policy = RetryPolicy(base_delay_seconds=2)
    payload = {"eventId": "evt-1", "metadata": {"correlationId": "corr-1"}}
    envelope = build_retry_envelope(
        payload=payload,
        target_topic="validated",
        processing_stage="SCORING",
        correlation_id="corr-1",
        failure_reason="database unavailable",
        attempt=2,
        policy=policy,
        now=now,
    )

    restored, topic, attempt = restore_retry_payload(envelope)

    assert topic == "validated"
    assert attempt == 2
    assert retry_due_at(envelope) == now + timedelta(seconds=4)
    assert restored["metadata"]["correlationId"] == "corr-1"
    assert restored["metadata"][RETRY_ATTEMPT_METADATA_KEY] == 2
    assert retry_attempt(restored) == 2
    assert RETRY_ATTEMPT_METADATA_KEY not in payload["metadata"]


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (TimeoutError(), True),
        (ConnectionError(), True),
        (OSError(), True),
        (OperationalError("statement", {}, Exception("offline")), True),
        (ValueError("invalid payload"), False),
    ],
)
def test_transient_failure_classification(error: Exception, expected: bool) -> None:
    assert is_transient_failure(error) is expected


def test_restore_rejects_malformed_retry_envelope() -> None:
    with pytest.raises(ValueError, match="originalPayload"):
        restore_retry_payload({"targetTopic": "validated", "attemptCount": 1})
