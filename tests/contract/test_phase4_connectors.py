from sentinelrisk.connectors import (
    AwsEventBridgeTransactionAdapter,
    CloudEventsTransactionAdapter,
    FineractTransactionAdapter,
)

TRANSACTION_DATA = {
    "transactionId": "txn-cloud-1",
    "organizationId": "org-1",
    "accountId": "account-1",
    "amount": "75.25",
    "currency": "USD",
    "country": "ZW",
    "transactionType": "TRANSFER",
}


def test_fineract_adapter_maps_transaction_and_day_precision() -> None:
    transaction = FineractTransactionAdapter().to_canonical(
        {
            "version": "1",
            "event_id": "evt-fineract-1",
            "tenant_id": "tenant-default",
            "client_id": "client-1",
            "account_id": "savings-1",
            "country": "KE",
            "transaction": {
                "id": 451,
                "amount": 125.5,
                "date": [2026, 7, 12],
                "currency": {"code": "KES"},
                "transactionType": {"value": "Deposit"},
            },
        }
    )

    assert transaction.sourceSystem == "apache-fineract"
    assert transaction.transactionId == "451"
    assert transaction.amount_minor_units == 12550
    assert transaction.occurredAt.isoformat() == "2026-07-12T00:00:00+00:00"
    assert transaction.metadata["datePrecision"] == "DAY"


def test_cloudevents_adapter_maps_structured_event() -> None:
    transaction = CloudEventsTransactionAdapter().to_canonical(
        {
            "specversion": "1.0",
            "id": "evt-cloud-1",
            "source": "/payments/demo",
            "type": "com.example.payment.created",
            "time": "2026-07-12T12:00:00Z",
            "data": TRANSACTION_DATA,
        }
    )

    assert transaction.sourceSystem == "cloudevents"
    assert transaction.transactionId == "txn-cloud-1"
    assert transaction.metadata["cloudEventType"] == "com.example.payment.created"


def test_eventbridge_adapter_maps_detail_envelope() -> None:
    transaction = AwsEventBridgeTransactionAdapter().to_canonical(
        {
            "version": "0",
            "id": "evt-aws-1",
            "source": "com.example.payments",
            "detail-type": "Payment Created",
            "region": "af-south-1",
            "time": "2026-07-12T12:00:00Z",
            "detail": TRANSACTION_DATA,
        }
    )

    assert transaction.sourceSystem == "aws-eventbridge"
    assert transaction.metadata["eventBridgeRegion"] == "af-south-1"
    assert transaction.metadata["idempotencyKey"] == "eventbridge:evt-aws-1"
