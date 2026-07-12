from __future__ import annotations

import json
from collections import defaultdict, deque
from collections.abc import AsyncIterator, Awaitable, Callable, Generator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Annotated, Any
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from sentinelrisk.canonical.models import CanonicalBatch, CanonicalTransaction
from sentinelrisk.canonical.risk import AlertStatus
from sentinelrisk.canonical.serialization import transaction_to_event
from sentinelrisk.connectors import (
    AdapterRegistry,
    AwsEventBridgeTransactionAdapter,
    CloudEventsTransactionAdapter,
    ConnectorError,
    FineractTransactionAdapter,
    WebhookSignatureError,
    verify_webhook,
)
from sentinelrisk.connectors.examples import ExamplePaymentAdapter
from sentinelrisk.risk.engine import RiskEngine
from sentinelrisk.risk.ml_model import load_model_scorer
from sentinelrisk.shared.database import (
    AlertRecord,
    AuditEventRecord,
    DeadLetterEventRecord,
    ModelVersionRecord,
    ProcessingAttemptRecord,
    TransactionRecord,
    alert_to_dict,
    get_transaction_record,
    init_database,
    list_alert_records,
    list_transaction_records,
    make_engine,
    make_session_factory,
    risk_result_from_record,
    transaction_detail,
    transaction_summary,
)
from sentinelrisk.shared.kafka import publish_event
from sentinelrisk.shared.logging import configure_logging, logger_for
from sentinelrisk.shared.metrics import (
    API_LATENCY,
    CONTENT_TYPE_LATEST,
    DEAD_LETTER_REPLAYS,
    EVENTS_RECEIVED,
    generate_latest,
)
from sentinelrisk.shared.model_registry import (
    ModelRegistryError,
    activate_candidate,
    validate_candidate,
)
from sentinelrisk.shared.processing import TransactionProcessor
from sentinelrisk.shared.settings import get_settings

settings = get_settings()
configure_logging("api", settings.log_level)
logger = logger_for("api")
engine = make_engine(settings.database_url)
SessionLocal = make_session_factory(engine)
processor = TransactionProcessor(
    RiskEngine(
        model_scorer=load_model_scorer(
            settings.model_artifact_path, settings.active_model_manifest_path
        )
    )
)
adapter_registry = AdapterRegistry()
adapter_registry.register("example-payments", ExamplePaymentAdapter())
adapter_registry.register("fineract", FineractTransactionAdapter())
adapter_registry.register("cloudevents", CloudEventsTransactionAdapter())
adapter_registry.register("aws-eventbridge", AwsEventBridgeTransactionAdapter())


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_database(engine)
    yield


