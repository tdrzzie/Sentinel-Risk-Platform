from __future__ import annotations

from ml.training.compare_models import compare


def test_model_comparison_evaluates_candidates_and_selects_by_pr_auc() -> None:
    winner, model, results = compare(rows=600, seed=42)

    assert winner in {
        "logistic-regression",
        "random-forest",
        "hist-gradient-boosting",
    }
    assert hasattr(model, "predict_proba")
    assert results[winner]["pr_auc"] == max(candidate["pr_auc"] for candidate in results.values())
    for metrics in results.values():
        assert {
            "precision",
            "recall",
            "f1",
            "roc_auc",
            "pr_auc",
            "false_positive_rate",
            "confusion_matrix",
            "mean_inference_latency_ms",
            "training_seconds",
        } <= metrics.keys()
