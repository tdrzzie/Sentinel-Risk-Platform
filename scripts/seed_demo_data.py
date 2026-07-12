from __future__ import annotations

from sentinelrisk.shared.database import init_database, make_engine, make_session_factory
from sentinelrisk.shared.processing import TransactionProcessor
from sentinelrisk.shared.settings import get_settings
from sentinelrisk.simulator.generator import Scenario, generate_transaction


def main() -> None:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    init_database(engine)
    session_factory = make_session_factory(engine)
    processor = TransactionProcessor()
    scenarios = [
        Scenario.NORMAL,
        Scenario.HIGH_AMOUNT,
        Scenario.NEW_DEVICE,
        Scenario.CROSS_BORDER,
        Scenario.MULTIPLE_BENEFICIARIES,
        Scenario.FAILED_ATTEMPTS,
        Scenario.BALANCE_ANOMALY,
    ]
    with session_factory() as session:
        for scenario in scenarios:
            transaction = generate_transaction(scenario)
            processor.process(
                session,
                transaction=transaction,
                source_adapter="seed-script",
                correlation_id=f"seed-{transaction.eventId}",
                service_name="seed",
            )
    print(f"Seeded {len(scenarios)} synthetic demo transactions.")


if __name__ == "__main__":
    main()
