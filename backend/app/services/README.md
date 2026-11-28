# Backend services

## Overview

Implements survey design assistance and data processing for HTTP routes and Celery workers.

## Interface

- `generate_questions`, `validate_question`, and `suggest_branch_logic` build and validate survey design suggestions. [ai_service.py:generate_questions] [ai_service.py:validate_question] [ai_service.py:suggest_branch_logic]
- `score_survey_responses` uses `compute_features` and `generate_explanation` to persist synchronous survey-level fraud scores. `anonymize_responses` returns a before/after comparison and k-anonymity metrics for the legacy release path. [fraud_service.py:score_survey_responses] [fraud_service.py:compute_features] [fraud_service.py:generate_explanation] [anonymization_service.py:anonymize_responses]
- [Analytics](./analytics/README.md) claims export work, publishes Parquet, and queries it with DuckDB. The [anonymization worker](./anonymization/README.md) handles survey and uploaded-row releases. [analytics/service.py:process_pending_outbox] [analytics/queries.py:submission_summary] [anonymization/tasks.py:start_anonymization_run]
- [Dataset parsing](./dataset/README.md) validates spreadsheet bytes. The [noise demonstration](./synthetic_demo/README.md) prepares comparisons for mapped columns. [dataset/upload.py:parse_and_validate_dataset] [synthetic_demo/noise_mechanism.py:generate_noised_dataset] [synthetic_demo/noise_mechanism.py:compute_distribution_comparison]
- The [fraud worker](./fraud_detection/README.md) scores new responses and retrains persisted models. [fraud_detection/tasks.py:score_new_response] [fraud_detection/tasks.py:retrain_fraud_model]

## Invariants

- Generated question validation checks text length, leading phrases, and option counts for choice questions. Suggested branches use IDs from the supplied questions and point forward. [ai_service.py:validate_question] [ai_service.py:suggest_branch_logic]
- Synchronous fraud scores are normalized from 0 to 1 with higher values indicating more suspicion and a fallback of 0.5 when fewer than two responses can be scored or all model scores match. [fraud_service.py:score_survey_responses]
- The synchronous anonymizer groups by generalized GPS, duration bucket, and date, and uses inverse group size as its per-response risk metric. [anonymization_service.py:anonymize_responses]

## Side Effects

- AI requests send survey prompts to the configured LLM via LiteLLM. The synchronous anonymizer can send free text to Presidio over HTTP. [ai_service.py:generate_questions] [ai_service.py:suggest_branch_logic] [anonymization_service.py:_redact_text] [anonymization/pii_engine.py:redact_free_text]
- The synchronous fraud and anonymization services insert or update stored results and commit the changes through the provided session. [fraud_service.py:score_survey_responses] [fraud_service.py:_save_fraud_score] [anonymization_service.py:anonymize_responses]

## Verification

Run `uv run python -m pytest` from `backend` with the [test environment](../../README.md#verification).
