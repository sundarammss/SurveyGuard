# Alembic Environment

## Overview

Connects Alembic to the application's SQLAlchemy metadata and configured database.

## Interface

- `run_migrations_offline` configures SQL script generation with literal binds. `run_migrations_online` configures migration execution against a live connection. [env.py:run_migrations_offline] [env.py:run_migrations_online]
- [Revision chain](./versions/README.md) covers the anonymization, dataset, and analytics outbox schema changes.

## Invariants

- Both migration modes use the application model metadata. The environment takes its database URL from application settings. [env.py:target_metadata] [env.py:settings]

## Side Effects

- Offline migrations emit SQL. Online migrations open a database connection with `NullPool` and apply revisions in an Alembic transaction context. [env.py:run_migrations_offline] [env.py:run_migrations_online]

## Verification

- From `backend`, run `uv run alembic history` and run `uv run python -m pytest` with the [test environment](../README.md#verification).
