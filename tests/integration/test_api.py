from __future__ import annotations

import importlib
from pathlib import Path

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from sentinelrisk.canonical.serialization import transaction_to_event
from sentinelrisk.simulator.generator import Scenario, generate_transaction


def test_rest_ingestion_and_risk_lookup(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("SENTINELRISK_DATABASE_URL", f"sqlite+pysqlite:///{tmp_path}/api.db")
    monkeypatch.setenv("SENTINELRISK_INTEGRATION_API_KEYS", "")
    monkeypatch.setenv("SENTINELRISK_ADMIN_API_KEYS", "")

    api_main = importlib.import_module("sentinelrisk.api.main")
    api_main = importlib.reload(api_main)

    transaction = generate_transaction(Scenario.NEW_DEVICE)
    payload = transaction_to_event(transaction)

    with TestClient(api_main.app) as client:
        response = client.post("/api/v1/transactions", json=payload)
        assert response.status_code == 200
        body = response.json()
        assert body["transactionId"] == transaction.transactionId
        assert body["risk"]["reasons"]

        duplicate = client.post("/api/v1/transactions", json=payload)
        assert duplicate.status_code == 200
        assert duplicate.json()["duplicate"] is True

        risk = client.get(f"/api/v1/transactions/{transaction.transactionId}/risk")
        assert risk.status_code == 200
        assert risk.json()["transactionId"] == transaction.transactionId

        invalid = client.post("/api/v1/transactions", json={"schemaVersion": "9.0"})
        assert invalid.status_code == 422
        error = invalid.json()
        assert error["errorCode"] == "VALIDATION_ERROR"
        assert error["correlationId"]
        assert error["validationDetails"]
