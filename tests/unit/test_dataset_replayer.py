from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from sentinelrisk.dataset_replayer.replayer import (
    PaySimMapper,
    load_checkpoint,
    replay_csv,
)


class RecordingPublisher:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    async def publish(self, *, topic: str, payload: dict[str, Any], key: str | None = None) -> None:
        self.events.append({"topic": topic, "payload": payload, "key": key})


def _write_dataset(path: Path) -> None:
    path.write_text(
        "step,type,amount,nameOrig,oldbalanceOrg,newbalanceOrig,nameDest,"
        "oldbalanceDest,newbalanceDest,isFraud,isFlaggedFraud\n"
        "1,TRANSFER,100.50,C1,500,399.5,M1,0,100.5,0,0\n"
        "2,CASH_OUT,900.00,C2,900,0,M2,20,920,1,0\n"
        "3,PAYMENT,25.00,C3,100,75,M3,0,25,0,0\n",
        encoding="utf-8",
    )


@pytest.mark.asyncio
async def test_replayer_checkpoints_and_resumes_without_duplicates(tmp_path: Path) -> None:
    dataset = tmp_path / "paysim.csv"
    checkpoint_path = tmp_path / "checkpoint.json"
    _write_dataset(dataset)
    publisher = RecordingPublisher()

    first = await replay_csv(
        dataset_path=dataset,
        checkpoint_path=checkpoint_path,
        publisher=publisher,
        topic="transactions.raw",
        mapper=PaySimMapper(),
        rate=10_000,
        resume=False,
        max_rows=2,
    )
    assert first.next_row == 2
    assert first.published_count == 2
    assert publisher.events[1]["payload"]["metadata"]["isFraudLabel"] is True

    second = await replay_csv(
        dataset_path=dataset,
        checkpoint_path=checkpoint_path,
        publisher=publisher,
        topic="transactions.raw",
        mapper=PaySimMapper(),
        rate=10_000,
        resume=True,
    )
    assert second.next_row == 3
    assert second.published_count == 3
    assert len(publisher.events) == 3
    assert len({event["key"] for event in publisher.events}) == 3
    assert load_checkpoint(checkpoint_path) == second


@pytest.mark.asyncio
async def test_replayer_rejects_checkpoint_for_changed_dataset(tmp_path: Path) -> None:
    dataset = tmp_path / "paysim.csv"
    checkpoint_path = tmp_path / "checkpoint.json"
    _write_dataset(dataset)
    publisher = RecordingPublisher()
    await replay_csv(
        dataset_path=dataset,
        checkpoint_path=checkpoint_path,
        publisher=publisher,
        topic="transactions.raw",
        mapper=PaySimMapper(),
        rate=10_000,
        resume=False,
        max_rows=1,
    )
    dataset.write_text(dataset.read_text(encoding="utf-8") + "4,PAYMENT,1,C4,1,0,M4,0,1,0,0\n")

    with pytest.raises(ValueError, match="different dataset version"):
        await replay_csv(
            dataset_path=dataset,
            checkpoint_path=checkpoint_path,
            publisher=publisher,
            topic="transactions.raw",
            mapper=PaySimMapper(),
            rate=10_000,
            resume=True,
        )
