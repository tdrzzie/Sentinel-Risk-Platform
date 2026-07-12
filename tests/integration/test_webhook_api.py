from __future__ import annotations

import importlib
import json
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from sentinelrisk.connectors import sign_webhook


def test_signed_webhook_ingestion_and_idempotency(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    secret = "integration-webhook-secret"
    monkeypatch.setenv("SENTINELRISK_DATABASE_URL", f"sqlite+pysqlite:///{tmp_path}/webhook.db")
    monkeypatch.setenv(
        "SENTINELRISK_WEBHOOK_SECRETS_JSON", json.dumps({"example-payments": secret})
    )

    api_main = importlib.import_module("sentinelrisk.api.main")
    api_main = importlib.reload(api_main)
    payload = {
        "version": "1",
        "event_id": "evt-webhook-1",
        "payment_id": "pay-webhook-1",
        "idempotency_key": "idem-webhook-1",
        "merchant_id": "merchant-1",
        "account_id": "account-1",
        "amount": "125.50",
        "currency": "USD",
        "country": "ZW",
        "occurred_at": "2026-07-12T12:00:00Z",
    }
    body = json.dumps(payload, separators=(",", ":")).encode()
    timestamp = int(datetime.now(UTC).timestamp())
    headers = {
        "Content-Type": "application/json",
        "X-SentinelRisk-Timestamp": str(timestamp),
        "X-SentinelRisk-Signature": sign_webhook(secret, timestamp, body),
    }

    with TestClient(api_main.app) as client:
        response = client.post("/api/v1/webhooks/example-payments", content=body, headers=headers)
        assert response.status_code == 200
        assert response.json()["transactionId"] == "pay-webhook-1"

        duplicate = client.post("/api/v1/webhooks/example-payments", content=body, headers=headers)
        assert duplicate.status_code == 200
        assert duplicate.json()["duplicate"] is True

        tampered = client.post(
            "/api/v1/webhooks/example-payments", content=body + b" ", headers=headers
        )
        assert tampered.status_code == 401
        assert tampered.json()["errorCode"] == "WEBHOOK_SIGNATURE_IS_INVALID"
