FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/apps/api/src:/app/apps/dataset-replayer/src:/app/apps/retry-service/src:/app/apps/scoring-service/src:/app/apps/transaction-simulator/src:/app/apps/validation-service/src:/app/packages/canonical-schema/src:/app/packages/connector-sdk/src:/app/packages/risk-engine/src:/app/packages/shared-python/src

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
COPY requirements-ml.txt /app/requirements-ml.txt
RUN pip install --no-cache-dir -r requirements-ml.txt

COPY . /app

RUN python ml/training/train_baseline.py --output-dir /app/ml/models

ENV SENTINELRISK_MODEL_ARTIFACT_PATH=/app/ml/models/baseline-risk-model.joblib
ENV SENTINELRISK_MODEL_MANIFEST_PATH=/app/ml/models/baseline-risk-model.json
