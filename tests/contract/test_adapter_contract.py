from __future__ import annotations

from connectors.examples.simple_json_adapter import SimpleJsonAdapter

from sentinelrisk.canonical.models import CanonicalTransaction


def test_example_adapter_outputs_canonical_transaction() -> None:
    adapter = SimpleJsonAdapter()
    transaction = adapter.to_canonical(
        {
            "event_id": "evt_contract_1",
            "transaction_id": "txn_contract_1",
            "account_id": "acc_1",
            "amount": "25.00",
            "occurred_at": "2026-07-12T08:30:00Z",
        }
    )

    assert isinstance(transaction, CanonicalTransaction)
    assert transaction.sourceSystem == "example-json-system"
    assert transaction.amount_minor_units == 2500
