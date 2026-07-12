ifeq ($(OS),Windows_NT)
PY_PATH_SEP=;
else
PY_PATH_SEP=:
endif

PYTHONPATH=apps/api/src$(PY_PATH_SEP)apps/dataset-replayer/src$(PY_PATH_SEP)apps/retry-service/src$(PY_PATH_SEP)apps/scoring-service/src$(PY_PATH_SEP)apps/transaction-simulator/src$(PY_PATH_SEP)apps/validation-service/src$(PY_PATH_SEP)packages/canonical-schema/src$(PY_PATH_SEP)packages/connector-sdk/src$(PY_PATH_SEP)packages/risk-engine/src$(PY_PATH_SEP)packages/shared-python/src
export PYTHONPATH

.PHONY: setup start stop restart logs test test-unit test-ml test-docker verify lint format type-check train-model compare-models replay-dataset seed simulate load-test clean

setup:
	python -m pip install -r requirements-dev.txt
	cd apps/dashboard && npm install

start:
	docker compose up --build

stop:
	docker compose down

restart:
	docker compose down
	docker compose up --build

logs:
	docker compose logs -f

test:
	python -m pytest -m "not docker"

test-unit: test

test-ml:
	python -m pytest tests/unit/test_model_comparison.py tests/unit/test_model_runtime.py tests/integration/test_mlflow_registry.py

test-docker:
	python scripts/run_docker_tests.py

verify: lint type-check test
	python -m ruff format --check .
	cd apps/dashboard && npm run build

lint:
	python -m ruff check .

format:
	python -m ruff format .

type-check:
	python -m mypy apps packages tests

train-model:
	python ml/training/train_baseline.py

compare-models:
	python -m ml.training.compare_models

replay-dataset:
	python -m sentinelrisk.dataset_replayer --dataset "$(DATASET)" --checkpoint .replay-state/checkpoint.json --rate $(or $(RATE),10) --resume

seed:
	python scripts/seed_demo_data.py

simulate:
	python -m sentinelrisk.simulator --mode api --rate 10 --count 100

load-test:
	python tests/load/simple_api_load.py --requests $(or $(REQUESTS),100) --concurrency $(or $(CONCURRENCY),10) --output $(or $(OUTPUT),artifacts/load-test-report.json)

clean:
	docker compose down -v
