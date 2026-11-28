# SurveyGuard Backend 🛡️

The FastAPI + SQLAlchemy + OpenDP backend for **SurveyGuard**.

Please refer to the main [Project README](../README.md) for full project documentation, features, architecture, and deployment details.

## Interface

- `main:app` is the FastAPI entry point. It mounts the authentication, survey, AI, response, fraud, anonymization, analytics, dataset, collector, and public survey routers. `GET /` returns an API availability message. [main.py:app] [main.py:read_root]
- [Application package](./app/README.md) defines API contracts, persistence, and background jobs.
- [Alembic environment](./alembic/README.md) configures and indexes schema revisions.
- [Operator scripts](./scripts/README.md) support sample data and fraud model evaluation.

## Invariants

- CORS allows credentials and takes its allowed origins from `CORS_ORIGINS`. [main.py:settings] [main.py:app]
- Run `uv run python -m app.schema_upgrade` before starting the API or workers. The idempotent release command creates tables, adds compatibility columns and indexes, and backfills missing collector references on MySQL. [app/schema_upgrade.py:upgrade_schema]

## Side Effects

- Schema changes run explicitly; Compose runs the schema service before API and workers. Add `--register-presidio` to register recognizers. API startup does not change the schema. `/ready` checks database connectivity. [app/schema_upgrade.py:main] [main.py:readiness]

## Verification

From `backend`, run the suite with a temporary database and analytics directory so it can exercise routes and Parquet export without writing to your application data.

```bash
test_dir=$(mktemp -d)
DATABASE_URL="sqlite:///$test_dir/test.sqlite" \
  ANALYTICS_DATA_DIR="$test_dir/analytics" \
  uv run python -m pytest
```

## Quick Start

```bash
uv sync
uv run python -m pytest tests/services/test_noise_mechanism.py -v
```
