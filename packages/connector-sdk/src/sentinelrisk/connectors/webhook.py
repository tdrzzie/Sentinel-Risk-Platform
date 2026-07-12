from __future__ import annotations

import hashlib
import hmac
from datetime import UTC, datetime


class WebhookSignatureError(ValueError):
    """Raised when a webhook signature or timestamp cannot be trusted."""


def sign_webhook(secret: str, timestamp: int, body: bytes) -> str:
    message = str(timestamp).encode("ascii") + b"." + body
    digest = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_webhook(
    *,
    secret: str,
    timestamp_header: str,
    signature_header: str,
    body: bytes,
    tolerance_seconds: int = 300,
    now: datetime | None = None,
) -> None:
    try:
        timestamp = int(timestamp_header)
    except ValueError as exc:
        raise WebhookSignatureError("webhook timestamp must be Unix seconds") from exc
    current = now or datetime.now(UTC)
    if abs(current.timestamp() - timestamp) > tolerance_seconds:
        raise WebhookSignatureError("webhook timestamp is outside the allowed window")
    expected = sign_webhook(secret, timestamp, body)
    if not hmac.compare_digest(expected, signature_header):
        raise WebhookSignatureError("webhook signature is invalid")
