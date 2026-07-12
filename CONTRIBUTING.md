# Contributing

Thank you for contributing to SentinelRisk. Keep contributions aligned with the project description: a production-style real-time transaction risk platform built with synthetic financial data and extensible integration adapters.

## Development Setup

```bash
python -m pip install -r requirements-dev.txt
cd apps/dashboard && npm install
python -m pytest
```

Use Docker Compose for full local integration:

```bash
cp .env.example .env
docker compose up --build
```

## Contribution Guidelines

- Do not add real personal, account or banking data.
- Do not claim bundled models or rules are validated for real financial decisions.
- Keep core risk logic independent of transport adapters.
- Add tests for schema, risk rules, idempotency, API behavior or adapter contracts when changing those areas.
- Prefer configuration over hard-coded platform assumptions.
- Keep modules small and typed.

## Pull Requests

Include:

- What changed
- Why it changed
- How it was tested
- Any deferred work or limitations

