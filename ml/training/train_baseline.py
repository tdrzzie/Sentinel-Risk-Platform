from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

MODEL_NAME = "baseline-risk-model"
MODEL_VERSION = "1"
DATASET_VERSION = "synthetic-v1"
FEATURE_SET_VERSION = "features-v1"


def build_synthetic_dataset(rows: int = 5000, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    amount_minor_units = rng.gamma(shape=2.0, scale=35_000, size=rows)
    transactions_last_minute = rng.poisson(2, size=rows)
    beneficiaries_last_hour = rng.poisson(1, size=rows)
    failed_attempts_last_hour = rng.poisson(0.5, size=rows)
    new_device = rng.binomial(1, 0.12, size=rows)
    unusual_location = rng.binomial(1, 0.08, size=rows)
    cross_border = rng.binomial(1, 0.10, size=rows)
    duplicate = rng.binomial(1, 0.03, size=rows)
    hour_utc = rng.integers(0, 24, size=rows)

    features = np.column_stack(
        [
            amount_minor_units,
            transactions_last_minute,
            beneficiaries_last_hour,
            failed_attempts_last_hour,
            new_device,
            unusual_location,
            cross_border,
            duplicate,
            hour_utc,
        ]
    )
    logits = (
        -4.0
        + (amount_minor_units / 150_000)
        + (transactions_last_minute * 0.25)
        + (beneficiaries_last_hour * 0.20)
        + (failed_attempts_last_hour * 0.35)
        + (new_device * 0.9)
        + (unusual_location * 0.8)
        + (cross_border * 0.55)
        + (duplicate * 1.0)
        + np.isin(hour_utc, [0, 1, 2, 3, 4]) * 0.35
    )
    probability = 1 / (1 + np.exp(-logits))
    labels = rng.binomial(1, probability)
    return features, labels


def _false_positive_rate(labels: np.ndarray, predictions: np.ndarray) -> float:
    matrix = confusion_matrix(labels, predictions, labels=[0, 1])
    false_positives = int(matrix[0, 1])
    true_negatives = int(matrix[0, 0])
    denominator = false_positives + true_negatives
    return false_positives / denominator if denominator else 0.0


def train(*, rows: int, seed: int) -> tuple[RandomForestClassifier, dict[str, object]]:
    features, labels = build_synthetic_dataset(rows=rows, seed=seed)
    train_features, test_features, train_labels, test_labels = train_test_split(
        features, labels, test_size=0.25, random_state=seed, stratify=labels
    )
    model = RandomForestClassifier(
        n_estimators=120,
        max_depth=7,
        class_weight="balanced",
        random_state=seed,
        n_jobs=-1,
    )
    model.fit(train_features, train_labels)

    started = perf_counter()
    probabilities = model.predict_proba(test_features)[:, 1]
    inference_seconds = perf_counter() - started
    predictions = (probabilities >= 0.5).astype(int)
    matrix = confusion_matrix(test_labels, predictions, labels=[0, 1])
    metrics: dict[str, object] = {
        "precision": round(float(precision_score(test_labels, predictions, zero_division=0)), 6),
        "recall": round(float(recall_score(test_labels, predictions, zero_division=0)), 6),
        "f1": round(float(f1_score(test_labels, predictions, zero_division=0)), 6),
        "roc_auc": round(float(roc_auc_score(test_labels, probabilities)), 6),
        "pr_auc": round(float(average_precision_score(test_labels, probabilities)), 6),
        "false_positive_rate": round(_false_positive_rate(test_labels, predictions), 6),
        "confusion_matrix": matrix.tolist(),
        "mean_inference_latency_ms": round((inference_seconds / len(test_features)) * 1000, 6),
        "test_rows": int(len(test_features)),
    }
    return model, metrics


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train the synthetic Phase 1 baseline model.")
    parser.add_argument("--output-dir", type=Path, default=Path("ml/models"))
    parser.add_argument("--rows", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    model, metrics = train(rows=args.rows, seed=args.seed)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = args.output_dir / f"{MODEL_NAME}.joblib"
    manifest_path = args.output_dir / f"{MODEL_NAME}.json"
    joblib.dump(model, artifact_path)
    manifest = {
        "modelName": MODEL_NAME,
        "modelVersion": MODEL_VERSION,
        "datasetVersion": DATASET_VERSION,
        "featureSetVersion": FEATURE_SET_VERSION,
        "trainedAt": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "seed": args.seed,
        "trainingRows": args.rows,
        "metrics": metrics,
        "disclaimer": "Synthetic demonstration model; not validated for financial decisions.",
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"artifact": str(artifact_path), "manifest": str(manifest_path), **manifest}))


if __name__ == "__main__":
    main()
