from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np

from sentinelrisk.canonical.risk import RiskReason
from sentinelrisk.risk.engine import RiskEngine
from sentinelrisk.risk.features import RiskFeatures, build_features
from sentinelrisk.risk.ml_model import (
    BaselineModelScorer,
    ReloadingModelScorer,
    SklearnArtifactScorer,
)
from sentinelrisk.simulator.generator import Scenario, generate_transaction


class ConstantProbabilityModel:
    feature_importances_ = np.asarray([0.6, 0.2, 0.1, 0.1, 0, 0, 0, 0, 0])

    def predict_proba(self, rows: list[list[float]]) -> np.ndarray:
        return np.asarray([[0.2, 0.8] for _row in rows])


class ExplanationFailureScorer:
    model_version = "explanation-failure:1"

    def score(self, _features: RiskFeatures) -> float:
        return 40.0

    def explain(self, _features: RiskFeatures) -> list[RiskReason]:
        raise RuntimeError("explanation unavailable")


def test_baseline_model_returns_model_native_reasons() -> None:
    transaction = generate_transaction(Scenario.NEW_DEVICE)
    reasons = BaselineModelScorer().explain(build_features(transaction))
    assert reasons
    assert all(reason.code.startswith("MODEL_NATIVE_") for reason in reasons)


def test_explanation_failure_does_not_prevent_scoring() -> None:
    transaction = generate_transaction(Scenario.NORMAL)
    transaction.metadata = {}
    result = RiskEngine(model_scorer=ExplanationFailureScorer()).score(transaction)
    assert result.modelVersion == "explanation-failure:1"
    assert result.riskScore > 0
    assert result.reasons[0].code == "BASELINE_MODEL_SIGNAL"


def test_sklearn_explanation_falls_back_to_model_native(tmp_path: Path) -> None:
    artifact = tmp_path / "model.joblib"
    joblib.dump(ConstantProbabilityModel(), artifact)
    scorer = SklearnArtifactScorer(artifact, model_version="candidate:2")
    reasons = scorer.explain(build_features(generate_transaction(Scenario.HIGH_AMOUNT)))
    assert reasons
    assert all(reason.code.startswith("MODEL_NATIVE_") for reason in reasons)


def test_reloading_scorer_activates_atomic_manifest(tmp_path: Path) -> None:
    artifact = tmp_path / "promoted.joblib"
    manifest = tmp_path / "manifest.json"
    joblib.dump(ConstantProbabilityModel(), artifact)
    scorer = ReloadingModelScorer(BaselineModelScorer(), manifest)
    manifest.write_text(
        json.dumps(
            {
                "artifactPath": str(artifact),
                "modelVersion": "sentinelrisk-transaction-risk:7",
            }
        ),
        encoding="utf-8",
    )
    features = build_features(generate_transaction(Scenario.NORMAL))
    assert scorer.score(features) == 80.0
    assert scorer.model_version == "sentinelrisk-transaction-risk:7"
