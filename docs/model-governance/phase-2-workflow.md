# Phase 2 ML Workflow

Phase 2 adds licensed-dataset replay, historical feature derivation, reproducible model comparison, persistent MLflow tracking, guarded explanations and controlled runtime activation.

## Dataset Replay

SentinelRisk does not redistribute PaySim or other third-party datasets. Download a dataset from a source whose licence permits your intended use, then replay a PaySim-compatible CSV:

```bash
make replay-dataset DATA=/absolute/path/to/paysim.csv RATE=100
```

Alternatively, place the configured CSV in `SENTINELRISK_DATASET_DIR` and run the opt-in Compose profile:

```bash
docker compose --profile replay up --build dataset-replayer
```

The adapter maps each row to canonical schema version `1.0`, generates deterministic event and transaction IDs, converts the PaySim `step` to a synthetic UTC timestamp, and preserves `isFraud` and `isFlaggedFraud` under metadata. The checkpoint stores the next unpublished row and a dataset identity derived from path, size and modification time. Stop the process to pause it and run the same command to resume. Omit `--resume` when intentionally restarting from row zero.

## Model Comparison

Install the optional ML dependencies and compare the three initial candidates:

```bash
python -m pip install -r requirements-ml.txt
make compare-models
```

The workflow compares logistic regression, random forest and histogram gradient boosting using a fixed stratified split. The winner is selected by PR-AUC, not accuracy. The evaluation report also records precision, recall, F1, ROC-AUC, false-positive rate, confusion matrix, training time and measured inference latency.

The Compose stack provisions MLflow at `http://localhost:5000` with a persistent SQLite metadata store and served artifact volume. To track a comparison:

```bash
python -m ml.training.compare_models --tracking-uri http://localhost:5000 --register-model
```

Registration does not automatically promote the candidate. An administrator must validate and activate the resulting registry version:

```text
POST /api/v1/models/{registry_version}/validate
POST /api/v1/models/{registry_version}/promote
POST /api/v1/models/{registry_version}/rollback
```

Validation requires precision, recall, F1, ROC-AUC, PR-AUC and false-positive-rate metrics, dataset and feature-set tags, and the configured minimum PR-AUC. Promotion archives the previous active database record, downloads the MLflow artifact into a shared volume, and atomically replaces an active manifest. API and scoring workers reload that manifest while retaining the last working model if reload fails. Rollback accepts only a previously validated or archived registry version and writes an audit event.

## Runtime Features And Explanations

The processor derives recent transaction velocity, beneficiary count, recent average amount, prior currency, device novelty and location novelty from persisted account history. Derived values are stored in `transaction_features`; the original event remains unchanged.

Compatible tree models use SHAP contributions. Unsupported models use coefficient or feature-importance explanations. Any explanation failure is logged and never prevents the risk score from being returned.

Replayed `isFraud` labels are exposed as synthetic decision metrics at `GET /api/v1/models/active/performance` and on the Models dashboard. Metrics are omitted rather than invented when labelled observations are unavailable.

## Acceptance

The Docker acceptance suite registers a candidate in MLflow, validates and promotes it through the API, and confirms a subsequent transaction is scored with the promoted version:

```bash
docker compose up -d --build
make test-docker
```

## Safety Boundary

All included training and evaluation data is synthetic. Passing the local validation gate demonstrates workflow mechanics only; it is not independent model validation and is not suitable for real financial decisions.
