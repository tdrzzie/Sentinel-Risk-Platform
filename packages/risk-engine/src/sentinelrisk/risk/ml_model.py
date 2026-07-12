from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from sentinelrisk.canonical.risk import RiskReason
from sentinelrisk.risk.features import RiskFeatures

logger = logging.getLogger(__name__)

FEATURE_NAMES = (
    "amount_minor_units",
    "transactions_last_minute",
    "beneficiaries_last_hour",
    "failed_attempts_last_hour",
    "is_new_device",
    "unusual_location",
    "is_cross_border",
    "duplicate_indicator",
    "hour_utc",
)

FEATURE_DESCRIPTIONS = {
    "amount_minor_units": "The model associated transaction amount with elevated risk.",
    "transactions_last_minute": "The model associated recent transaction velocity with risk.",
    "beneficiaries_last_hour": "The model associated recent beneficiary activity with risk.",
    "failed_attempts_last_hour": "The model associated recent failed attempts with risk.",
    "is_new_device": "The model associated a new device indicator with risk.",
    "unusual_location": "The model associated unusual location metadata with risk.",
    "is_cross_border": "The model associated cross-border activity with risk.",
    "duplicate_indicator": "The model associated a duplicate-request indicator with risk.",
    "hour_utc": "The model associated the transaction hour with risk.",
}


class ModelScorer(Protocol):
    @property
    def model_version(self) -> str: ...

    def score(self, features: RiskFeatures) -> float: ...

    def explain(self, features: RiskFeatures) -> list[RiskReason]: ...


def feature_row(features: RiskFeatures) -> list[float]:
    return [
        float(features.amount_minor_units),
        float(features.transactions_last_minute),
        float(features.beneficiaries_last_hour),
        float(features.failed_attempts_last_hour),
        float(features.is_new_device),
        float(features.unusual_location),
        float(features.is_cross_border),
        float(features.duplicate_indicator),
        float(features.hour_utc),
    ]


class BaselineModelScorer:
    """Interpretable fallback scorer used when no trained artifact is available."""

    model_version = "baseline-risk-model:1"

    def score(self, features: RiskFeatures) -> float:
        amount_scaled = min(features.amount_minor_units / 250_000, 3.0)
        velocity_scaled = min(features.transactions_last_minute / 10, 2.0)
        beneficiary_scaled = min(features.beneficiaries_last_hour / 5, 2.0)
        failed_scaled = min(features.failed_attempts_last_hour / 4, 2.0)
        raw = -2.2
        raw += 0.85 * amount_scaled
        raw += 0.75 * velocity_scaled
        raw += 0.60 * beneficiary_scaled
        raw += 0.65 * failed_scaled
        raw += 0.75 if features.is_new_device else 0
        raw += 0.55 if features.unusual_location else 0
        raw += 0.50 if features.is_cross_border else 0
        raw += 0.45 if features.duplicate_indicator else 0
        probability = 1 / (1 + math.exp(-raw))
        return round(probability * 100, 2)

    def explain(self, features: RiskFeatures) -> list[RiskReason]:
        weighted = {
            "amount_minor_units": 0.85 * min(features.amount_minor_units / 250_000, 3.0),
            "transactions_last_minute": 0.75 * min(features.transactions_last_minute / 10, 2.0),
            "beneficiaries_last_hour": 0.60 * min(features.beneficiaries_last_hour / 5, 2.0),
            "failed_attempts_last_hour": 0.65 * min(features.failed_attempts_last_hour / 4, 2.0),
            "is_new_device": 0.75 if features.is_new_device else 0.0,
            "unusual_location": 0.55 if features.unusual_location else 0.0,
            "is_cross_border": 0.50 if features.is_cross_border else 0.0,
            "duplicate_indicator": 0.45 if features.duplicate_indicator else 0.0,
        }
        return _reasons_from_contributions(weighted, prefix="MODEL_NATIVE")