app = FastAPI(
    title="SentinelRisk API",
    description=(
        "A production-style real-time transaction risk platform built with synthetic "
        "financial data and extensible integration adapters."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_rate_buckets: dict[str, deque[datetime]] = defaultdict(deque)


class ErrorResponse(BaseModel):
    errorCode: str
    message: str
    correlationId: str
    timestamp: str
    validationDetails: Any | None = None


class IngestResponse(BaseModel):
    transactionId: str
    duplicate: bool
    risk: dict[str, Any]


class BatchIngestResponse(BaseModel):
    accepted: int
    results: list[IngestResponse]


class AlertPatch(BaseModel):
    status: AlertStatus | None = None
    assignedTo: str | None = Field(default=None, max_length=128)


def _correlation_id(request: Request) -> str:
    value = getattr(request.state, "correlation_id", None)
    return str(value or uuid4())


def _error(
    *,
    request: Request,
    status_code: int,
    error_code: str,
    message: str,
    validation_details: Any | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=ErrorResponse(
            errorCode=error_code,
            message=message,
            correlationId=_correlation_id(request),
            timestamp=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            validationDetails=jsonable_encoder(validation_details),
        ).model_dump(),
    )


@app.middleware("http")
async def request_context_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request.state.correlation_id = request.headers.get("X-Correlation-ID", str(uuid4()))
    request.state.started_at = datetime.now(UTC)
    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > 1_000_000:
        return _error(
            request=request,
            status_code=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
            error_code="REQUEST_TOO_LARGE",
            message="Request body exceeds the configured 1 MB limit.",
        )

    client_key = request.client.host if request.client else "unknown"
    now = datetime.now(UTC)
    bucket = _rate_buckets[client_key]
    while bucket and bucket[0] < now - timedelta(minutes=1):
        bucket.popleft()
    if request.url.path.startswith("/api/v1/") and len(bucket) >= 600:
        return _error(
            request=request,
            status_code=HTTPStatus.TOO_MANY_REQUESTS,
            error_code="RATE_LIMIT_EXCEEDED",
            message="Rate limit exceeded for this client.",
        )
    bucket.append(now)

    start = datetime.now(UTC)
    response = await call_next(request)
    elapsed = (datetime.now(UTC) - start).total_seconds()
    API_LATENCY.labels(method=request.method, path=request.url.path).observe(elapsed)
    response.headers["X-Correlation-ID"] = request.state.correlation_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    return _error(
        request=request,
        status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        error_code="VALIDATION_ERROR",
        message="Request validation failed.",
        validation_details=exc.errors(),
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    return _error(
        request=request,
        status_code=exc.status_code,
        error_code=str(exc.detail).upper().replace(" ", "_"),
        message=str(exc.detail),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "unhandled API error",
        extra={"correlation_id": _correlation_id(request), "error_type": type(exc).__name__},
    )
    return _error(
        request=request,
        status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
        error_code="INTERNAL_SERVER_ERROR",
        message="An unexpected error occurred.",
    )


def get_session() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]


def require_integration_key(x_api_key: str | None = Header(default=None)) -> None:
    if settings.integration_api_keys and x_api_key not in settings.integration_api_keys:
        raise HTTPException(
            status_code=HTTPStatus.UNAUTHORIZED, detail="Invalid integration API key"
        )


def require_admin_key(x_api_key: str | None = Header(default=None)) -> None:
    if settings.admin_api_keys and x_api_key not in settings.admin_api_keys:
        raise HTTPException(
            status_code=HTTPStatus.FORBIDDEN, detail="Administrative API key required"
        )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "sentinelrisk-api"}


@app.get("/ready")
def ready(session: SessionDep) -> dict[str, str]:
    session.execute(text("select 1"))
    return {"status": "ready"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post(
    "/api/v1/transactions",
    response_model=IngestResponse,
    dependencies=[Depends(require_integration_key)],
)
async def ingest_transaction(
    transaction: CanonicalTransaction,
    request: Request,
    session: SessionDep,
    idempotency_key: IdempotencyKeyHeader = None,
) -> IngestResponse:
    EVENTS_RECEIVED.labels(service="api").inc()
    result = processor.process(
        session,
        transaction=transaction,
        source_adapter="rest-api",
        correlation_id=_correlation_id(request),
        idempotency_key=idempotency_key,
        service_name="api",
    )
    if settings.rest_publish_raw:
        await publish_event(
            settings=settings,
            topic=settings.topics.raw,
            payload=transaction_to_event(transaction),
            key=transaction.transactionId,
        )
    return IngestResponse(
        transactionId=transaction.transactionId,
        duplicate=result.duplicate,
        risk=result.decision.risk_result.model_dump(mode="json"),
    )


@app.post(
    "/api/v1/transactions/batch",
    response_model=BatchIngestResponse,
    dependencies=[Depends(require_integration_key)],
)
async def ingest_batch(
    batch: CanonicalBatch,
    request: Request,
    session: SessionDep,
) -> BatchIngestResponse:
    results: list[IngestResponse] = []
    for transaction in batch.transactions:
        EVENTS_RECEIVED.labels(service="api").inc()
        result = processor.process(
            session,
            transaction=transaction,
            source_adapter="rest-api-batch",
            correlation_id=_correlation_id(request),
            service_name="api",
        )
        results.append(
            IngestResponse(
                transactionId=transaction.transactionId,
                duplicate=result.duplicate,
                risk=result.decision.risk_result.model_dump(mode="json"),
            )
        )
    return BatchIngestResponse(accepted=len(results), results=results)


@app.post("/api/v1/webhooks/{connector_name}", response_model=IngestResponse)
async def ingest_webhook(
    connector_name: str,
    request: Request,
    session: SessionDep,
) -> IngestResponse:
    adapter = adapter_registry.get(connector_name)
    secret = settings.webhook_secrets.get(connector_name)
    if adapter is None or secret is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail="Webhook connector not found")
    body = await request.body()
    try:
        verify_webhook(
            secret=secret,
            timestamp_header=request.headers.get("X-SentinelRisk-Timestamp", ""),
            signature_header=request.headers.get("X-SentinelRisk-Signature", ""),
            body=body,
            tolerance_seconds=settings.webhook_tolerance_seconds,
        )
    except WebhookSignatureError as exc:
        raise HTTPException(status_code=HTTPStatus.UNAUTHORIZED, detail=str(exc)) from exc
    try:
        payload = json.loads(body)
        if not isinstance(payload, dict):
            raise ConnectorError("webhook payload must be a JSON object")
        transaction = adapter.to_canonical(payload)
    except (json.JSONDecodeError, KeyError, ConnectorError, ValidationError) as exc:
        raise HTTPException(
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
            detail=f"Connector payload rejected: {exc}",
        ) from exc

    EVENTS_RECEIVED.labels(service=f"webhook:{connector_name}").inc()
    result = processor.process(
        session,
        transaction=transaction,
        source_adapter=f"webhook:{connector_name}",
        correlation_id=_correlation_id(request),
        idempotency_key=adapter.idempotency_key(payload),
        service_name="api",
    )
    return IngestResponse(
        transactionId=transaction.transactionId,
        duplicate=result.duplicate,
        risk=result.decision.risk_result.model_dump(mode="json"),
    )


@app.get("/api/v1/transactions")
def list_transactions(session: SessionDep, limit: int = 100) -> dict[str, Any]:
    safe_limit = max(1, min(limit, 500))
    return {
        "items": [
            transaction_summary(record)
            for record in list_transaction_records(session, limit=safe_limit)
        ]
    }


@app.get("/api/v1/transactions/{transaction_id}")
def get_transaction(transaction_id: str, session: SessionDep) -> dict[str, Any]:
    record = get_transaction_record(session, transaction_id)
    if record is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail="Transaction not found")
    detail = transaction_detail(record)
    attempts = session.scalars(
        select(ProcessingAttemptRecord)
        .where(
            ProcessingAttemptRecord.transaction_id == record.transaction_id,
            ProcessingAttemptRecord.source_system == record.source_system,
        )
        .order_by(ProcessingAttemptRecord.created_at.asc())
    )
    detail["featureSetVersion"] = (
        record.features.feature_set_version if record.features is not None else None
    )
    detail["processingTimeline"] = [
        {
            "stage": attempt.stage,
            "status": attempt.status,
            "attemptCount": attempt.attempt_count,
            "correlationId": attempt.correlation_id,
            "timestamp": attempt.created_at.isoformat(),
            "errorMessage": attempt.error_message,
        }
        for attempt in attempts
    ]
    return detail


