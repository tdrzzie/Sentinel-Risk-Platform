from __future__ import annotations

import argparse
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from sentinelrisk.canonical.serialization import transaction_to_event
from sentinelrisk.simulator.generator import generate_transaction


@dataclass(frozen=True)
class LoadResult:
    requests: int
    concurrency: int
    successes: int
    failures: int
    elapsed_seconds: float
    requests_per_second: float
    latency_ms_p50: float
    latency_ms_p95: float
    latency_ms_p99: float


def percentile(values: list[float], percentile_value: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * percentile_value)))
    return ordered[index]


def run_load_test(
    *, base_url: str, api_key: str, count: int, concurrency: int, timeout: float
) -> LoadResult:
    started = time.perf_counter()
    with httpx.Client(
        base_url=base_url,
        headers={"X-API-Key": api_key},
        timeout=timeout,
        limits=httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency),
    ) as client:

        def send_one(_: int) -> tuple[bool, float]:
            transaction = generate_transaction()
            request_started = time.perf_counter()
            try:
                response = client.post(
                    "/api/v1/transactions", json=transaction_to_event(transaction)
                )
                return response.is_success, (time.perf_counter() - request_started) * 1000
            except httpx.HTTPError:
                return False, (time.perf_counter() - request_started) * 1000

        with ThreadPoolExecutor(max_workers=concurrency) as executor:
            samples = [
                future.result()
                for future in as_completed(executor.submit(send_one, i) for i in range(count))
            ]
    elapsed = time.perf_counter() - started
    latencies = [latency for _, latency in samples]
    successes = sum(success for success, _ in samples)
    return LoadResult(
        requests=count,
        concurrency=concurrency,
        successes=successes,
        failures=count - successes,
        elapsed_seconds=round(elapsed, 3),
        requests_per_second=round(count / elapsed, 2),
        latency_ms_p50=round(statistics.median(latencies), 2),
        latency_ms_p95=round(percentile(latencies, 0.95), 2),
        latency_ms_p99=round(percentile(latencies, 0.99), 2),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a bounded SentinelRisk API load test")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--api-key", default="demo-integration-key")
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--timeout", type=float, default=15)
    parser.add_argument("--output", type=Path, default=Path("artifacts/load-test-report.json"))
    args = parser.parse_args()
    if args.requests < 1 or args.concurrency < 1:
        parser.error("requests and concurrency must be positive")

    result = run_load_test(
        base_url=args.base_url.rstrip("/"),
        api_key=args.api_key,
        count=args.requests,
        concurrency=min(args.concurrency, args.requests),
        timeout=args.timeout,
    )
    report: dict[str, Any] = {
        "measuredAt": datetime.now(UTC).isoformat(),
        "environment": "local Docker Compose; synthetic transactions; REST scoring path",
        **asdict(result),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if result.failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