class SklearnArtifactScorer:
    """Loads a scikit-learn artifact and provides guarded SHAP/native explanations."""

    def __init__(self, artifact_path: Path, model_version: str = "baseline-risk-model:1") -> None:
        import joblib

        self._pipeline = joblib.load(artifact_path)
        self._model_version = model_version

    @property
    def model_version(self) -> str:
        return self._model_version

    def score(self, features: RiskFeatures) -> float:
        row = [feature_row(features)]
        if hasattr(self._pipeline, "predict_proba"):
            probability = float(self._pipeline.predict_proba(row)[0][1])
        else:
            probability = float(self._pipeline.predict(row)[0])
        return round(max(0, min(1, probability)) * 100, 2)

    def explain(self, features: RiskFeatures) -> list[RiskReason]:
        row = np.asarray([feature_row(features)], dtype=float)
        try:
            contributions = self._shap_contributions(row)
            return _reasons_from_contributions(contributions, prefix="MODEL_SHAP")
        except Exception as exc:
            logger.warning(
                "SHAP explanation failed; using model-native explanation",
                extra={"error_type": type(exc).__name__, "model_version": self.model_version},
            )
            return self._native_explanation(row)

    def _shap_contributions(self, row: np.ndarray[Any, Any]) -> dict[str, float]:
        import shap

        estimator = self._pipeline
        transformed = row
        if hasattr(self._pipeline, "steps"):
            transformer = self._pipeline[:-1]
            estimator = self._pipeline[-1]
            transformed = np.asarray(transformer.transform(row))
        explainer = shap.TreeExplainer(estimator)
        values = np.asarray(explainer.shap_values(transformed))
        if values.ndim == 3:
            values = values[0, :, -1]
        elif values.ndim == 2:
            values = values[0]
        return {name: float(value) for name, value in zip(FEATURE_NAMES, values, strict=False)}

    def _native_explanation(self, row: np.ndarray[Any, Any]) -> list[RiskReason]:
        estimator = self._pipeline
        transformed = row[0]
        if hasattr(self._pipeline, "steps"):
            transformer = self._pipeline[:-1]
            estimator = self._pipeline[-1]
            transformed = np.asarray(transformer.transform(row))[0]
        if hasattr(estimator, "feature_importances_"):
            values = np.asarray(estimator.feature_importances_) * np.abs(transformed)
        elif hasattr(estimator, "coef_"):
            values = np.asarray(estimator.coef_)[0] * transformed
        else:
            return []
        contributions = {
            name: float(value) for name, value in zip(FEATURE_NAMES, values, strict=False)
        }
        return _reasons_from_contributions(contributions, prefix="MODEL_NATIVE")


class ReloadingModelScorer:
    """Keeps the last working scorer and reloads a promoted artifact atomically."""

    def __init__(self, fallback: ModelScorer, active_manifest_path: Path) -> None:
        self._scorer = fallback
        self._active_manifest_path = active_manifest_path
        self._manifest_mtime_ns: int | None = None

    @property
    def model_version(self) -> str:
        self._refresh()
        return self._scorer.model_version

    def score(self, features: RiskFeatures) -> float:
        self._refresh()
        return self._scorer.score(features)

    def explain(self, features: RiskFeatures) -> list[RiskReason]:
        self._refresh()
        return self._scorer.explain(features)

    def _refresh(self) -> None:
        try:
            stat = self._active_manifest_path.stat()
            if stat.st_mtime_ns == self._manifest_mtime_ns:
                return
            manifest = json.loads(self._active_manifest_path.read_text(encoding="utf-8"))
            artifact_path = Path(str(manifest["artifactPath"]))
            model_version = str(manifest["modelVersion"])
            candidate = SklearnArtifactScorer(artifact_path, model_version=model_version)
            self._scorer = candidate
            self._manifest_mtime_ns = stat.st_mtime_ns
            logger.info("loaded promoted model", extra={"model_version": model_version})
        except FileNotFoundError:
            return
        except Exception as exc:
            logger.error(
                "promoted model reload failed; retaining current model",
                extra={"error_type": type(exc).__name__},
            )


def _reasons_from_contributions(
    contributions: dict[str, float], *, prefix: str
) -> list[RiskReason]:
    positive = [(name, abs(value)) for name, value in contributions.items() if value > 0]
    if not positive:
        return []
    top = sorted(positive, key=lambda item: item[1], reverse=True)[:3]
    total = sum(value for _name, value in top) or 1.0
    return [
        RiskReason(
            code=f"{prefix}_{name.upper()}",
            description=FEATURE_DESCRIPTIONS[name],
            contribution=round(min(value / total, 1.0), 4),
        )
        for name, value in top
    ]


def load_model_scorer(
    artifact_path: str | None = None, active_manifest_path: str | None = None
) -> ModelScorer:
    scorer: ModelScorer
    if artifact_path:
        path = Path(artifact_path)
        if path.exists():
            scorer = SklearnArtifactScorer(path)
        else:
            logger.warning(
                "configured model artifact does not exist; using deterministic fallback",
                extra={"artifact_path": str(path)},
            )
            scorer = BaselineModelScorer()
    else:
        logger.warning("no model artifact configured; using deterministic fallback")
        scorer = BaselineModelScorer()
    if active_manifest_path:
        return ReloadingModelScorer(scorer, Path(active_manifest_path))
    return scorer
