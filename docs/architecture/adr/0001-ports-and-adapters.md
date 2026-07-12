# ADR 0001: Ports and Adapters Architecture

## Status

Accepted

## Context

SentinelRisk must accept transactions from REST, Kafka, simulators and future external systems without coupling the core risk engine to any specific transport or vendor.

## Decision

Use a ports-and-adapters architecture. The canonical schema, risk engine and persistence functions live in shared packages. REST, Kafka workers and simulators are adapters around that core.

## Consequences

- New adapters can map source events into the canonical transaction model without changing scoring code.
- Transport-specific failures remain outside the risk engine.
- The API may provide a synchronous demo path, but it uses the same processing function as asynchronous Kafka scoring.

