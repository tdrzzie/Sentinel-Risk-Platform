from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path

from sentinelrisk.dataset_replayer.replayer import PaySimMapper, replay_csv
from sentinelrisk.shared.kafka import EventPublisher
from sentinelrisk.shared.settings import get_settings


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Replay a PaySim-compatible CSV through Kafka.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path(os.getenv("SENTINELRISK_DATASET_PATH", "/data/transactions.csv")),
    )
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=Path(os.getenv("SENTINELRISK_REPLAY_CHECKPOINT", "/state/checkpoint.json")),
    )
    parser.add_argument("--rate", type=int, default=10)
    parser.add_argument("--max-rows", type=int)
    parser.add_argument("--resume", action="store_true")
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    settings = get_settings()
    publisher = EventPublisher(settings)
    await publisher.start()
    try:
        checkpoint = await replay_csv(
            dataset_path=args.dataset,
            checkpoint_path=args.checkpoint,
            publisher=publisher,
            topic=settings.topics.raw,
            mapper=PaySimMapper(),
            rate=args.rate,
            resume=args.resume,
            max_rows=args.max_rows,
        )
        print(
            f"Replay stopped at row {checkpoint.next_row}; "
            f"published {checkpoint.published_count} total events."
        )
    finally:
        await publisher.stop()


if __name__ == "__main__":
    asyncio.run(main())
