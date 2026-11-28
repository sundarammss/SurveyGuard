# Alembic Revisions

## Overview

The revision chain evolves the schema for anonymization, dataset uploads, and the analytics outbox.

## Interface

- `32d717c89bd6` adds `anonymization_runs` and `anonymized_responses`. [32d717c89bd6_add_anonymization_tables.py:upgrade]
- `45e818d91f21` adds `uploaded_datasets`, `uploaded_dataset_rows`, and `dataset_column_mappings`, then extends anonymization to accept uploaded datasets. [45e818d91f21_add_dataset_upload_tables.py:upgrade]
- `a5f3c1d2e894` adds `analytics_outbox`. [a5f3c1d2e894_add_analytics_outbox.py:upgrade]

## Invariants

- Revisions run in order from `32d717c89bd6` through `45e818d91f21` to `a5f3c1d2e894`. [32d717c89bd6_add_anonymization_tables.py:down_revision] [45e818d91f21_add_dataset_upload_tables.py:down_revision] [a5f3c1d2e894_add_analytics_outbox.py:down_revision]
- The first revision requires existing `surveys`, `users`, and `responses` tables for its foreign keys. [32d717c89bd6_add_anonymization_tables.py:upgrade]
- Anonymized survey results are unique per run and original response. The dataset revision makes the original response reference nullable. [32d717c89bd6_add_anonymization_tables.py:upgrade] [45e818d91f21_add_dataset_upload_tables.py:upgrade]
- The outbox table is unique by response ID. Its upgrade returns early when the table already exists. [a5f3c1d2e894_add_analytics_outbox.py:upgrade]

## Side Effects

- Upgrades create or alter tables, constraints, and indexes. Downgrades reverse the schema changes and drop the tables introduced by each revision. [32d717c89bd6_add_anonymization_tables.py:upgrade] [32d717c89bd6_add_anonymization_tables.py:downgrade] [45e818d91f21_add_dataset_upload_tables.py:upgrade] [45e818d91f21_add_dataset_upload_tables.py:downgrade] [a5f3c1d2e894_add_analytics_outbox.py:upgrade] [a5f3c1d2e894_add_analytics_outbox.py:downgrade]

## Verification

- From `backend`, run `uv run alembic history` to inspect the revision chain and run `uv run python -m pytest` with the [test environment](../../README.md#verification).
