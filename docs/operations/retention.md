# Retention Strategy

Phase 1 stores synthetic demo events indefinitely in local PostgreSQL volumes. Production deployments should define retention by data class:

- Raw transaction events
- Derived features
- Risk predictions and explanations
- Alerts and analyst actions
- Dead-letter events
- Audit events
- Metrics and logs

Retention periods should reflect regulatory requirements, privacy obligations, storage costs and model-monitoring needs. Avoid storing personally identifiable information unless the adopting organisation has approved controls.

