# HTTP route contracts

## Overview

Defines the FastAPI endpoints for survey design and collection, dataset administration, fraud review, anonymization, AI assistance, and analytics.

## Interface

- `POST /api/auth/login` and `/api/auth/logout` manage the session cookie, and `GET /api/auth/me` returns the authenticated user. [auth.py:login] [auth.py:logout] [auth.py:me]
- `/api/surveys/` supports listing and creation. Survey detail, question mutations, and branch-rule reads and replacements use survey-scoped paths under `/api/surveys/{survey_id}`. [surveys.py:list_surveys] [surveys.py:create_survey] [surveys.py:get_survey] [surveys.py:add_question] [surveys.py:update_question] [surveys.py:delete_question] [surveys.py:save_branch_rules] [surveys.py:get_branch_rules]
- Collector creation and listing use `/api/surveys/{survey_id}/collectors`. Updates and deletes use `/api/collectors/{collector_id}`. [collectors.py:create_collector] [collectors.py:list_collectors] [collectors.py:update_collector] [collectors.py:delete_collector]
- Authenticated responses use `/api/surveys/{survey_id}/responses` and `/api/responses/{response_id}`. Public callers read the survey at `/api/public/surveys/{public_token}` and submit at its `/responses` subpath. [responses.py:submit_response] [responses.py:list_responses] [responses.py:get_response_detail] [public_survey.py:get_public_survey] [public_survey.py:submit_public_response]
- `/api/datasets` and `/datasets` provide upload, column mapping, pagination, metadata, raw-row purge, download of the latest completed anonymized output, and the distribution demo. [datasets.py:router] [datasets.py:alias_router] [datasets.py:upload_dataset] [datasets.py:save_column_mapping] [datasets.py:list_datasets] [datasets.py:get_dataset] [datasets.py:purge_dataset] [datasets.py:download_dataset_anonymized] [datasets.py:synthetic_demo]
- Anonymization runs start under the survey or dataset and expose status, lists, Redis inspection, paginated results, and CSV or JSON attachments. Legacy routes provide synchronous survey anonymization, stored records, raw responses, and before/after comparisons. [anonymization.py:create_anonymization_run] [anonymization.py:create_dataset_anonymization_run] [anonymization.py:get_anonymization_run] [anonymization.py:get_survey_anonymization_runs] [anonymization.py:get_latest_survey_anonymization_run] [anonymization.py:get_all_anonymization_runs] [anonymization.py:inspect_redis_queue] [anonymization.py:get_anonymization_results] [anonymization.py:download_anonymization_results] [anonymization.py:download_survey_anonymized] [anonymization.py:anonymize_survey] [anonymization.py:get_anonymized_records] [anonymization.py:get_raw_responses] [anonymization.py:anonymize_diff]
- `/api/fraud` exposes scoring and retraining triggers, score list and detail views, review updates, and a per-enumerator summary. [fraud.py:trigger_fraud_scoring] [fraud.py:retrain_model_endpoint] [fraud.py:list_fraud_scores] [fraud.py:get_fraud_score] [fraud.py:update_fraud_status] [fraud.py:fraud_summary]
- `/api/ai` takes question generation and branch suggestion requests. [ai.py:generate_ai_questions] [ai.py:suggest_ai_branch_logic]
- `/api/analytics` provides a dashboard, export trigger and status, and Parquet-backed summary, answer distribution, numeric summary, trends, missingness, completion, and cross-tabs. [analytics.py:dashboard] [analytics.py:parquet_export] [analytics.py:parquet_status] [analytics.py:parquet_summary] [analytics.py:parquet_answer_distribution] [analytics.py:parquet_numeric_summary] [analytics.py:parquet_trend] [analytics.py:parquet_missing] [analytics.py:parquet_completion] [analytics.py:parquet_cross_tab]

- Workspace creation is restricted to platform administrators; workspace administrators issue expiring invitations for organization or enumerator roles. Acceptance consumes a token once. [workspaces.py:create_workspace] [workspaces.py:invite_member] [workspaces.py:accept_invitation]
- Release status and approval use `/api/anonymization-runs/{run_id}/release` and `/release/approve`. [anonymization.py:get_release_status] [anonymization.py:approve_release]

## Invariants

