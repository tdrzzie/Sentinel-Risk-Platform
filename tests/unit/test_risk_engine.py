from __future__ import annotations

from dataclasses import dataclass

import pytest

from sentinelrisk.canonical.risk import RecommendedAction, RiskLevel, RiskReason
from sentinelrisk.risk.engine import RiskEngine, _recommended_action, _risk_level
from sentinelrisk.risk.features import RiskFeatures, build_features
from sentinelrisk.simulator.generator import Scenario, generate_transaction


@dataclass
class FixedScorer:
    score_value: float
    model_version: str = "test-model:1"

    def score(self, _features: RiskFeatures) -> float:
        return self.score_value

    def explain(self, _features: RiskFeatures) -> list[RiskReason]:
        return []


def test_risk_engine_returns_reason_codes_for_high_risk_scenario() -> None:
    transaction = generate_transaction(Scenario.BALANCE_ANOMALY)
    transaction.metadata["isNewDevice"] = True
    transaction.metadata["transactionsLastMinute"] = 12

    result = RiskEngine().score(transaction)

    assert result.riskScore > 0
    assert result.recommendedAction in {"REVIEW", "ESCALATE"}
    assert "ACCOUNT_BALANCE_ANOMALY" in result.rulesTriggered
    assert {reason.code for reason in result.reasons} >= {"ACCOUNT_BALANCE_ANOMALY", "NEW_DEVICE"}


@pytest.mark.parametrize(
    ("scenario", "expected_rule"),
    [
        (Scenario.HIGH_AMOUNT, "HIGH_AMOUNT"),
        (Scenario.RAPID_BURST, "VELOCITY_THRESHOLD"),
        (Scenario.NEW_DEVICE, "NEW_DEVICE"),
        (Scenario.UNUSUAL_LOCATION, "UNUSUAL_LOCATION"),
        (Scenario.UNUSUAL_HOUR, "UNUSUAL_TIME"),
        (Scenario.MULTIPLE_BENEFICIARIES, "MULTIPLE_BENEFICIARIES"),
        (Scenario.FAILED_ATTEMPTS, "FAILED_ATTEMPT_THRESHOLD"),
        (Scenario.CURRENCY_CHANGE, "SUDDEN_CURRENCY_CHANGE"),
        (Scenario.CROSS_BORDER, "CROSS_BORDER"),
        (Scenario.DUPLICATE, "DUPLICATE_TRANSACTION"),
        (Scenario.BALANCE_ANOMALY, "ACCOUNT_BALANCE_ANOMALY"),
    ],
)
def test_each_synthetic_scenario_triggers_expected_rule(
    scenario: Scenario, expected_rule: str
) -> None:
    result = RiskEngine(model_scorer=FixedScorer(0)).score(generate_transaction(scenario))
    assert expected_rule in result.rulesTriggered


@pytest.mark.parametrize(
    ("score", "level", "action"),
    [
        (0, RiskLevel.LOW, RecommendedAction.ALLOW),
        (29.99, RiskLevel.LOW, RecommendedAction.ALLOW),
        (30, RiskLevel.MEDIUM, RecommendedAction.REVIEW),
        (60, RiskLevel.HIGH, RecommendedAction.REVIEW),
        (85, RiskLevel.CRITICAL, RecommendedAction.ESCALATE),
    ],
)
def test_risk_level_and_action_thresholds(
    score: float, level: RiskLevel, action: RecommendedAction
) -> None:
    assert _risk_level(score) == level
    assert _recommended_action(level) == action


def test_feature_calculation_uses_minor_units_and_metadata() -> None:
    transaction = generate_transaction(Scenario.RAPID_BURST)
    transaction.metadata["accountRecentAverageMinorUnits"] = 100
    features = build_features(transaction)
    assert features.amount_minor_units == transaction.amount_minor_units
    assert features.amount_to_average_ratio == transaction.amount_minor_units / 100
    assert features.transactions_last_minute >= 9


def test_maximal_rule_signal_is_not_diluted_by_low_model_score() -> None:
    transaction = generate_transaction(Scenario.BALANCE_ANOMALY)
    transaction.metadata.update(
        {
            "isNewDevice": True,
            "transactionsLastMinute": 20,
            "beneficiariesLastHour": 7,
            "failedAttemptsLastHour": 5,
            "previousCurrency": "EUR",
            "isCrossBorder": True,
            "isUnusualLocation": True,
            "isDuplicateRequest": True,
        }
    )
    result = RiskEngine(model_scorer=FixedScorer(0)).score(transaction)
    assert result.riskScore == 100
    assert result.riskLevel == RiskLevel.CRITICAL
