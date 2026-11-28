# SurveyGuard backend application

## Overview

Holds the backend's application settings, request schemas, authentication and database dependencies, and Celery configuration.

## Interface

- `get_settings` returns cached environment-backed settings. `engine`, `SessionLocal`, `Base`, and `get_db` provide SQLAlchemy access for routes, models, and tasks. [config.py:Settings] [config.py:get_settings] [database.py:engine] [database.py:SessionLocal] [database.py:Base] [database.py:get_db]
- `hash_password`, `verify_password`, `create_access_token`, and `decode_access_token` support authentication. `get_current_user` and `require_role` are route dependencies. [auth.py:hash_password] [auth.py:verify_password] [auth.py:create_access_token] [auth.py:decode_access_token] [auth.py:get_current_user] [auth.py:require_role]
- Shared Pydantic schemas cover login, surveys and questions, public and authenticated submissions, collectors, fraud, AI requests, anonymized records, and dashboard statistics. [schemas.py:LoginRequest] [schemas.py:SurveyDetail] [schemas.py:QuestionCreate] [schemas.py:PublicResponseSubmission] [schemas.py:ResponseSubmission] [schemas.py:CollectorOut] [schemas.py:FraudScoreResponse] [schemas.py:AIGenerateRequest] [schemas.py:BranchSuggestionRequest] [schemas.py:AnonymizedRecordResponse] [schemas.py:DashboardStats]
- Collector writes use `CollectorCreate` and `CollectorUpdate`. Public survey loads return `PublicSurveyOut`. Both submission models use `AnswerSubmission` and `QuestionTimingInput`, and the authenticated response detail includes `AnswerResponse` entries. [schemas.py:CollectorCreate] [schemas.py:CollectorUpdate] [schemas.py:PublicSurveyOut] [schemas.py:AnswerSubmission] [schemas.py:QuestionTimingInput] [schemas.py:ResponseDetail] [schemas.py:AnswerResponse]
- `celery_app` registers analytics, anonymization, and fraud task modules. `seed_db` prepares demo data through `python -m app.seed`. [celery_app.py:celery_app] [seed.py:seed_db]
- [HTTP routers](./routers/README.md) expose the application. [API compatibility imports](./api/README.md) re-export dataset routes. [routers/responses.py:router] [api/routes/datasets.py:router]
- [Database models](./models/README.md) define stored records. [Services](./services/README.md) implement the data-processing workflows. [models/__init__.py:Survey] [services/analytics/service.py:process_pending_outbox] [services/anonymization/tasks.py:start_anonymization_run] [services/fraud_detection/tasks.py:score_new_response]

- Resource dependencies scope surveys, datasets, and runs to the authenticated workspace. Schema upgrades run through the explicit release command. [workspace_access.py:require_survey] [workspace_access.py:require_dataset] [workspace_access.py:scoped_runs] [schema_upgrade.py:upgrade_schema]

## Invariants

- `get_db` closes its session when the dependency finishes. JWTs use HS256 and an expiration, and authenticated requests resolve the cookie subject against a current user row. The admin role dependency also accepts the organization role. [database.py:get_db] [auth.py:create_access_token] [auth.py:decode_access_token] [auth.py:get_current_user] [auth.py:require_role]
- Celery uses Redis for the broker and result backend, UTC, JSON serialization, late acknowledgments, and one prefetched task per worker process. [celery_app.py:celery_app]

## Side Effects

- Settings read the environment and `.env`. Authentication looks up the token's user through SQLAlchemy. [config.py:Settings] [auth.py:get_current_user]
- Running `seed_db` creates missing tables, adds demo users and surveys when missing, and seeds responses and runs initial fraud scoring when the response table is empty. [seed.py:seed_db]

## Verification

Run `uv run python -m pytest` from `backend` with the [test environment](../README.md#verification).

- Offline submissions use a survey-definition fingerprint to detect changed questions and branching. The fingerprint is a conflict guard, not survey versioning. [submission_identity.py:survey_fingerprint]
