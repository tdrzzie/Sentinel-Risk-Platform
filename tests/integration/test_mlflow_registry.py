from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest
from ml.training.mlflow_compat import log_sklearn_artifact_and_register
from sklearn.linear_model import LogisticRegression

from sentinelrisk.shared.model_registry import activate_candidate, validate_candidate
from sentinelrisk.shared.settings import Settings

mlflow = pytest.importorskip("mlflow")
mlflow_sklearn = pytest.importorskip("mlflow.sklearn")


def test_mlflow_candidate_validation_and_activation(tmp_path: Path) -> None:
    tracking_uri = f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}"
    model_name = f"sentinelrisk-test-{uuid4().hex}"
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(f"registry-test-{uuid4().hex}")
    features = np.asarray([[0, 0], [0, 1], [1, 0], [1, 1]], dtype=float)
    labels = np.asarray([0, 0, 0, 1])
    model = LogisticRegression().fit(features, labels)

    with mlflow.start_run():
        mlflow.log_metrics(
            {
                "precision": 0.8,
                "recall": 0.7,
                "f1": 0.746,
                "roc_auc": 0.9,
                "pr_auc": 0.8,
                "false_positive_rate": 0.1,
            }
        )
        mlflow.set_tags({"dataset_version": "test-v1", "feature_set_version": "features-v1"})
        registered_version = log_sklearn_artifact_and_register(
            mlflow=mlflow,
            mlflow_sklearn=mlflow_sklearn,
            model=model,
            registered_model_name=model_name,
        )

    assert registered_version is not None
    version = registered_version
    settings = replace(
        Settings.from_env(),
        mlflow_tracking_uri=tracking_uri,
        mlflow_model_name=model_name,
        promoted_model_dir=str(tmp_path / "active"),
        minimum_pr_auc=0.5,
    )

    candidate = validate_candidate(settings, version)
    manifest_path = activate_candidate(settings, candidate)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["modelVersion"] == f"{model_name}:{version}"
    assert Path(manifest["artifactPath"]).exists()
    assert manifest["datasetVersion"] == "test-v1"
