# ADR 0002: Canonical Transaction Schema Version 1.0

## Status

Accepted

## Context

External systems use different field names and event formats. The platform needs a stable schema that can be validated, versioned and shared across adapters.

## Decision

Support canonical schema version `1.0` in Phase 1. Source-specific values are preserved only inside a controlled `metadata` object. Monetary values are represented as decimals at the API boundary and stored as integer minor units plus currency code.

## Consequences

- Unsupported schema versions are rejected with clear validation errors.
- Integrations can evolve independently as long as they emit canonical events.
- Future schema versions must document backward-compatibility behavior.

