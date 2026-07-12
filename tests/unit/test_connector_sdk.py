from datetime import UTC, datetime, timedelta

import pytest

from sentinelrisk.connectors import (
    AdapterRegistry,
    UnsupportedPayloadVersionError,
    WebhookSignatureError,
    sign_webhook,
    verify_webhook,
)
from sentinelrisk.connectors.examples import ExamplePaymentAdapter


def test_webhook_signature_accepts_exact_body_and_current_timestamp() -> None:
    now = datetime(2026, 7, 12, 12, 0, tzinfo=UTC)
    timestamp = int(now.timestamp())
    body = b'{"payment_id":"pay-1"}'

    verify_webhook(
        secret="test-secret",
        timestamp_header=str(timestamp),
        signature_header=sign_webhook("test-secret", timestamp, body),
        body=body,
        now=now,
    )


def test_webhook_signature_rejects_tampering_and_stale_timestamp() -> None:
    now = datetime(2026, 7, 12, 12, 0, tzinfo=UTC)
    timestamp = int(now.timestamp())
    signature = sign_webhook("test-secret", timestamp, b"original")

    with pytest.raises(WebhookSignatureError, match="invalid"):
        verify_webhook(
            secret="test-secret",
            timestamp_header=str(timestamp),
            signature_header=signature,
            body=b"tampered",
            now=now,
        )
    with pytest.raises(WebhookSignatureError, match="outside"):
        verify_webhook(
            secret="test-secret",
            timestamp_header=str(timestamp),
            signature_header=signature,
            body=b"original",
            now=now + timedelta(minutes=6),
        )


def test_adapter_registry_and_payload_version_contract() -> None:
    adapter = ExamplePaymentAdapter()
    registry = AdapterRegistry()
    registry.register("example-payments", adapter)

    assert registry.get("EXAMPLE-PAYMENTS") is adapter
    assert registry.names == ("example-payments",)
    with pytest.raises(ValueError, match="already registered"):
        registry.register("example-payments", adapter)
    with pytest.raises(UnsupportedPayloadVersionError):
        adapter.to_canonical({"version": "2"})
