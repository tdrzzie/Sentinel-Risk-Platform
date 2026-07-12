from __future__ import annotations

from sentinelrisk.risk.engine import RiskEngine
from sentinelrisk.simulator.generator import Scenario, generate_transaction


def test_risk_engine_returns_reason_codes_for_high_risk_scenario() -> None:
    transaction = generate_transaction(Scenario.BALANCE_ANOMALY)
    transaction.metadata["isNewDevice"] = True
    transaction.metadata["transactionsLastMinute"] = 12

    result = RiskEngine().score(transaction)

    assert result.riskScore > 0
    assert result.recommendedAction in {"REVIEW", "ESCALATE"}
    assert "ACCOUNT_BALANCE_ANOMALY" in result.rulesTriggered
    assert {reason.code for reason in result.reasons} >= {"ACCOUNT_BALANCE_ANOMALY", "NEW_DEVICE"}
