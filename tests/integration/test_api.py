from __future__ import annotations

import importlib
from pathlib import Path

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from sentinelrisk.canonical.serialization import transaction_to_event
from sentinelrisk.shared.model_registry import ValidatedCandidate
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

        def candidate(version: str) -> ValidatedCandidate:
            return ValidatedCandidate(
                name="sentinelrisk-transaction-risk",
                version=version,
                run_id=f"run-test-{version}",
                source=f"models:/sentinelrisk-transaction-risk/{version}",
                metrics={
                    "precision": 0.7,
                    "recall": 0.8,
                    "f1": 0.746,
                    "roc_auc": 0.9,
                    "pr_auc": 0.75,
                    "false_positive_rate": 0.1,
                },
                tags={"dataset_version": "test-v1", "feature_set_version": "features-v1"},
            )

        monkeypatch.setattr(
            api_main, "validate_candidate", lambda _settings, version: candidate(version)
        )
        monkeypatch.setattr(
            api_main,
            "activate_candidate",
            lambda *_args: tmp_path / "active" / "manifest.json",
        )
        validated = client.post("/api/v1/models/2/validate")
        assert validated.status_code == 200
        assert validated.json()["status"] == "VALIDATED"
        promoted = client.post("/api/v1/models/2/promote")
        assert promoted.status_code == 200
        assert promoted.json()["runtimeModelVersion"] == "sentinelrisk-transaction-risk:2"
        active = client.get("/api/v1/models/active")
        assert active.status_code == 200
        assert active.json()["version"] == "2"
        performance = client.get("/api/v1/models/active/performance")
        assert performance.status_code == 200
        assert performance.json()["sampleSize"] == 0
        validated_three = client.post("/api/v1/models/3/validate")
        assert validated_three.status_code == 200
        promoted_three = client.post("/api/v1/models/3/promote")
        assert promoted_three.status_code == 200
        rolled_back = client.post("/api/v1/models/2/rollback")
        assert rolled_back.status_code == 200
        assert rolled_back.json()["rollback"] is True
        assert rolled_back.json()["runtimeModelVersion"] == "sentinelrisk-transaction-risk:2"
