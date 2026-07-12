from __future__ import annotations

import argparse
import importlib
import json
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ml.training.mlflow_compat import log_sklearn_artifact_and_register
from ml.training.train_baseline import (
    DATASET_VERSION,
    FEATURE_SET_VERSION,
    build_synthetic_dataset,
)


def candidate_models(seed: int) -> dict[str, Any]:
    return {
        "logistic-regression": make_pipeline(
            StandardScaler(),
            LogisticRegression(class_weight="balanced", max_iter=1000, random_state=seed),
        ),
        "random-forest": RandomForestClassifier(
            n_estimators=120,
            max_depth=7,
            class_weight="balanced",
            random_state=seed,
            n_jobs=-1,
        ),
        "hist-gradient-boosting": HistGradientBoostingClassifier(
            max_iter=120,
            max_leaf_nodes=31,
            learning_rate=0.08,
            random_state=seed,
        ),
    }


def evaluate_model(model: Any, features: np.ndarray, labels: np.ndarray) -> dict[str, Any]:
    started = perf_counter()
    probabilities = np.asarray(model.predict_proba(features))[:, 1]
    inference_seconds = perf_counter() - started
    predictions = (probabilities >= 0.5).astype(int)
    matrix = confusion_matrix(labels, predictions, labels=[0, 1])
    false_positives = int(matrix[0, 1])
    true_negatives = int(matrix[0, 0])
    return {
        "precision": round(float(precision_score(labels, predictions, zero_division=0)), 6),
        "recall": round(float(recall_score(labels, predictions, zero_division=0)), 6),
        "f1": round(float(f1_score(labels, predictions, zero_division=0)), 6),
        "roc_auc": round(float(roc_auc_score(labels, probabilities)), 6),
        "pr_auc": round(float(average_precision_score(labels, probabilities)), 6),
        "false_positive_rate": round(
            false_positives / (false_positives + true_negatives)
            if false_positives + true_negatives
            else 0.0,
            6,
        ),
        "confusion_matrix": matrix.tolist(),
        "mean_inference_latency_ms": round((inference_seconds / len(features)) * 1000, 6),
    }


def compare(*, rows: int, seed: int) -> tuple[str, Any, dict[str, dict[str, Any]]]:
    features, labels = build_synthetic_dataset(rows=rows, seed=seed)
    train_features, test_features, train_labels, test_labels = train_test_split(
        features, labels, test_size=0.25, random_state=seed, stratify=labels
    )
    results: dict[str, dict[str, Any]] = {}
    trained: dict[str, Any] = {}
    for name, model in candidate_models(seed).items():
        training_started = perf_counter()
        model.fit(train_features, train_labels)
        metrics = evaluate_model(model, test_features, test_labels)
        metrics["training_seconds"] = round(perf_counter() - training_started, 6)
        results[name] = metrics
        trained[name] = model
    winner = max(results, key=lambda name: float(results[name]["pr_auc"]))
    return winner, trained[winner], results


def _log_mlflow(
    *,
    tracking_uri: str,
    experiment: str,
    rows: int,
    seed: int,
    winner: str,
    model: Any,
    results: dict[str, dict[str, Any]],
    report_path: Path,
    register_model: bool,
) -> str:
    mlflow: Any = importlib.import_module("mlflow")
    mlflow_sklearn: Any = importlib.import_module("mlflow.sklearn")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment)
    with mlflow.start_run(run_name=f"model-comparison-{winner}") as run:
        mlflow.log_params(
            {
                "seed": seed,
                "training_rows": rows,
                "dataset_version": DATASET_VERSION,
                "feature_set_version": FEATURE_SET_VERSION,
                "selected_model": winner,
                "selection_metric": "pr_auc",
            }
        )
        for model_name, metrics in results.items():
            for metric_name, value in metrics.items():
                if isinstance(value, int | float):
                    mlflow.log_metric(f"{model_name}.{metric_name}", float(value))
        for metric_name, value in results[winner].items():
            if isinstance(value, int | float):
                mlflow.log_metric(metric_name, float(value))
        mlflow.set_tags(
            {
                "dataset_version": DATASET_VERSION,
                "feature_set_version": FEATURE_SET_VERSION,
                "selected_model": winner,
                "validation_status": "candidate",
            }
        )
        mlflow.log_artifact(str(report_path), artifact_path="evaluation")
        registered_name = "sentinelrisk-transaction-risk" if register_model else None
        registered_version = log_sklearn_artifact_and_register(
            mlflow=mlflow,
            mlflow_sklearn=mlflow_sklearn,
            model=model,
            registered_model_name=registered_name,
        )
        if registered_version is not None:
            mlflow.set_tag("registered_model_version", registered_version)
        return str(run.info.run_id)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compare SentinelRisk Phase 2 model candidates.")
    parser.add_argument("--output-dir", type=Path, default=Path("ml/models/comparison"))
    parser.add_argument("--rows", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--tracking-uri")
    parser.add_argument("--experiment", default="sentinelrisk-phase-2")
    parser.add_argument("--register-model", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    winner, model, results = compare(rows=args.rows, seed=args.seed)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = args.output_dir / "candidate-winner.joblib"
    report_path = args.output_dir / "evaluation-report.json"
    joblib.dump(model, artifact_path)
    report: dict[str, Any] = {
        "generatedAt": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "datasetVersion": DATASET_VERSION,
        "featureSetVersion": FEATURE_SET_VERSION,
        "selectionMetric": "pr_auc",
        "selectedModel": winner,
        "rows": args.rows,
        "seed": args.seed,
        "candidates": results,
        "disclaimer": "Synthetic evaluation only; not validated for financial decisions.",
    }
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.tracking_uri:
        report["mlflowRunId"] = _log_mlflow(
            tracking_uri=args.tracking_uri,
            experiment=args.experiment,
            rows=args.rows,
            seed=args.seed,
            winner=winner,
            model=model,
            results=results,
            report_path=report_path,
            register_model=args.register_model,
        )
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"artifact": str(artifact_path), "report": str(report_path), **report}))


if __name__ == "__main__":
    main()
