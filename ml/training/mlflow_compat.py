from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any


def log_sklearn_artifact_and_register(
    *,
    mlflow: Any,
    mlflow_sklearn: Any,
    model: Any,
    registered_model_name: str | None,
) -> str | None:
    active_run = mlflow.active_run()
    if active_run is None:
        raise RuntimeError("an active MLflow run is required")
    run_id = str(active_run.info.run_id)
    with TemporaryDirectory() as temporary_dir:
        model_dir = Path(temporary_dir) / "model"
        mlflow_sklearn.save_model(
            model,
            path=str(model_dir),
            serialization_format="cloudpickle",
        )
        mlflow.log_artifacts(str(model_dir), artifact_path="model")
    if registered_model_name is None:
        return None

    client = mlflow.tracking.MlflowClient()
    try:
        client.get_registered_model(registered_model_name)
    except Exception:
        client.create_registered_model(registered_model_name)
    version = client.create_model_version(
        name=registered_model_name,
        source=f"runs:/{run_id}/model",
        run_id=run_id,
    )
    return str(version.version)
