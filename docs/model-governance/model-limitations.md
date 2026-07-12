# Model Limitations

Phase 1 includes a baseline model score and configurable rules for synthetic demonstration data. These artifacts are not validated for real financial decision-making.

Appropriate model-governance work before real-world adoption includes:

- Dataset lineage review
- Feature review
- Bias and fairness testing
- Train, validation and test splitting
- Class-imbalance handling
- Precision, recall, F1, ROC-AUC, PR-AUC and false-positive-rate evaluation
- Inference latency measurement
- Explainability validation
- Controlled promotion and rollback
- Drift monitoring
- Independent model-risk review

Do not use accuracy as the primary success metric for imbalanced transaction-risk datasets.

Phase 2 provides technical validation gates, explanations and rollback mechanics. These controls do not replace fairness testing, regulatory review, independent model-risk approval, production drift monitoring or organisation-specific decision thresholds.
