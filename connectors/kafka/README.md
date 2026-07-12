# Kafka Connector

External systems can publish canonical transaction events to the configured raw topic.

Default topic:

```text
sentinelrisk.transactions.raw
```

The validation service consumes raw events and publishes schema-valid events to the validated topic. Invalid events are written to PostgreSQL and the configured dead-letter topic.