@app.get("/api/v1/transactions/{transaction_id}/risk")
def get_transaction_risk(transaction_id: str, session: SessionDep) -> dict[str, Any]:
    record = get_transaction_record(session, transaction_id)
    if record is None or record.prediction is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail="Risk result not found")
    return risk_result_from_record(record.prediction).model_dump(mode="json")


@app.get("/api/v1/alerts")
def list_alerts(session: SessionDep, limit: int = 100) -> dict[str, Any]:
    safe_limit = max(1, min(limit, 500))
    return {"items": [alert_to_dict(alert) for alert in list_alert_records(session, safe_limit)]}


@app.get("/api/v1/alerts/{alert_id}")
def get_alert(alert_id: str, session: SessionDep) -> dict[str, Any]:
    alert = session.get(AlertRecord, alert_id)
    if alert is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail="Alert not found")
    return alert_to_dict(alert)


@app.patch("/api/v1/alerts/{alert_id}")
def update_alert(
    alert_id: str,
    patch: AlertPatch,
    session: SessionDep,
) -> dict[str, Any]:
    alert = session.get(AlertRecord, alert_id)
    if alert is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail="Alert not found")
    if patch.status is not None:
        alert.status = patch.status.value
    if patch.assignedTo is not None:
        alert.assigned_to = patch.assignedTo
    session.commit()
    return alert_to_dict(alert)


@app.get("/api/v1/models")
def list_models(session: SessionDep) -> dict[str, Any]:
    models = session.scalars(
        select(ModelVersionRecord).order_by(ModelVersionRecord.created_at.desc())
    )
    return {
        "items": [
            {
                "name": model.name,
                "version": model.version,
                "status": model.status,
                "metrics": model.metrics_json,
                "createdAt": model.created_at.isoformat(),
            }
            for model in models
        ]
    }


@app.get("/api/v1/models/active")
def active_model(session: SessionDep) -> dict[str, Any]:
    model = session.scalar(
        select(ModelVersionRecord).where(ModelVersionRecord.status == "ACTIVE").limit(1)
    )
    if model is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail="Active model not found")
    return {
        "name": model.name,
        "version": model.version,
        "status": model.status,
        "metrics": model.metrics_json,
    }


