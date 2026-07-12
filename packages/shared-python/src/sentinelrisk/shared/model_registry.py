from __future__ import annotations

import importlib
import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from sentinelrisk.shared.settings import Settings


class ModelRegistryError(RuntimeError):
    pass


@dataclass(frozen=True)
class ValidatedCandidate:
    name: str
    version: str
    run_id: str
    source: str
    metrics: dict[str, float]
    tags: dict[str, str]

    @property
    def runtime_version(self) -> str:
        return f"{self.name}:{self.version}"


def validate_candidate(settings: Settings, version: str) -> ValidatedCandidate:
    try:
        mlflow: Any = importlib.import_module("mlflow")
        tracking: Any = importlib.import_module("mlflow.tracking")
        mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
        client = tracking.MlflowClient(tracking_uri=settings.mlflow_tracking_uri)
        model_version = client.get_model_version(settings.mlflow_model_name, version)
        run = client.get_run(model_version.run_id)
    except Exception as exc:
        raise ModelRegistryError(f"Unable to load MLflow model version {version}: {exc}") from exc

    metrics = {str(key): float(value) for key, value in run.data.metrics.items()}
    required = {"precision", "recall", "f1", "roc_auc", "pr_auc", "false_positive_rate"}
    missing = sorted(required - metrics.keys())
    if missing:
        raise ModelRegistryError(
            f"Model version {version} is missing validation metrics: {', '.join(missing)}"
        )
    if metrics["pr_auc"] < settings.minimum_pr_auc:
        raise ModelRegistryError(
            f"Model version {version} PR-AUC {metrics['pr_auc']:.4f} is below "
            f"the configured minimum {settings.minimum_pr_auc:.4f}"
        )
    tags = {str(key): str(value) for key, value in run.data.tags.items()}
    for required_tag in ("dataset_version", "feature_set_version"):
        if not tags.get(required_tag):
            raise ModelRegistryError(
                f"Model version {version} is missing required tag {required_tag}"
            )
    return ValidatedCandidate(
        name=settings.mlflow_model_name,
        version=str(model_version.version),
        run_id=str(model_version.run_id),
        source=str(model_version.source),
        metrics=metrics,
        tags=tags,
    )


def activate_candidate(settings: Settings, candidate: ValidatedCandidate) -> Path:
    mlflow: Any = importlib.import_module("mlflow")
    artifacts: Any = importlib.import_module("mlflow.artifacts")
    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    active_dir = Path(settings.promoted_model_dir)
    active_dir.mkdir(parents=True, exist_ok=True)
    try:
        with TemporaryDirectory(dir=active_dir.parent) as temporary_dir:
            downloaded = Path(
                artifacts.download_artifacts(
                    artifact_uri=candidate.source,
                    dst_path=temporary_dir,
                    tracking_uri=settings.mlflow_tracking_uri,
                )
            )
            model_files = list(downloaded.rglob("model.pkl"))
            if not model_files:
                raise ModelRegistryError("MLflow model artifact does not contain model.pkl")
            staged_artifact = active_dir / "model.joblib.tmp"
            final_artifact = active_dir / "model.joblib"
            shutil.copy2(model_files[0], staged_artifact)
            staged_artifact.replace(final_artifact)
    except ModelRegistryError:
        raise
    except Exception as exc:
        raise ModelRegistryError(f"Unable to download promoted model: {exc}") from exc

    manifest = {
        "modelName": candidate.name,
        "modelVersion": candidate.runtime_version,
        "registryVersion": candidate.version,
        "runId": candidate.run_id,
        "artifactPath": str(final_artifact.resolve()),
        "metrics": candidate.metrics,
        "datasetVersion": candidate.tags["dataset_version"],
        "featureSetVersion": candidate.tags["feature_set_version"],
    }
    manifest_path = active_dir / "manifest.json"
    staged_manifest = active_dir / "manifest.json.tmp"
    staged_manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    staged_manifest.replace(manifest_path)
    return manifest_path
