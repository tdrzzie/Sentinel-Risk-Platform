from __future__ import annotations

import importlib
import logging
import sys
from datetime import UTC, datetime
from typing import Any

_JsonFormatter: Any = None
for _json_logger_module_name in ("pythonjsonlogger.json", "pythonjsonlogger.jsonlogger"):
    try:
        _json_logger_module = importlib.import_module(_json_logger_module_name)
    except ModuleNotFoundError:
        continue
    _JsonFormatter = getattr(_json_logger_module, "JsonFormatter", None)
    break

SENSITIVE_KEYS = {"authorization", "x-api-key", "api_key", "password", "token", "access_token"}


class ServiceContextFilter(logging.Filter):
    def __init__(self, service_name: str) -> None:
        super().__init__()
        self.service_name = service_name

    def filter(self, record: logging.LogRecord) -> bool:
        if not getattr(record, "service_name", None):
            record.service_name = self.service_name
        if not getattr(record, "correlation_id", None):
            record.correlation_id = "-"
        record.timestamp = datetime.now(UTC).isoformat()
        return True


def configure_logging(service_name: str, level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(ServiceContextFilter(service_name))
    if _JsonFormatter is not None:
        formatter: logging.Formatter = _JsonFormatter(
            "%(timestamp)s %(levelname)s %(name)s %(message)s %(service_name)s %(correlation_id)s"
        )
    else:
        formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    handler.setFormatter(formatter)
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())
    logging.LoggerAdapter(logging.getLogger(service_name), {"service_name": service_name})


def redact_mapping(values: dict[str, Any]) -> dict[str, Any]:
    redacted: dict[str, Any] = {}
    for key, value in values.items():
        if key.lower() in SENSITIVE_KEYS:
            redacted[key] = "***REDACTED***"
        elif isinstance(value, dict):
            redacted[key] = redact_mapping(value)
        else:
            redacted[key] = value
    return redacted


def logger_for(service_name: str) -> logging.LoggerAdapter[Any]:
    return logging.LoggerAdapter(
        logging.getLogger(service_name),
        {"service_name": service_name, "correlation_id": "-"},
    )
