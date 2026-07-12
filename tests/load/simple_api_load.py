from __future__ import annotations

import time

import httpx

from sentinelrisk.canonical.serialization import transaction_to_event
from sentinelrisk.simulator.generator import generate_transaction


def main() -> None:
    base_url = "http://localhost:8000"
    headers = {"X-API-Key": "demo-integration-key"}
    count = 100
    start = time.perf_counter()
    with httpx.Client(timeout=10) as client:
        for _ in range(count):
            transaction = generate_transaction()
            response = client.post(
                f"{base_url}/api/v1/transactions",
                json=transaction_to_event(transaction),
                headers=headers,
            )
            response.raise_for_status()
    elapsed = time.perf_counter() - start
    print(
        {
            "requests": count,
            "elapsed_seconds": round(elapsed, 3),
            "requests_per_second": count / elapsed,
        }
    )


if __name__ == "__main__":
    main()
