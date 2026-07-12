from __future__ import annotations

from pathlib import Path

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

    x = np.column_stack(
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
    y = rng.binomial(1, probability)
    return x, y


def main() -> None:
    x, y = build_synthetic_dataset()
    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=0.25, random_state=42, stratify=y
    )
    model = RandomForestClassifier(
        n_estimators=120,
        max_depth=7,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    model.fit(x_train, y_train)
    predictions = model.predict(x_test)
    probabilities = model.predict_proba(x_test)[:, 1]
    metrics = {
        "precision": precision_score(y_test, predictions, zero_division=0),
        "recall": recall_score(y_test, predictions, zero_division=0),
        "f1": f1_score(y_test, predictions, zero_division=0),
        "roc_auc": roc_auc_score(y_test, probabilities),
        "pr_auc": average_precision_score(y_test, probabilities),
        "confusion_matrix": confusion_matrix(y_test, predictions).tolist(),
    }
    output = Path("ml/models/baseline-risk-model.joblib")
    output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, output)
    print(f"Wrote {output}")
    print(metrics)


if __name__ == "__main__":
    main()
