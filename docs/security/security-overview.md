# Security Overview

SentinelRisk includes secure local-development defaults, but production deployments require organisation-specific controls.

## Implemented in Phase 1

- Environment-based configuration
- API-key checks for integration writes when keys are configured
- Admin API-key checks for model-management endpoints
- Request-size limits
- Simple per-client rate limiting
- Secure HTTP headers
- Structured logging helpers
- Redaction utility for sensitive keys
- Audit-event table

## Required for Production Adoption

- TLS termination
- Secrets manager integration
- Organisation identity provider integration
- Role-based authorization beyond demo API keys
- Dependency scanning
- Container scanning
- Secret scanning
- Audit log retention
- Least-privilege database users
- Independent security review

