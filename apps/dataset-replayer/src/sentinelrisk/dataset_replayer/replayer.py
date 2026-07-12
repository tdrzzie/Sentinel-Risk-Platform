from __future__ import annotations

import asyncio
import csv
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol
from uuid import NAMESPACE_URL, uuid5

from sentinelrisk.canonical.models import CanonicalTransaction
from sentinelrisk.canonical.serialization import transaction_to_event


class Publisher(Protocol):
    async def publish(
        self, *, topic: str, payload: dict[str, Any], key: str | None = None
    ) -> None: ...


@dataclass(frozen=True)
class ReplayCheckpoint:
    dataset_id: str
    next_row: int
    published_count: int
    updated_at: str


def dataset_id(path: Path) -> str:
    stat = path.stat()
    identity = f"{path.resolve()}:{stat.st_size}:{stat.st_mtime_ns}"
    return uuid5(NAMESPACE_URL, identity).hex


def load_checkpoint(path: Path) -> ReplayCheckpoint | None:
    if not path.exists():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    return ReplayCheckpoint(
        dataset_id=str(payload["datasetId"]),
        next_row=int(payload["nextRow"]),
        published_count=int(payload["publishedCount"]),
        updated_at=str(payload["updatedAt"]),
    )


def save_checkpoint(path: Path, checkpoint: ReplayCheckpoint) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f"{path.suffix}.tmp")
    temporary.write_text(
        json.dumps(
            {
                "datasetId": checkpoint.dataset_id,
                "nextRow": checkpoint.next_row,
                "publishedCount": checkpoint.published_count,
                "updatedAt": checkpoint.updated_at,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


class PaySimMapper:
    def __init__(
        self,
        *,
        source_system: str = "dataset-paysim",
        organization_id: str = "synthetic-dataset",
        base_timestamp: datetime | None = None,
    ) -> None:
        self.source_system = source_system
        self.organization_id = organization_id
        self.base_timestamp = base_timestamp or datetime(2026, 1, 1, tzinfo=UTC)

    def map_row(
        self, row: dict[str, str], row_index: int, dataset_identity: str
    ) -> CanonicalTransaction:
        origin = row.get("nameOrig") or f"dataset-account-{row_index}"
        destination = row.get("nameDest") or None
        step = int(row.get("step") or row_index)
        occurred_at = self.base_timestamp + timedelta(hours=step)
        stable_id = uuid5(NAMESPACE_URL, f"{dataset_identity}:{row_index}").hex[:20]
        metadata: dict[str, Any] = {
            "dataset": "PaySim-compatible",
            "datasetRow": row_index,
            "step": step,
            "isFraudLabel": _boolean_label(row.get("isFraud")),
            "isFlaggedFraudLabel": _boolean_label(row.get("isFlaggedFraud")),
            "oldBalanceOrigin": row.get("oldbalanceOrg"),
            "newBalanceOrigin": row.get("newbalanceOrig"),
            "oldBalanceDestination": row.get("oldbalanceDest"),
            "newBalanceDestination": row.get("newbalanceDest"),
        }
        return CanonicalTransaction(
            schemaVersion="1.0",
            eventId=f"evt_dataset_{stable_id}",
            transactionId=f"txn_dataset_{stable_id}",
            sourceSystem=self.source_system,
            organizationId=self.organization_id,
            accountId=origin,
            beneficiaryId=destination,
            transactionType=(row.get("type") or "TRANSFER").upper(),
            amount=Decimal(row.get("amount") or "0"),
            currency=(row.get("currency") or "USD").upper(),
            channel="DATASET_REPLAY",
            country=(row.get("country") or "ZZ").upper(),
            occurredAt=occurred_at,
            receivedAt=occurred_at,
            metadata={key: value for key, value in metadata.items() if value is not None},
        )


def _boolean_label(value: str | None) -> bool | None:
    if value is None or value == "":
        return None
    return value.strip().lower() in {"1", "true", "yes"}


async def replay_csv(
    *,
    dataset_path: Path,
    checkpoint_path: Path,
    publisher: Publisher,
    topic: str,
    mapper: PaySimMapper,
    rate: int,
    resume: bool,
    max_rows: int | None = None,
    on_publish: Callable[[CanonicalTransaction], None] | None = None,
) -> ReplayCheckpoint:
    if rate <= 0:
        raise ValueError("rate must be greater than zero")
    identity = dataset_id(dataset_path)
    checkpoint = load_checkpoint(checkpoint_path) if resume else None
    if checkpoint is not None and checkpoint.dataset_id != identity:
        raise ValueError("checkpoint belongs to a different dataset version")
    start_row = checkpoint.next_row if checkpoint else 0
    published_count = checkpoint.published_count if checkpoint else 0
    published_this_run = 0

    with dataset_path.open(encoding="utf-8-sig", newline="") as dataset_file:
        reader = csv.DictReader(dataset_file)
        if reader.fieldnames is None:
            raise ValueError("dataset must include a header row")
        for row_index, row in enumerate(reader):
            if row_index < start_row:
                continue
            if max_rows is not None and published_this_run >= max_rows:
                break
            transaction = mapper.map_row(row, row_index, identity)
            await publisher.publish(
                topic=topic,
                payload=transaction_to_event(transaction),
                key=transaction.transactionId,
            )
            published_count += 1
            published_this_run += 1
            checkpoint = ReplayCheckpoint(
                dataset_id=identity,
                next_row=row_index + 1,
                published_count=published_count,
                updated_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            )
            save_checkpoint(checkpoint_path, checkpoint)
            if on_publish is not None:
                on_publish(transaction)
            await asyncio.sleep(1 / rate)

    return checkpoint or ReplayCheckpoint(
        dataset_id=identity,
        next_row=start_row,
        published_count=published_count,
        updated_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    )
