from __future__ import annotations

import os
from pathlib import Path

import httpx
import pytest
from ml.training.compare_models import evaluate_model
from ml.training.mlflow_compat import log_sklearn_artifact_and_register
from ml.training.train_baseline import build_synthetic_dataset
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from sentinelrisk.canonical.serialization import transaction_to_event
from sentinelrisk.simulator.generator import Scenario, generate_transaction

mlflow = pytest.importorskip("mlflow")
mlflow_sklearn = pytest.importorskip("mlflow.sklearn")
pytestmark = pytest.mark.docker


def _local_env() -> dict[str, str]:
    path = Path(".env")
    if not path.exists():
        return {}
    return {
        key.strip(): value.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#") and "=" in line
        for key, value in [line.split("=", 1)]
    }


def test_mlflow_validation_promotion_and_runtime_loading() -> None:
    if os.getenv("SENTINELRISK_RUN_DOCKER_TESTS") != "1":
        pytest.skip("set SENTINELRISK_RUN_DOCKER_TESTS=1 to run Docker acceptance tests")

    tracking_uri = os.getenv("SENTINELRISK_E2E_MLFLOW_URL", "http://localhost:5000")
    api_url = os.getenv("SENTINELRISK_E2E_API_URL", "http://localhost:8000")
    model_name = "sentinelrisk-transaction-risk"
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment("sentinelrisk-phase-2-e2e")
    features, labels = build_synthetic_dataset(rows=1000, seed=84)
    split = 750
    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(class_weight="balanced", max_iter=1000, random_state=84),
    )
    model.fit(features[:split], labels[:split])
    metrics = evaluate_model(model, features[split:], labels[split:])

    with mlflow.start_run():
        mlflow.log_metrics(
            {key: float(value) for key, value in metrics.items() if isinstance(value, int | float)}
        )
        mlflow.set_tags(
            {
                "dataset_version": "synthetic-e2e-v1",
                "feature_set_version": "features-v1",
            }
        )
        registered_version = log_sklearn_artifact_and_register(
            mlflow=mlflow,
            mlflow_sklearn=mlflow_sklearn,
            model=model,
            registered_model_name=model_name,
        )
    assert registered_version is not None
    version = registered_version
    env = _local_env()
    admin_key = env.get("SENTINELRISK_ADMIN_API_KEYS", "demo-admin-key").split(",")[0]
    integration_key = env.get("SENTINELRISK_INTEGRATION_API_KEYS", "demo-integration-key").split(
        ","
    )[0]

    with httpx.Client(base_url=api_url, timeout=60) as api:
        validated = api.post(f"/api/v1/models/{version}/validate", headers={"X-API-Key": admin_key})
        validated.raise_for_status()
        assert validated.json()["status"] == "VALIDATED"
        promoted = api.post(f"/api/v1/models/{version}/promote", headers={"X-API-Key": admin_key})
        promoted.raise_for_status()
        expected_runtime_version = f"{model_name}:{version}"
        assert promoted.json()["runtimeModelVersion"] == expected_runtime_version

        transaction = generate_transaction(Scenario.NEW_DEVICE)
        response = api.post(
            "/api/v1/transactions",
            json=transaction_to_event(transaction),
            headers={"X-API-Key": integration_key},
        )
        response.raise_for_status()
        risk = response.json()["risk"]
        assert risk["modelVersion"] == expected_runtime_version
        assert any(reason["code"].startswith("MODEL_") for reason in risk["reasons"])
