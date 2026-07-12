from __future__ import annotations

import json
from typing import Any

from sentinelrisk.canonical.models import CanonicalTransaction


def parse_transaction(payload: bytes | str | dict[str, Any]) -> CanonicalTransaction:
    if isinstance(payload, bytes):
        raw = json.loads(payload.decode("utf-8"))
    elif isinstance(payload, str):
        raw = json.loads(payload)
    else:
        raw = payload
    return CanonicalTransaction.model_validate(raw)


def transaction_to_event(transaction: CanonicalTransaction) -> dict[str, Any]:
    return transaction.model_dump(mode="json", by_alias=True, exclude_none=True)
