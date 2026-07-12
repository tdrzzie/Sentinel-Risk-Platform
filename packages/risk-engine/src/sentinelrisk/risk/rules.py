from __future__ import annotations

from dataclasses import dataclass

from sentinelrisk.canonical.risk import RiskReason
from sentinelrisk.risk.features import RiskFeatures


@dataclass(frozen=True)
class RuleConfig:
    version: str = "1.0"
    high_amount_minor_units: int = 100_000
    high_amount_ratio: float = 4.0
    velocity_threshold: int = 8
    beneficiary_threshold: int = 4
    failed_attempt_threshold: int = 3
    balance_gap_minor_units: int = 1
    enabled_rules: frozenset[str] = frozenset(
        {
            "HIGH_AMOUNT",
            "VELOCITY_THRESHOLD",
            "NEW_DEVICE",
            "UNUSUAL_LOCATION",
            "UNUSUAL_TIME",
            "NEW_BENEFICIARY",
            "MULTIPLE_BENEFICIARIES",
            "FAILED_ATTEMPT_THRESHOLD",
            "SUDDEN_CURRENCY_CHANGE",
            "CROSS_BORDER",
            "DUPLICATE_TRANSACTION",
            "ACCOUNT_BALANCE_ANOMALY",
        }
    )


DEFAULT_RULE_CONFIG = RuleConfig()


@dataclass(frozen=True)
class RuleOutcome:
    rule_name: str
    reason: RiskReason


def _enabled(config: RuleConfig, rule_name: str) -> bool:
    return rule_name in config.enabled_rules


def evaluate_rules(
    features: RiskFeatures, config: RuleConfig = DEFAULT_RULE_CONFIG
) -> list[RuleOutcome]:
    outcomes: list[RuleOutcome] = []

    if _enabled(config, "HIGH_AMOUNT") and (
        features.amount_minor_units >= config.high_amount_minor_units
        or features.amount_to_average_ratio >= config.high_amount_ratio
    ):
        outcomes.append(
            RuleOutcome(
                "HIGH_AMOUNT",
                RiskReason(
                    code="UNUSUAL_AMOUNT",
                    description=(
                        "The amount is significantly higher than configured or recent-account "
                        "thresholds."
                    ),
                    contribution=0.24,
                ),
            )
        )

    if (
        _enabled(config, "VELOCITY_THRESHOLD")
        and features.transactions_last_minute >= config.velocity_threshold
    ):
        outcomes.append(
            RuleOutcome(
                "VELOCITY_THRESHOLD",
                RiskReason(
                    code="RAPID_TRANSACTION_BURST",
                    description="The account has a high number of recent transactions.",
                    contribution=0.18,
                ),
            )
        )

    if _enabled(config, "NEW_DEVICE") and features.is_new_device:
        outcomes.append(
            RuleOutcome(
                "NEW_DEVICE",
                RiskReason(
                    code="NEW_DEVICE",
                    description=(
                        "The transaction originated from a device not previously associated "
                        "with the account."
                    ),
                    contribution=0.20,
                ),
            )
        )

    if _enabled(config, "UNUSUAL_LOCATION") and features.unusual_location:
        outcomes.append(
            RuleOutcome(
                "UNUSUAL_LOCATION",
                RiskReason(
                    code="UNUSUAL_LOCATION",
                    description=(
                        "The transaction location differs from the account's usual pattern."
                    ),
                    contribution=0.16,
                ),
            )
        )

    if _enabled(config, "UNUSUAL_TIME") and features.hour_utc in {0, 1, 2, 3, 4}:
        outcomes.append(
            RuleOutcome(
                "UNUSUAL_TIME",
                RiskReason(
                    code="UNUSUAL_TIME",
                    description="The transaction occurred during an unusual UTC hour window.",
                    contribution=0.08,
                ),
            )
        )

    if _enabled(config, "NEW_BENEFICIARY") and features.beneficiaries_last_hour == 1:
        outcomes.append(
            RuleOutcome(
                "NEW_BENEFICIARY",
                RiskReason(
                    code="NEW_BENEFICIARY",
                    description="The beneficiary appears to be new for the account.",
                    contribution=0.10,
                ),
            )
        )

    if (
        _enabled(config, "MULTIPLE_BENEFICIARIES")
        and features.beneficiaries_last_hour >= config.beneficiary_threshold
    ):
        outcomes.append(
            RuleOutcome(
                "MULTIPLE_BENEFICIARIES",
                RiskReason(
                    code="MULTIPLE_BENEFICIARIES",
                    description=(
                        "The account has interacted with multiple beneficiaries in a short period."
                    ),
                    contribution=0.14,
                ),
            )
        )

    if (
        _enabled(config, "FAILED_ATTEMPT_THRESHOLD")
        and features.failed_attempts_last_hour >= config.failed_attempt_threshold
    ):
        outcomes.append(
            RuleOutcome(
                "FAILED_ATTEMPT_THRESHOLD",
                RiskReason(
                    code="FAILED_ATTEMPT_THRESHOLD",
                    description="Recent failed attempts exceed the configured threshold.",
                    contribution=0.15,
                ),
            )
        )

    if (
        _enabled(config, "SUDDEN_CURRENCY_CHANGE")
        and features.previous_currency is not None
        and features.previous_currency != features.currency
    ):
        outcomes.append(
            RuleOutcome(
                "SUDDEN_CURRENCY_CHANGE",
                RiskReason(
                    code="SUDDEN_CURRENCY_CHANGE",
                    description=(
                        "The transaction currency differs from the account's recent currency."
                    ),
                    contribution=0.12,
                ),
            )
        )

    if _enabled(config, "CROSS_BORDER") and features.is_cross_border:
        outcomes.append(
            RuleOutcome(
                "CROSS_BORDER",
                RiskReason(
                    code="CROSS_BORDER_TRANSACTION",
                    description="The transaction appears to cross country boundaries.",
                    contribution=0.14,
                ),
            )
        )

    if _enabled(config, "DUPLICATE_TRANSACTION") and features.duplicate_indicator:
        outcomes.append(
            RuleOutcome(
                "DUPLICATE_TRANSACTION",
                RiskReason(
                    code="DUPLICATE_TRANSACTION",
                    description="The event is marked as a duplicate transaction request.",
                    contribution=0.18,
                ),
            )
        )

    if (
        _enabled(config, "ACCOUNT_BALANCE_ANOMALY")
        and features.available_balance_minor_units is not None
        and features.expected_balance_after_minor_units is not None
    ):
        actual_after = features.available_balance_minor_units - features.amount_minor_units
        gap = abs(actual_after - features.expected_balance_after_minor_units)
        if gap >= config.balance_gap_minor_units:
            outcomes.append(
                RuleOutcome(
                    "ACCOUNT_BALANCE_ANOMALY",
                    RiskReason(
                        code="ACCOUNT_BALANCE_ANOMALY",
                        description=(
                            "The event metadata indicates an account-balance inconsistency."
                        ),
                        contribution=0.20,
                    ),
                )
            )

    return outcomes