@app.get("/api/v1/models/active/performance")
def active_model_performance(session: SessionDep) -> dict[str, Any]:
    labelled = list(
        session.scalars(select(TransactionRecord).where(TransactionRecord.prediction.has()))
    )
    observations = [
        (
            bool(record.metadata_json["isFraudLabel"]),
            record.prediction is not None and record.prediction.risk_level in {"HIGH", "CRITICAL"},
        )
        for record in labelled
        if isinstance(record.metadata_json.get("isFraudLabel"), bool)
    ]
    true_positive = sum(label and predicted for label, predicted in observations)
    false_positive = sum(not label and predicted for label, predicted in observations)
    true_negative = sum(not label and not predicted for label, predicted in observations)
    false_negative = sum(label and not predicted for label, predicted in observations)
    precision_denominator = true_positive + false_positive
    recall_denominator = true_positive + false_negative
    precision = true_positive / precision_denominator if precision_denominator else None
    recall = true_positive / recall_denominator if recall_denominator else None
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None and recall is not None and precision + recall
        else None
    )
    false_positive_denominator = false_positive + true_negative
    false_positive_rate = (
        false_positive / false_positive_denominator if false_positive_denominator else None
    )
    return {
        "sampleSize": len(observations),
        "positiveLabels": sum(label for label, _predicted in observations),
        "threshold": "HIGH_OR_CRITICAL",
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "falsePositiveRate": false_positive_rate,
        "confusionMatrix": {
            "truePositive": true_positive,
            "falsePositive": false_positive,
            "trueNegative": true_negative,
            "falseNegative": false_negative,
        },
        "syntheticLabelsOnly": True,
    }


def _upsert_model_record(
    session: Session, *, version: str, status: str, details: dict[str, Any]
) -> ModelVersionRecord:
    record = session.scalar(
        select(ModelVersionRecord).where(
            ModelVersionRecord.name == settings.mlflow_model_name,
            ModelVersionRecord.version == version,
        )
    )
    if record is None:
        record = ModelVersionRecord(
            name=settings.mlflow_model_name,
            version=version,
            status=status,
            metrics_json=details,
        )
        session.add(record)
    else:
        record.status = status
        record.metrics_json = details
    return record


