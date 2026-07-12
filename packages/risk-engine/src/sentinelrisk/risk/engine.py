from __future__ import annotations

import logging
from datetime import UTC, datetime

from sentinelrisk.canonical.models import CanonicalTransaction
from sentinelrisk.canonical.risk import RecommendedAction, RiskLevel, RiskReason, RiskResult
from sentinelrisk.risk.features import build_features
from sentinelrisk.risk.ml_model import ModelScorer, load_model_scorer
from sentinelrisk.risk.rules import DEFAULT_RULE_CONFIG, RuleConfig, evaluate_rules


class RiskEngine:
    def __init__(
        self,
        rule_config: RuleConfig = DEFAULT_RULE_CONFIG,
        model_scorer: ModelScorer | None = None,
    ) -> None:
        self.rule_config = rule_config
        self.model_scorer = model_scorer or load_model_scorer()

    def score(self, transaction: CanonicalTransaction) -> RiskResult:
        features = build_features(transaction)
        rule_outcomes = evaluate_rules(features, self.rule_config)
        model_score = self.model_scorer.score(features)
        try:
            model_reasons = self.model_scorer.explain(features)
        except Exception:
            logging.getLogger(__name__).exception("model explanation failed; scoring continues")
            model_reasons = []
        rule_score = min(100.0, sum(outcome.reason.contribution for outcome in rule_outcomes) * 100)
        blended_score = (model_score * 0.55) + (rule_score * 0.45)
        risk_score = round(min(100.0, max(blended_score, rule_score)), 2)

        reasons = [outcome.reason for outcome in rule_outcomes] + model_reasons
        if not reasons:
            reasons.append(
                RiskReason(
                    code="BASELINE_MODEL_SIGNAL",
                    description=(
                        "The baseline model did not identify a dominant rule-specific driver."
                    ),
                    contribution=round(min(model_score / 100, 1.0), 2),
                )
            )

        risk_level = _risk_level(risk_score)
        return RiskResult(
            transactionId=transaction.transactionId,
            riskScore=risk_score,
            riskLevel=risk_level,
            recommendedAction=_recommended_action(risk_level),
            modelVersion=self.model_scorer.model_version,
            reasons=reasons,
            rulesTriggered=[outcome.rule_name for outcome in rule_outcomes],
            scoredAt=datetime.now(UTC),
        )


def _risk_level(score: float) -> RiskLevel:
    if score >= 85:
        return RiskLevel.CRITICAL
    if score >= 60:
        return RiskLevel.HIGH
    if score >= 30:
        return RiskLevel.MEDIUM
    return RiskLevel.LOW


def _recommended_action(level: RiskLevel) -> RecommendedAction:
    if level == RiskLevel.CRITICAL:
        return RecommendedAction.ESCALATE
    if level in {RiskLevel.HIGH, RiskLevel.MEDIUM}:
        return RecommendedAction.REVIEW
    return RecommendedAction.ALLOW
