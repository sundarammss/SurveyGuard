# Parquet analytics

## Overview

Rebuilds per-survey analytical extracts through a transactional outbox and serves aggregates through DuckDB.

## Interface

- `add_outbox_row`, `mark_survey_pending`, and `enqueue_export` connect submission and question mutations to the worker. `claim_pending_outbox`, `process_pending_outbox`, and `sweep_orphaned_surveys` manage export work. Celery registers `analytics.export_analytics_batch`. [service.py:add_outbox_row] [service.py:mark_survey_pending] [service.py:enqueue_export] [service.py:claim_pending_outbox] [service.py:process_pending_outbox] [service.py:sweep_orphaned_surveys] [tasks.py:export_analytics_batch]
- `publish_survey_tables` builds typed answer data, question metadata, and a submission snapshot. `survey_files` and `responses_file` locate published files beneath `analytics_data_dir`. `delete_survey_files` removes a survey's files. [export.py:publish_survey_tables] [export.py:build_survey_tables] [export.py:survey_files] [export.py:responses_file] [export.py:analytics_data_dir] [export.py:delete_survey_files]
- DuckDB queries cover readiness, submission totals, distributions, numeric summaries, recent trends, missing responses, cross-tabs, and completion. [queries.py:has_published_data] [queries.py:survey_ids_with_data] [queries.py:submission_summary] [queries.py:answer_distribution] [queries.py:numeric_summary] [queries.py:response_trend] [queries.py:missing_response_analysis] [queries.py:cross_tabulation] [queries.py:completion_overview]
- `parse_typed_value` converts raw answers to typed analytical columns. Aggregate queries raise `AnalyticsDataUnavailable` when the published survey data is unavailable, and the HTTP handlers translate that exception to 404. [export.py:parse_typed_value] [queries.py:AnalyticsDataUnavailable] [../../routers/analytics.py:parquet_summary]

## Invariants

- Manual export requests restrict outbox processing to the caller’s workspace and skip global orphan cleanup. Background workers retain the global cleanup responsibility. [service.py:process_pending_outbox] [../../routers/analytics.py:parquet_export]

- The submission transaction inserts the outbox checkpoint. Dispatch is post-commit. Claims move selected rows to `processing` and commit before publication. [service.py:add_outbox_row] [service.py:enqueue_export] [service.py:claim_pending_outbox]
- All three files are written before replacing the `current` symlink. Readiness requires three non-empty published files. The snapshot includes zero-answer submissions. [export.py:_publish_survey_tables_locked] [queries.py:_survey_exists] [export.py:build_survey_tables]
- Tables carry version metadata. The answer and question tables share a fingerprint computed from ordered question IDs, order, types, and options. Free-text answer strings go through redaction before being stored as `value_text`. [export.py:PARQUET_SCHEMA_VERSION] [export.py:question_set_hash] [export.py:build_survey_tables]

## Side Effects

- Workers update outbox statuses in SQLAlchemy, create and prune local Parquet generations, and remove orphaned exports. Export can call Presidio through free-text redaction. [service.py:process_pending_outbox] [service.py:sweep_orphaned_surveys] [export.py:_publish_survey_tables_locked] [export.py:build_survey_tables] [../anonymization/pii_engine.py:redact_free_text]
- Aggregate queries read the published files through per-call in-memory DuckDB connections. [queries.py:_connect] [queries.py:submission_summary]

## Verification

Run `uv run python -m pytest` from `backend` with the [test environment](../../../README.md#verification).