def _validate_registry_candidate(model_version: str) -> Any:
    try:
        return validate_candidate(settings, model_version)
    except ModelRegistryError as exc:
        raise HTTPException(
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@app.post("/api/v1/models/{model_version}/validate", dependencies=[Depends(require_admin_key)])
def validate_model(model_version: str, request: Request, session: SessionDep) -> dict[str, Any]:
    candidate = _validate_registry_candidate(model_version)
    details = {
        "runId": candidate.run_id,
        "source": candidate.source,
        "metrics": candidate.metrics,
        "tags": candidate.tags,
    }
    _upsert_model_record(session, version=candidate.version, status="VALIDATED", details=details)
    session.add(
        AuditEventRecord(
            actor="admin-api-key",
            action="MODEL_VALIDATED",
            resource_type="MODEL_VERSION",
            resource_id=candidate.version,
            details_json=details,
            correlation_id=_correlation_id(request),
        )
    )
    session.commit()
    return {
        "modelVersion": candidate.version,
        "status": "VALIDATED",
        "metrics": candidate.metrics,
        "datasetVersion": candidate.tags["dataset_version"],
        "featureSetVersion": candidate.tags["feature_set_version"],
    }


@app.post("/api/v1/models/{model_version}/promote", dependencies=[Depends(require_admin_key)])
def promote_model(model_version: str, request: Request, session: SessionDep) -> dict[str, Any]:
    candidate = _validate_registry_candidate(model_version)
    try:
        manifest_path = activate_candidate(settings, candidate)
    except ModelRegistryError as exc:
        raise HTTPException(status_code=HTTPStatus.BAD_GATEWAY, detail=str(exc)) from exc
    for active in session.scalars(
        select(ModelVersionRecord).where(ModelVersionRecord.status == "ACTIVE")
    ):
        active.status = "ARCHIVED"
    details = {
        "runId": candidate.run_id,
        "source": candidate.source,
        "metrics": candidate.metrics,
        "tags": candidate.tags,
        "manifestPath": str(manifest_path),
    }
    _upsert_model_record(session, version=candidate.version, status="ACTIVE", details=details)
    session.add(
        AuditEventRecord(
            actor="admin-api-key",
            action="MODEL_PROMOTED",
            resource_type="MODEL_VERSION",
            resource_id=candidate.version,
            details_json=details,
            correlation_id=_correlation_id(request),
        )
    )
    session.commit()
    return {
        "modelVersion": candidate.version,
        "runtimeModelVersion": candidate.runtime_version,
        "status": "ACTIVE",
    }


@app.post("/api/v1/models/{model_version}/rollback", dependencies=[Depends(require_admin_key)])
def rollback_model(model_version: str, request: Request, session: SessionDep) -> dict[str, Any]:
    candidate = _validate_registry_candidate(model_version)
    known = session.scalar(
        select(ModelVersionRecord).where(
            ModelVersionRecord.name == settings.mlflow_model_name,
            ModelVersionRecord.version == candidate.version,
            ModelVersionRecord.status.in_(["ARCHIVED", "VALIDATED"]),
        )
    )
    if known is None:
        raise HTTPException(
            status_code=HTTPStatus.CONFLICT,
            detail="Rollback target must be a previously validated or archived model version",
        )
    try:
        manifest_path = activate_candidate(settings, candidate)
    except ModelRegistryError as exc:
        raise HTTPException(status_code=HTTPStatus.BAD_GATEWAY, detail=str(exc)) from exc
    for active in session.scalars(
        select(ModelVersionRecord).where(ModelVersionRecord.status == "ACTIVE")
    ):
        active.status = "ARCHIVED"
    known.status = "ACTIVE"
    known.metrics_json = {
        **known.metrics_json,
        "manifestPath": str(manifest_path),
        "rollback": True,
    }
    session.add(
        AuditEventRecord(
            actor="admin-api-key",
            action="MODEL_ROLLED_BACK",
            resource_type="MODEL_VERSION",
            resource_id=candidate.version,
            details_json={"manifestPath": str(manifest_path)},
            correlation_id=_correlation_id(request),
        )
    )
    session.commit()
    return {
        "modelVersion": candidate.version,
        "runtimeModelVersion": candidate.runtime_version,
        "status": "ACTIVE",
        "rollback": True,
    }


@app.get("/api/v1/system/status")
def system_status(session: SessionDep) -> dict[str, Any]:
    return {
        "environment": settings.environment,
        "topics": settings.topics.__dict__,
        "counts": {
            "transactions": session.scalar(select(func.count()).select_from(TransactionRecord)),
            "alerts": session.scalar(select(func.count()).select_from(AlertRecord)),
            "deadLetterEvents": session.scalar(
                select(func.count()).select_from(DeadLetterEventRecord)
            ),
        },
        "syntheticDemoData": True,
    }


@app.get("/api/v1/dead-letter-events")
def list_dead_letter_events(session: SessionDep, limit: int = 100) -> dict[str, Any]:
    records = session.scalars(
        select(DeadLetterEventRecord)
        .order_by(DeadLetterEventRecord.created_at.desc())
        .limit(max(1, min(limit, 500)))
    )
    return {
        "items": [
            {
                "id": record.id,
                "failureReason": record.failure_reason,
                "source": record.source,
                "sourceTopic": record.source_topic,
                "processingStage": record.processing_stage,
                "attemptCount": record.attempt_count,
                "correlationId": record.correlation_id,
                "createdAt": record.created_at.isoformat(),
                "replayedAt": record.replayed_at.isoformat() if record.replayed_at else None,
            }
            for record in records
        ]
    }


@app.post(
    "/api/v1/dead-letter-events/{event_id}/replay",
    dependencies=[Depends(require_admin_key)],
)
async def replay_dead_letter_event(event_id: str, session: SessionDep) -> dict[str, Any]:
    record = session.get(DeadLetterEventRecord, event_id)
    if record is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail="Dead-letter event not found")
    replay_topic = record.source_topic or settings.topics.raw
    allowed_topics = {settings.topics.raw, settings.topics.validated}
    if replay_topic not in allowed_topics:
        replay_topic = settings.topics.raw
    try:
        await publish_event(
            settings=settings,
            topic=replay_topic,
            payload=record.original_payload,
            key=record.original_payload.get("transactionId"),
        )
    except Exception:
        DEAD_LETTER_REPLAYS.labels(outcome="failed").inc()
        logger.exception(
            "dead-letter replay publish failed",
            extra={"correlation_id": record.correlation_id or "-", "dead_letter_id": record.id},
        )
        raise
    record.replayed_at = datetime.now(UTC)
    session.add(
        AuditEventRecord(
            actor="admin-api-key",
            action="DEAD_LETTER_REPLAYED",
            resource_type="DEAD_LETTER_EVENT",
            resource_id=record.id,
            details_json={"topic": replay_topic, "processingStage": record.processing_stage},
            correlation_id=record.correlation_id,
        )
    )
    session.commit()
    DEAD_LETTER_REPLAYS.labels(outcome="published").inc()
    return {"id": record.id, "status": "REPLAYED", "topic": replay_topic}
