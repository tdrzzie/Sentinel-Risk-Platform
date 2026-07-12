# Schema Versioning

Phase 1 supports canonical transaction schema version `1.0`.

## Compatibility Rules

- Adding optional fields is backward compatible.
- Removing fields, changing meanings, changing required fields or changing data types requires a new schema version.
- Adapters must reject unsupported schema versions before publishing validated events.
- Source-specific values belong in `metadata`; personally identifiable information is not required for scoring.

## Sensitive Field Handling

SentinelRisk demonstration payloads use synthetic identifiers such as `accountId`, `customerId`, `deviceId` and `beneficiaryId`. Integrations should avoid sending real personal data unless their own governance, privacy and retention controls allow it. Logs must not contain authentication secrets, full API keys, raw access tokens or passwords.

