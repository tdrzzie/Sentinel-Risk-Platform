# Security Policy

SentinelRisk is an educational and engineering reference platform. Its bundled models, rules and synthetic datasets are not validated for real financial decision-making. Organisations adopting SentinelRisk must perform their own security assessment, regulatory review, model validation, fairness testing and operational testing.

## Supported Versions

Security fixes target the current `main` branch until versioned releases are published.

## Reporting a Vulnerability

Do not open a public issue for a suspected vulnerability. Contact the maintainers through the repository security advisory workflow or the private contact channel configured by the repository owner.

## Security Defaults

- Use environment variables for secrets.
- Do not commit `.env` files.
- API keys are supported for integrations.
- Admin model endpoints require an admin API key.
- Request-size limits and simple rate limiting are enabled in the API service.
- Logs must not include authentication secrets, complete API keys, passwords, raw access tokens or sensitive customer details.

Production deployments should add TLS, a secrets manager, organisation-specific identity management, dependency scanning, container scanning, secret scanning, audit log retention and least-privilege database users.

