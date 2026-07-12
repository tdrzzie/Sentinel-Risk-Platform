from __future__ import annotations

import importlib
import logging
import sys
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


def configure_logging(service_name: str, level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    if _JsonFormatter is not None:
        formatter: logging.Formatter = _JsonFormatter(
            "%(asctime)s %(levelname)s %(name)s %(message)s %(service_name)s %(correlation_id)s"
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
