from __future__ import annotations

import json
import os
from dataclasses import dataclass


def _csv_env(name: str, default: str = "") -> list[str]:
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


def _json_string_mapping_env(name: str) -> dict[str, str]:
    raw = os.getenv(name, "{}")
    parsed = json.loads(raw)
    if not isinstance(parsed, dict) or not all(
        isinstance(key, str) and isinstance(value, str) for key, value in parsed.items()
    ):
        raise ValueError(f"{name} must be a JSON object with string values")
    return parsed


@dataclass(frozen=True)
class KafkaTopics:
    raw: str = "sentinelrisk.transactions.raw"
    validated: str = "sentinelrisk.transactions.validated"
    scored: str = "sentinelrisk.transactions.scored"
    alerts: str = "sentinelrisk.alerts"
    retry: str = "sentinelrisk.transactions.retry"
    dlq: str = "sentinelrisk.transactions.dlq"


@dataclass(frozen=True)
class Settings:
    environment: str
    database_url: str
    kafka_bootstrap_servers: str
    api_base_url: str
    allowed_origins: list[str]
    integration_api_keys: list[str]
    admin_api_keys: list[str]
    log_level: str
    rest_publish_raw: bool
    model_artifact_path: str | None
    model_manifest_path: str | None
    active_model_manifest_path: str | None
    mlflow_tracking_uri: str
    mlflow_model_name: str
    promoted_model_dir: str
    minimum_pr_auc: float
    retry_max_attempts: int
    retry_base_delay_seconds: float
    retry_max_delay_seconds: float
    webhook_secrets: dict[str, str]
    webhook_tolerance_seconds: int
    topics: KafkaTopics

    @classmethod
    def from_env(cls) -> Settings:
        topics = KafkaTopics(
            raw=os.getenv("SENTINELRISK_TOPIC_RAW", KafkaTopics.raw),
            validated=os.getenv("SENTINELRISK_TOPIC_VALIDATED", KafkaTopics.validated),
            scored=os.getenv("SENTINELRISK_TOPIC_SCORED", KafkaTopics.scored),
            alerts=os.getenv("SENTINELRISK_TOPIC_ALERTS", KafkaTopics.alerts),
            retry=os.getenv("SENTINELRISK_TOPIC_RETRY", KafkaTopics.retry),
            dlq=os.getenv("SENTINELRISK_TOPIC_DLQ", KafkaTopics.dlq),
        )
        return cls(
            environment=os.getenv("SENTINELRISK_ENV", "local"),
            database_url=os.getenv("SENTINELRISK_DATABASE_URL", "sqlite:///./sentinelrisk.db"),
            kafka_bootstrap_servers=os.getenv(
                "SENTINELRISK_KAFKA_BOOTSTRAP_SERVERS", "localhost:19092"
            ),
            api_base_url=os.getenv("SENTINELRISK_API_BASE_URL", "http://localhost:8000"),
            allowed_origins=_csv_env("SENTINELRISK_ALLOWED_ORIGINS", "http://localhost:5173"),
            integration_api_keys=_csv_env("SENTINELRISK_INTEGRATION_API_KEYS"),
            admin_api_keys=_csv_env("SENTINELRISK_ADMIN_API_KEYS"),
            log_level=os.getenv("SENTINELRISK_LOG_LEVEL", "INFO"),
            rest_publish_raw=os.getenv("SENTINELRISK_REST_PUBLISH_RAW", "false").lower()
            in {"1", "true", "yes"},
            model_artifact_path=os.getenv("SENTINELRISK_MODEL_ARTIFACT_PATH") or None,
            model_manifest_path=os.getenv("SENTINELRISK_MODEL_MANIFEST_PATH") or None,
            active_model_manifest_path=os.getenv("SENTINELRISK_ACTIVE_MODEL_MANIFEST_PATH") or None,
            mlflow_tracking_uri=os.getenv(
                "SENTINELRISK_MLFLOW_TRACKING_URI", "http://localhost:5000"
            ),
            mlflow_model_name=os.getenv(
                "SENTINELRISK_MLFLOW_MODEL_NAME", "sentinelrisk-transaction-risk"
            ),
            promoted_model_dir=os.getenv("SENTINELRISK_PROMOTED_MODEL_DIR", "ml/models/active"),
            minimum_pr_auc=float(os.getenv("SENTINELRISK_MINIMUM_PR_AUC", "0.10")),
            retry_max_attempts=int(os.getenv("SENTINELRISK_RETRY_MAX_ATTEMPTS", "3")),
            retry_base_delay_seconds=float(os.getenv("SENTINELRISK_RETRY_BASE_DELAY_SECONDS", "1")),
            retry_max_delay_seconds=float(os.getenv("SENTINELRISK_RETRY_MAX_DELAY_SECONDS", "30")),
            webhook_secrets=_json_string_mapping_env("SENTINELRISK_WEBHOOK_SECRETS_JSON"),
            webhook_tolerance_seconds=int(
                os.getenv("SENTINELRISK_WEBHOOK_TOLERANCE_SECONDS", "300")
            ),
            topics=topics,
        )


def get_settings() -> Settings:
    return Settings.from_env()
