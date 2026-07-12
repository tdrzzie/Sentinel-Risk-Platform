from __future__ import annotations

import importlib
from collections.abc import Callable
from typing import Any

MetricFactory = Callable[..., Any]


class _NoopMetric:
    def __init__(self, *_args: Any, **_kwargs: Any) -> None:
        pass

    def labels(self, **_labels: Any) -> _NoopMetric:
        return self

    def inc(self, _amount: float = 1) -> None:
        return None

    def observe(self, _amount: float) -> None:
        return None

    def set(self, _amount: float) -> None:
        return None


def _noop_generate_latest(*_args: Any, **_kwargs: Any) -> bytes:
    return b""


def _noop_start_http_server(_port: int, *_args: Any, **_kwargs: Any) -> None:
    return None


try:
    _prometheus_client: Any = importlib.import_module("prometheus_client")
except ModuleNotFoundError:
    _prometheus_client = None

if _prometheus_client is None:
    CONTENT_TYPE_LATEST = "text/plain; version=0.0.4; charset=utf-8"
    Counter: MetricFactory = _NoopMetric
    Gauge: MetricFactory = _NoopMetric
    Histogram: MetricFactory = _NoopMetric
    generate_latest: Callable[..., bytes] = _noop_generate_latest
    _start_http_server: Callable[..., Any] = _noop_start_http_server
else:
    CONTENT_TYPE_LATEST = str(_prometheus_client.CONTENT_TYPE_LATEST)
    Counter = _prometheus_client.Counter
    Gauge = _prometheus_client.Gauge
    Histogram = _prometheus_client.Histogram
    generate_latest = _prometheus_client.generate_latest
    _start_http_server = _prometheus_client.start_http_server

EVENTS_RECEIVED = Counter("sentinelrisk_events_received_total", "Events received", ["service"])
EVENTS_VALIDATED = Counter("sentinelrisk_events_validated_total", "Events validated", ["service"])
VALIDATION_FAILURES = Counter(
    "sentinelrisk_validation_failures_total", "Validation failures", ["service"]
)
EVENTS_SCORED = Counter("sentinelrisk_events_scored_total", "Events scored", ["service"])
SCORING_FAILURES = Counter("sentinelrisk_scoring_failures_total", "Scoring failures", ["service"])
ALERTS_GENERATED = Counter("sentinelrisk_alerts_generated_total", "Alerts generated", ["service"])
DUPLICATE_EVENTS = Counter("sentinelrisk_duplicate_events_total", "Duplicate events", ["service"])
RETRY_ATTEMPTS = Counter("sentinelrisk_retry_attempts_total", "Retry attempts", ["service"])
RETRY_EVENTS = Counter(
    "sentinelrisk_retry_events_total",
    "Retry lifecycle events",
    ["service", "outcome"],
)
DEAD_LETTER_EVENTS = Counter(
    "sentinelrisk_dead_letter_events_total", "Dead-letter events", ["service"]
)
DEAD_LETTER_REPLAYS = Counter(
    "sentinelrisk_dead_letter_replays_total",
    "Dead-letter replay publish attempts",
    ["outcome"],
)
API_LATENCY = Histogram("sentinelrisk_api_latency_seconds", "API latency", ["method", "path"])
MODEL_INFERENCE_LATENCY = Histogram(
    "sentinelrisk_model_inference_latency_seconds", "Model inference latency", ["service"]
)
END_TO_END_LATENCY = Histogram(
    "sentinelrisk_end_to_end_latency_seconds", "End-to-end processing latency", ["service"]
)
DATABASE_ERRORS = Counter("sentinelrisk_database_errors_total", "Database errors", ["service"])
CURRENT_MODEL_VERSION = Gauge(
    "sentinelrisk_current_model_version",
    "Current model version label encoded as a gauge",
    ["version"],
)


def start_metrics_server(port: int) -> None:
    _start_http_server(port)


__all__ = [
    "ALERTS_GENERATED",
    "API_LATENCY",
    "CONTENT_TYPE_LATEST",
    "CURRENT_MODEL_VERSION",
    "DATABASE_ERRORS",
    "DEAD_LETTER_EVENTS",
    "DEAD_LETTER_REPLAYS",
    "DUPLICATE_EVENTS",
    "END_TO_END_LATENCY",
    "EVENTS_RECEIVED",
    "EVENTS_SCORED",
    "EVENTS_VALIDATED",
    "MODEL_INFERENCE_LATENCY",
    "RETRY_ATTEMPTS",
    "RETRY_EVENTS",
    "SCORING_FAILURES",
    "VALIDATION_FAILURES",
    "generate_latest",
    "start_metrics_server",
]