- Routes with `require_role("admin")` admit admin and organization users. Submission and detail routes using `get_current_user` require an authenticated user. Public survey routes use the collector token and check that the collector is active, within its response limit, and unexpired. [../auth.py:require_role] [../auth.py:get_current_user] [responses.py:submit_response] [responses.py:get_response_detail] [public_survey.py:_get_active_collector]
- Admin and organization users list all surveys in their workspace. Other callers list active surveys in their workspace with no closed enumerator collector. Survey creation also creates an active `enumerator_app` collector. [surveys.py:list_surveys] [surveys.py:create_survey]
- Authenticated submission requires an active survey and rejects a closed enumerator collector. Enumerators must provide available GPS with latitude and longitude. Public submissions have a null enumerator ID. [responses.py:submit_response] [public_survey.py:submit_public_response]
- Branch-rule replacement validates that the endpoints belong to the same survey. Deleting a collector closes it when responses exist and deletes it when there are none. [surveys.py:save_branch_rules] [collectors.py:delete_collector]
- Dataset mappings assign exactly one allowed role to every column and allow at most one latitude and one longitude mapping. Purge rejects queued or running anonymization jobs. [datasets.py:save_column_mapping] [datasets.py:ALLOWED_ROLES] [datasets.py:purge_dataset]
- Anonymization run creation requires `k_threshold >= 2`. Survey runs need at least one response. Dataset runs need `ready` status and at least one quasi-identifier. Paginated results are available for completed or failed runs. [anonymization.py:create_anonymization_run] [anonymization.py:create_dataset_anonymization_run] [anonymization.py:get_anonymization_results]
- The per-run CSV or JSON download requires a completed run, eligible rows meeting k and optional l, and independent administrator approval of the current fingerprint. Downloads exclude suppressed and failed-redaction rows and record audit events. [anonymization.py:download_anonymization_results]
- The dataset demo accepts `0 < epsilon <= 20`. It requires an unpurged dataset with raw rows and mappings that include at least one chartable `quasi_identifier` or `sensitive` column. [datasets.py:SyntheticDemoRequest] [datasets.py:synthetic_demo]
- Fraud review accepts `pending`, `reviewed`, `confirmed_fraud`, and `dismissed`. Survey-specific Parquet handlers check survey existence. Cross-tabs require two distinct questions belonging to that survey. [fraud.py:update_fraud_status] [../workspace_access.py:require_survey] [analytics.py:parquet_cross_tab]

## Side Effects

- Both submission paths commit response, answers, and analytics outbox entry together, then attempt to enqueue fraud scoring and analytics export. Question changes mark export rows pending in the mutation transaction and can dispatch an export after commit. [responses.py:submit_response] [public_survey.py:submit_public_response] [surveys.py:add_question] [surveys.py:update_question] [surveys.py:delete_question]
- Dataset upload stores raw rows and returns the first 20 in a preview. Purge deletes raw rows and mappings and updates the retained dataset metadata. [datasets.py:upload_dataset] [datasets.py:purge_dataset]
- Anonymization creation commits run metadata, attempts Redis tracking, then dispatches Celery. Running job status can read live Redis progress. Fraud triggers submit Celery retraining tasks. [anonymization.py:create_anonymization_run] [anonymization.py:create_dataset_anonymization_run] [anonymization.py:_live_processed_count] [fraud.py:trigger_fraud_scoring] [fraud.py:retrain_model_endpoint]
- AI handlers call the text generation service. The Parquet export endpoint can process an outbox batch synchronously. [ai.py:generate_ai_questions] [ai.py:suggest_ai_branch_logic] [analytics.py:parquet_export]

## Verification

Run `uv run python -m pytest` from `backend` with the [test environment](../../README.md#verification).

- Authenticated submissions accept `submission_id`, `collected_by`, and `definition_fingerprint`. Matching retries return the saved response without duplicating answers, analytics checkpoints, or job dispatch; changed bodies and changed survey definitions return 409. [responses.py:submit_response]
- `/api/anonymization-runs/{run_id}/review` returns paginated original/processed comparisons to workspace administrators with `Cache-Control: no-store`. POST to `/review/{row_id}` accepts review, flag, mask, and exclude actions with an optimistic revision and required note. Every action invalidates export approval; masking requires a subsequent review. Export and approval require complete row review. [redaction_review.py:list_review] [redaction_review.py:review_row] [anonymization.py:approve_release]
