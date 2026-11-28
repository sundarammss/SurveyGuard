# Asynchronous anonymization

## Overview

Generalizes survey responses and uploaded rows, redacts text through Presidio, and tracks background jobs and equivalence classes.

## Interface

- `start_anonymization_run` schedules batches, `anonymize_batch` writes generalized output, `compute_k_anonymity` finds violating groups, and `coarsen_and_reprocess` and `finalize_run` finish processing. `mark_run_failed` records errors. [tasks.py:start_anonymization_run] [tasks.py:anonymize_batch] [tasks.py:compute_k_anonymity] [tasks.py:coarsen_and_reprocess] [tasks.py:finalize_run] [tasks.py:mark_run_failed]
- Generalization helpers floor coordinates to a grid, bucket durations and numeric values, extract dates, and hash quasi-identifier values. [generalizers.py:generalize_gps] [generalizers.py:bucket_duration] [generalizers.py:bucket_numeric] [generalizers.py:date_only] [generalizers.py:compute_equivalence_key]
- Text processing exposes `redact_free_text`, `anonymize_column_value`, `clean_analyzer_results`, `apply_pattern_redactions` and its alias `apply_india_specific_redactions`, and `register_custom_presidio_recognizers`. [pii_engine.py:redact_free_text] [pii_engine.py:anonymize_column_value] [pii_engine.py:clean_analyzer_results] [pii_engine.py:apply_pattern_redactions] [pii_engine.py:apply_india_specific_redactions] [pii_engine.py:register_custom_presidio_recognizers]

## Invariants

- Runs separate outputs by source ID and skip existing outputs for the same run. Upload column roles determine which values are dropped, redacted, generalized, or copied. [tasks.py:anonymize_batch]
- Batch dispatch uses up to 500 source IDs. Each threshold check enforces k and optional l; survey groups receive at most three GPS coarsening passes, while violating dataset groups are suppressed directly. Releases exclude suppressed rows and redaction failures and recheck thresholds on the remaining groups. New dataset runs snapshot column roles; older runs without snapshots cannot be released. [tasks.py:BATCH_SIZE] [tasks.py:compute_k_anonymity] [tasks.py:coarsen_and_reprocess] [release.py:release_candidate] [release.py:violates_thresholds]
- Explicit address/street, location, name, email, and phone fields are replaced completely with their category placeholders. Address context takes precedence over name/contact keywords. Free-text detections merge overlapping spans without losing coverage; this cannot guarantee detection of every address in arbitrary prose. [pii_engine.py:anonymize_column_value] [pii_engine.py:clean_analyzer_results]
- Malformed analyzer spans, missing or non-string anonymizer text, analyzer request failures and anonymizer HTTP errors return `<REDACTION_UNAVAILABLE>` with the failure flag. [pii_engine.py:redact_free_text] [pii_engine.py:_fail_closed_text]

## Side Effects

- The worker changes run state and stores output rows in SQLAlchemy, uses Celery to dispatch the stages, and increments the live Redis counter before finalization reads and deletes it. [tasks.py:start_anonymization_run] [tasks.py:anonymize_batch] [tasks.py:compute_k_anonymity] [tasks.py:coarsen_and_reprocess] [tasks.py:finalize_run] [tasks.py:mark_run_failed]
- Presidio receives text over HTTP for analysis and, when entity spans remain, anonymization. Recognizer registration posts definitions to the analyzer. [pii_engine.py:redact_free_text] [pii_engine.py:register_custom_presidio_recognizers]

## Verification

Run `uv run python -m pytest` from `backend` with the [test environment](../../../README.md#verification).
