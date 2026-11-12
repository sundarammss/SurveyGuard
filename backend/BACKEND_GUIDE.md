# SurveyGuard Backend — File & Module Guide

> **Scope:** This document explains every meaningful file and package under `backend/`.
> It reflects the code in this repository, not an older design. For deeper dives see:
>
> - [`ANALYTICS.md`](ANALYTICS.md) — Parquet + DuckDB analytics pipeline
> - [`../ARCHITECTURE.md`](../ARCHITECTURE.md) — whole-system architecture
> - [`../DATABASE_SCHEMA.md`](../DATABASE_SCHEMA.md) — database schema reference

---

## 1. At a Glance

| Item | Value |
|---|---|
| Framework | FastAPI (Python 3.14+) |
| API entry point | `main.py` → `app = FastAPI(...)` |
| ORM | SQLAlchemy 2.0 declarative |
| Database | MySQL 8.x via PyMySQL |
| Async jobs | Celery + Redis |
| Auth | bcrypt passwords + JWT (HS256) in an `access_token` httpOnly cookie |
| ML | scikit-learn `IsolationForest` (in-process) |
| LLM | LiteLLM → OpenRouter |
| Privacy | k-anonymity, l-diversity, Presidio PII redaction, OpenDP differential privacy |
| Analytics | MySQL transactional outbox → PyArrow Parquet → DuckDB |
| Package manager | `uv` (`pyproject.toml` + `uv.lock`) |

### Runtime processes

```text
Browser / SPA
     │ HTTP + cookie
     ▼
FastAPI API process (uvicorn, port 8000)
     ├── MySQL                 (SQLAlchemy sessions)
     ├── Redis                 (Celery broker/result backend + progress keys)
     ├── Presidio Analyzer     (HTTP, PII detection)
     ├── Presidio Anonymizer   (HTTP, PII replacement)
     ├── OpenRouter            (LLM via LiteLLM)
     └── IsolationForest       (in-process, per-survey pickle models)

Celery worker process
     ├── MySQL
     ├── Redis
     ├── Presidio Analyzer/Anonymizer
     └── shared filesystem: app/models_dir + data/analytics
```

---

## 2. Layering and Request Flow

The backend is a **layered monolith**. There is no separate repository layer; SQLAlchemy queries live directly in routers and services.

```text
HTTP request
   │
   ▼
Router            app/routers/*.py
   │  parses path/query/body, enforces auth dependencies
   ▼
Service / inline  app/services/*.py  (business logic, ML, HTTP clients)
   │
   ▼
SQLAlchemy models app/models/*.py
   │
   ▼
MySQL
```

Common FastAPI dependencies:

| Dependency | File | Purpose |
|---|---|---|
| `get_db()` | `app/database.py` | Yields a request-scoped `Session`, always closed afterwards |
| `get_current_user()` | `app/auth.py` | Reads `access_token` cookie, decodes JWT, loads `User` |
| `require_role("admin")` | `app/auth.py` | Role guard; `admin` also permits `organization` |

Background work is always dispatched **after** the DB transaction commits, and enqueue failures are non-fatal (rows remain for a later retry).

---

## 3. Directory Map

```text
backend/
├── main.py                     # FastAPI app, lifespan migrations, router registration
├── pyproject.toml              # Dependencies + project metadata
├── uv.lock                     # Locked dependency graph
├── alembic.ini                 # Alembic configuration
├── Dockerfile                  # uv-based API/worker image
├── README.md                   # Short backend quick start
├── ANALYTICS.md                # Analytics pipeline design and operations
├── .env                        # Local secrets/config (never commit)
├── .python-version             # 3.14
├── .gitignore / .dockerignore  # Ignore rules
│
├── app/
│   ├── __init__.py             # Package marker
│   ├── config.py               # Pydantic Settings (environment)
│   ├── database.py             # Engine, SessionLocal, Base, get_db
│   ├── auth.py                 # bcrypt, JWT, current-user and role dependencies
│   ├── celery_app.py           # Celery application + task module registration
│   ├── schemas.py              # Shared Pydantic request/response models
│   ├── seed.py                 # Demo users, surveys, responses, initial scoring
│   │
│   ├── api/                    # Backward-compatible import shim
│   │   ├── __init__.py
│   │   └── routes/
│   │       ├── __init__.py
│   │       └── datasets.py     # Re-exports app.routers.datasets
│   │
│   ├── models/                 # SQLAlchemy ORM entities
│   │   ├── __init__.py         # Core models + imports for all tables
│   │   ├── dataset.py          # External dataset tables
│   │   └── analytics.py        # Analytics outbox table
│   │
│   ├── routers/                # HTTP endpoints
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   ├── surveys.py
│   │   ├── responses.py
│   │   ├── ai.py
│   │   ├── fraud.py
│   │   ├── anonymization.py
│   │   ├── analytics.py
│   │   ├── datasets.py
│   │   ├── collectors.py
│   │   └── public_survey.py
│   │
│   ├── services/               # Business logic / integrations
│   │   ├── __init__.py
│   │   ├── ai_service.py
│   │   ├── fraud_service.py            # Legacy synchronous scoring
│   │   ├── anonymization_service.py    # Legacy synchronous anonymization
│   │   ├── anonymization/              # Current async anonymization package
│   │   │   ├── __init__.py
│   │   │   ├── tasks.py
│   │   │   ├── generalizers.py
│   │   │   └── pii_engine.py
│   │   ├── dataset/
│   │   │   ├── __init__.py
│   │   │   └── upload.py
│   │   ├── synthetic_demo/
│   │   │   ├── __init__.py
│   │   │   └── noise_mechanism.py
│   │   ├── analytics/
│   │   │   ├── __init__.py
│   │   │   ├── export.py
│   │   │   ├── service.py
│   │   │   ├── queries.py
│   │   │   └── tasks.py
│   │   └── fraud_detection/
│   │       ├── __init__.py
│   │       ├── features.py
│   │       ├── model.py
│   │       ├── tasks.py
│   │       └── evaluation/
│   │           ├── __init__.py
│   │           ├── harness.py
│   │           ├── injectors.py
│   │           └── synthetic_clean_data.py
│   │
│   └── models_dir/             # Persisted IsolationForest pickles (runtime data)
│
├── scripts/
│   ├── add_sample_responses.py # Deterministic sample data for analytics demos
│   └── evaluate_fraud_detection.py  # Fraud evaluation harness CLI
│
├── tests/                      # pytest suite
│   ├── __init__.py
│   ├── test_anonymization_pipeline.py
│   ├── test_dataset_anonymization_pipeline.py
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── test_analytics_parquet.py
│   │   ├── test_collectors.py
│   │   ├── test_datasets_router.py
│   │   └── test_public_survey.py
│   └── services/
│       ├── __init__.py
│       ├── test_analytics_pipeline.py
│       ├── test_dataset_upload.py
│       ├── test_generalizers.py
│       ├── test_noise_mechanism.py
│       ├── test_pii_engine.py
│       └── fraud_detection/
│           ├── test_features.py
│           ├── test_features_public.py
│           ├── test_model.py
│           └── evaluation/
│               ├── test_harness.py
│               ├── test_injectors.py
│               └── test_synthetic_clean_data.py
│
├── alembic/
│   ├── env.py                  # Alembic environment; uses app Settings + Base.metadata
│   ├── README                  # Generic Alembic note
│   ├── script.py.mako          # Migration template
│   └── versions/
│       ├── 32d717c89bd6_add_anonymization_tables.py
│       ├── 45e818d91f21_add_dataset_upload_tables.py
│       └── a5f3c1d2e894_add_analytics_outbox.py
│
├── data/analytics/             # Published Parquet generations (runtime data)
├── evaluation_reports/         # JSON output from the fraud harness (runtime data)
├── .venv/                      # Local virtualenv (generated)
├── __pycache__/                # Bytecode (generated)
└── .pytest_cache/              # pytest state (generated)
```

---

## 4. Root-Level Files

| File / folder | What it does |
|---|---|
| `main.py` | Creates the FastAPI app, configures CORS, registers all routers, runs startup tasks. |
| `pyproject.toml` | Declares Python ≥3.14 and runtime/test dependencies (FastAPI, SQLAlchemy, Celery, pandas, scikit-learn, OpenDP, DuckDB, PyArrow, LiteLLM, etc.). |
| `uv.lock` | Exact resolved dependency versions; used by `uv sync` and the Docker build. |
| `alembic.ini` | Alembic config; `env.py` overrides the URL from application settings. |
| `Dockerfile` | Builds one image for both API and worker: installs dependencies with `uv sync --frozen`, copies source, runs uvicorn. |
| `.dockerignore` | Excludes `.env`, `.venv`, tests, reports, and model pickles from the image. |
| `.gitignore` | Ignores Python caches, virtualenvs, and `.env`. |
| `.python-version` | Pins Python 3.14 for uv. |
| `README.md` | Short backend quick start; defers to the root README. |
| `ANALYTICS.md` | Detailed analytics pipeline design, reliability semantics, data model, privacy rules, endpoints, and limitations. |
| `.env` | Local environment values (DB URL, JWT secret, Redis, Presidio, OpenRouter key). **Contains secrets — never commit or share.** |
| `data/analytics/` | Runtime output root for published Parquet files, organized as `surveys/survey_id=<id>/current/...`. Created by the exporter. |
| `evaluation_reports/` | Runtime output of `scripts/evaluate_fraud_detection.py` (`eval_<survey>_<timestamp>.json`). |
| `app/models_dir/` | Runtime storage for trained per-survey IsolationForest `.pkl` files. Mounted as a Docker volume in Compose. |
| `.venv/`, `__pycache__/`, `.pytest_cache/` | Generated local artifacts; not source. |

### `main.py` in detail

1. Defines an async `lifespan` context manager.
2. Calls `Base.metadata.create_all()` for prototype convenience.
3. Runs idempotent, MySQL-specific schema patches that `create_all()` cannot do:
   - adds `anonymized_responses.dataset_row_id` plus its unique index,
   - adds response paradata columns (`gps_start_*`, `gps_end_*`, `gps_available`, `total_duration_ms`, `question_timings_json`),
   - creates `survey_collectors`,
   - adds `responses.collector_id` and `responses.respondent_session_id`,
   - makes `responses.enumerator_id` nullable,
   - backfills one `enumerator_app` collector per survey with legacy responses.
4. Registers custom Presidio recognizers (employee ID, passport); failure is non-fatal.
5. Adds `CORSMiddleware` with credentials enabled.
6. Includes routers: auth, surveys, ai, responses, fraud, anonymization, analytics, datasets (both prefixes), collectors, public survey.
7. Exposes `GET /` health/message endpoint.
8. Supports `python main.py` (uvicorn with reload).

> The startup patches make the app self-healing for older databases, but Alembic is still the formal migration path.

---

## 5. Application Core

### `app/config.py` — Settings

A `pydantic-settings` `BaseSettings` class, cached with `lru_cache`. Values come from environment variables or `backend/.env`.

| Setting | Default | Used by |
|---|---|---|
| `DATABASE_URL` | local MySQL URL | SQLAlchemy engine, Alembic |
| `SECRET_KEY` | dev placeholder | JWT signing |
| `LLM_MODEL` | OpenRouter model id | AI service |
| `LLM_API_KEY` (env `OPENROUTER_API_KEY`) | empty | AI service |
| `LLM_API_BASE` | `https://openrouter.ai/api/v1` | Reserved for gateway configuration |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | JWT expiry |
| `CORS_ORIGINS` | `["http://localhost:5173"]` | CORS middleware |
| `REDIS_URL` | `redis://localhost:6379/0` | Celery + anonymization progress |
| `PRESIDIO_ANALYZER_URL` | `http://localhost:5002` | PII detection |
| `PRESIDIO_ANONYMIZER_URL` | `http://localhost:5001` | PII replacement |
| `ANALYTICS_DATA_DIR` | `data/analytics` | Parquet publisher/reader |
| `ANALYTICS_EXPORT_BATCH_SIZE` | `2000` | Outbox rows per export run |
| `ANALYTICS_EXPORT_MAX_ATTEMPTS` | `5` | Retry cap before `failed` |
| `ANALYTICS_EXPORT_STALE_MINUTES` | `10` | Reclaim crashed `processing` claims |

`FRONTEND_URL` is **not** in `Settings`; `app/routers/collectors.py` reads it directly from `os.environ` when building public share URLs (default `http://localhost:5173`).

### `app/database.py` — Database plumbing

- `engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)`
- `SessionLocal = sessionmaker(autocommit=False, autoflush=False)`
- `Base = declarative_base()`
- `get_db()` yields a session and closes it in `finally`.

Celery tasks do **not** use `get_db()`; they create their own `SessionLocal()` and close it themselves.

### `app/auth.py` — Authentication and authorization

| Function | Purpose |
|---|---|
| `hash_password` / `verify_password` | bcrypt hashing and checking |
| `create_access_token` | HS256 JWT with `sub` (user ID), `role`, and `exp` |
| `decode_access_token` | Validates signature/expiry; raises 401 on failure |
| `get_current_user` | Reads the `access_token` httpOnly cookie, decodes it, loads the user |
| `require_role(role)` | Dependency factory; `admin` implicitly allows `organization` |

The login router sets the cookie; the frontend never handles the raw JWT.

### `app/celery_app.py` — Celery application

- Broker and result backend both use `REDIS_URL`.
- Registers task modules:
  - `app.services.anonymization.tasks`
  - `app.services.fraud_detection.tasks`
  - `app.services.analytics.tasks`
- Reliability settings: `task_acks_late`, `task_reject_on_worker_lost`, `worker_prefetch_multiplier=1`.
- Time limits: 300 s hard, 240 s soft.
- JSON serialization, UTC, 1-hour result expiry.

Start the worker with:

```bash
celery -A app.celery_app worker --loglevel=info
```

### `app/schemas.py` — Shared Pydantic models

Grouped by domain:

| Group | Models |
|---|---|
| Auth | `LoginRequest`, `UserResponse` |
| Surveys | `SurveyCreate`, `SurveyResponse`, `SurveyDetail` |
| Questions | `QuestionCreate`, `QuestionResponse` |
| Branching | `BranchRuleCreate`, `BranchRuleResponse` |
| Responses | `AnswerSubmission`, `QuestionTimingInput`, `ResponseSubmission`, `AnswerResponse`, `ResponseResponse`, `ResponseDetail` |
| Fraud | `FraudScoreResponse`, `FraudUpdateRequest` |
| AI | `AIGenerateRequest`, `QuestionCandidate`, `QuestionSummary`, `BranchSuggestionRequest`, `BranchConditionSuggestion`, `BranchSuggestion` |
| Legacy anonymization | `AnonymizedRecordResponse` |
| Dashboard | `DashboardStats` |
| Collectors | `CollectorCreate`, `CollectorUpdate`, `CollectorOut` |
| Public survey | `PublicResponseSubmission`, `PublicSurveyOut` |

Routers may also define endpoint-local Pydantic models (for example `AnonymizationRunRequest` in `routers/anonymization.py`, and `DatasetMappingRequest` / `SyntheticDemoRequest` in `routers/datasets.py`).

### `app/seed.py` — Demo data seeder

Run with `python -m app.seed`. It creates:

- admin `admin@surveyguard.org` / `admin123`
- organization `org@surveyguard.org` / `org123`
- five enumerators (`priya@…`, `david@…`, etc.) / `pass123`
- three surveys (water & sanitation, agriculture, community health)
- questions and branch rules for the water survey
- 50 sample responses with a few deliberately anomalous patterns
- initial fraud scores using the legacy synchronous scorer

The seeder is idempotent by email/title checks. **Demo passwords are for local development only.**

### `app/api/` — Compatibility shim

`app/api/routes/datasets.py` only re-exports `router` and `alias_router` from `app/routers/datasets.py`. This keeps older imports working; new code should import from `app.routers.datasets`.

### Package `__init__.py` files

All are markers or short docstrings. `app/models/__init__.py` is the exception: it defines the core ORM classes and re-exports `UploadedDataset`, `UploadedDatasetRow`, `DatasetColumnMapping`, and `AnalyticsOutbox`, so importing from `app.models` registers every table with `Base.metadata`.

---

## 6. Data Models (`app/models/`)

### `app/models/__init__.py`

| Model | Table | Key fields | Relationships / notes |
|---|---|---|---|
| `User` | `users` | `id`, `name`, `email` (unique), `password_hash`, `role` | Creates surveys; submits responses. Roles: `admin`, `organization`, `enumerator`. |
| `Survey` | `surveys` | `id`, `title`, `description`, `created_by`, `created_at`, `is_active` | Questions (ordered, cascade delete), branch rules, responses, collectors. |
| `Question` | `questions` | `id`, `survey_id`, `text`, `type`, `options_json`, `order`, `ai_generated`, `validation_status` | Types: `single_select`, `multi_select`, `free_text`. |
| `BranchRule` | `branch_rules` | `id`, `survey_id`, `from_question_id`, `condition_json`, `to_question_id` | Two FKs to `questions`; condition is a JSON string (`operator` + `value`). |
| `Response` | `responses` | `id`, `survey_id`, `enumerator_id` (nullable), `collector_id`, `respondent_session_id`, `submitted_at`, `duration_seconds`, `gps_lat/lng` | Paradata: `gps_start_*`, `gps_end_*`, `gps_available`, `total_duration_ms`, `question_timings_json`. Has answers, one fraud score, one legacy anonymized record. |
| `Answer` | `answers` | `id`, `response_id`, `question_id`, `value`, `answer_duration_seconds` | One row per answered question. |
| `FraudScore` | `fraud_scores` | `id`, `response_id` (unique), `score`, `features_json`, `explanation`, `status` | Statuses: `pending`, `reviewed`, `confirmed_fraud`, `dismissed`. |
| `AnonymizedRecord` | `anonymized_records` | `id`, `response_id`, `generalized_fields_json`, `risk_metric` | Output of the **legacy synchronous** anonymizer. |
| `AnonymizationRun` | `anonymization_runs` | `id`, `survey_id` (nullable), `source_type`, `dataset_id` (nullable), `status`, `k_threshold`, `l_diversity_threshold`, `progress_pct`, `total_records`, `processed_records`, `started_at`, `completed_at`, `error_message`, `created_by`, `created_at` | One Celery job. Source types: `survey_response`, `uploaded_dataset`. |
| `AnonymizedResponse` | `anonymized_responses` | `id`, `run_id`, `original_response_id` (nullable), `dataset_row_id` (nullable), `anonymized_payload`, `equivalence_class_key`, `created_at` | Current async pipeline output. Unique constraints `(run_id, original_response_id)` and `(run_id, dataset_row_id)`. `equivalence_class_key` is indexed for k-anonymity grouping. |
| `SurveyCollector` | `survey_collectors` | `id`, `survey_id`, `collector_type`, `status`, `public_token` (unique), `response_limit`, `expires_at`, `created_at`, `created_by` | Types: `enumerator_app`, `public_link`; statuses: `active`, `closed`. |

### `app/models/dataset.py`

| Model | Table | Purpose |
|---|---|---|
| `UploadedDataset` | `uploaded_datasets` | Metadata for a CSV/Excel upload: filename, uploader, row count, column names (JSON), status (`pending_mapping`, `ready`, `purged`), timestamps. |
| `UploadedDatasetRow` | `uploaded_dataset_rows` | Raw pre-anonymization row as JSON (`raw_data`), with `row_index`. Deleted on purge. |
| `DatasetColumnMapping` | `dataset_column_mappings` | One row per column role assignment (see role list in §8.6). |

### `app/models/analytics.py`

`AnalyticsOutbox` (`analytics_outbox`) is the transactional-outbox queue for the Parquet pipeline:

- `response_id` is **unique but has no FK** — the outbox is a producer-side queue; survey deletion is handled by retention sweeps.
- Status lifecycle: `pending → processing → processed`; failures go back to `pending` or become `failed`; deleted surveys become `deleted`.
- `attempts`, `last_attempted_at`, `error_message`, `processed_at` support retry/checkpoint semantics.
- Index `(status, last_attempted_at)` supports bounded claim queries.

### Table relationship summary

```text
users ──< surveys ──< questions
  │          │            └──< answers
  │          ├──< branch_rules
  │          ├──< responses ──< answers
  │          │        ├──1:1 fraud_scores
  │          │        ├──1:1 anonymized_records          (legacy)
  │          │        └──< anonymized_responses          (async, nullable FK)
  │          └──< survey_collectors ──< responses
  │
  ├──< uploaded_datasets ──< uploaded_dataset_rows
  │                    └──< dataset_column_mappings
  │
  └──< anonymization_runs ──< anonymized_responses
```

---

## 7. Routers (`app/routers/`)

| Router | Prefix | Auth | Responsibility |
|---|---|---|---|
| `auth.py` | `/api/auth` | Public login; cookie for `/me` | Login/logout/current user |
| `surveys.py` | `/api/surveys` | Mixed | Survey and question CRUD, branch rules |
| `responses.py` | `/api` | Enumerator/admin | Response submission and listing |
| `ai.py` | `/api/ai` | Admin | LLM question/branch generation |
| `fraud.py` | `/api/fraud` | Admin (one endpoint any user) | Fraud scoring, review, summary |
| `anonymization.py` | `/api` | Admin | Async anonymization runs + legacy sync endpoints |
| `analytics.py` | `/api/analytics` | Admin | SQL dashboard metrics + Parquet/DuckDB analytics |
| `datasets.py` | `/api/datasets` and `/datasets` | Admin | Upload, mapping, purge, download, DP demo |
| `collectors.py` | `/api` | Admin | Collector CRUD and public links |
| `public_survey.py` | `/api/public` | None | Unauthenticated survey view/submission |

### 7.1 `auth.py`

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/auth/login` | Verify email/password, set `access_token` httpOnly cookie |
| `POST` | `/api/auth/logout` | Clear the cookie |
| `GET` | `/api/auth/me` | Return the authenticated user |

### 7.2 `surveys.py`

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/surveys/` | Admin/org sees all; enumerator sees active surveys whose `enumerator_app` collector is not closed |
| `POST` | `/api/surveys/` | Create survey and its default `enumerator_app` collector |
| `GET` | `/api/surveys/{survey_id}` | Survey detail with questions + branch rules |
| `POST` | `/api/surveys/{survey_id}/questions` | Add question |
| `PUT` | `/api/surveys/{survey_id}/questions/{question_id}` | Update question |
| `DELETE` | `/api/surveys/{survey_id}/questions/{question_id}` | Delete question, its branch rules, and its answers |
| `POST` | `/api/surveys/{survey_id}/branch-rules` | Replace all rules (validates both question IDs belong to the survey) |
| `GET` | `/api/surveys/{survey_id}/branch-rules` | List rules |

Question mutations call `mark_survey_pending()` and queue an analytics re-export when previously processed outbox rows were re-flagged.

### 7.3 `responses.py`

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/surveys/{survey_id}/responses` | Submit answers + paradata. Enumerators must provide GPS. Creates `Response` + `Answer` rows, an outbox row, then queues fraud scoring and analytics export. |
| `GET` | `/api/surveys/{survey_id}/responses` | Admin list of responses (LEFT JOIN includes public respondents with no enumerator) |
| `GET` | `/api/responses/{response_id}` | Response detail with answer text and enumerator name |

### 7.4 `ai.py`

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/ai/generate-questions` | Generate validated question candidates from a topic |
| `POST` | `/api/ai/suggest-branch-logic` | Suggest forward-only branch rules from question summaries |

### 7.5 `fraud.py`

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/fraud/score/{survey_id}` | Queue `retrain_fraud_model` for a survey |
| `POST` | `/api/fraud/retrain?survey_id=` | Queue retraining (survey-specific or global) |
| `GET` | `/api/fraud/scores` | List scores; filters `survey_id`, `status`, `min_score` |
| `GET` | `/api/fraud/scores/{score_id}` | Score detail (any authenticated user) |
| `PATCH` | `/api/fraud/scores/{score_id}` | Set review status |
| `GET` | `/api/fraud/summary` | Per-enumerator score arrays for charts |

> The router imports `score_survey_responses` from the legacy service but does not call it; current scoring runs through the Celery tasks in `app/services/fraud_detection/tasks.py`.

### 7.6 `anonymization.py`

**Current async endpoints**

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/surveys/{survey_id}/anonymization-runs` | Create a survey run (202); validates survey has responses and `k ≥ 2` |
| `POST` | `/api/datasets/{dataset_id}/anonymization-runs` | Create a dataset run; requires `status=ready` and at least one quasi-identifier |
| `GET` | `/api/surveys/{survey_id}/anonymization-runs` | All runs for a survey, newest first |
| `GET` | `/api/surveys/{survey_id}/anonymization-runs/latest` | Latest survey run |
| `GET` | `/api/anonymization-runs` | All runs (optional `status`, bounded `limit`) |
| `GET` | `/api/anonymization-runs/redis-queue` | Inspect Redis queue/progress keys |
| `GET` | `/api/anonymization-runs/{run_id}` | Run status; live processed count from Redis while running |
| `GET` | `/api/anonymization-runs/{run_id}/results` | Paginated anonymized payloads + `redaction_failed_count` |
| `GET` | `/api/anonymization-runs/{run_id}/download?format=csv\|json` | Download release |
| `GET` | `/api/surveys/{survey_id}/anonymized/download` | Download latest completed survey run |

> `redis-queue` is declared before `/{run_id}` so the literal path is not captured as an integer path parameter.

**Legacy synchronous endpoints**

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/surveys/{survey_id}/anonymize` | Run `anonymization_service.anonymize_responses()` inline |
| `GET` | `/api/surveys/{survey_id}/anonymized` | Legacy `AnonymizedRecord` rows |
| `GET` | `/api/surveys/{survey_id}/raw` | Raw responses, labeled `restricted` |
| `GET` | `/api/surveys/{survey_id}/anonymize/diff` | Before/after comparison |

### 7.7 `analytics.py`

**SQL aggregate endpoints**

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/analytics/dashboard` | Active surveys, responses, pending fraud reviews, latest legacy anonymized record |

**Parquet/DuckDB endpoints** (admin-only; aggregates only)

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/analytics/parquet/export` | Run one bounded outbox export synchronously (also a fallback when Celery is down) |
| `GET` | `/api/analytics/parquet/status/{survey_id}` | Outbox status counts + data availability |
| `GET` | `/api/analytics/parquet/summary/{survey_id}` | Submission/answer/question counts, first/last submission |
| `GET` | `/api/analytics/parquet/answer-distribution/{survey_id}/{question_id}` | Category counts; multi-select options exploded |
| `GET` | `/api/analytics/parquet/numeric-summary/{survey_id}/{question_id}` | Min/max/mean/std/percentiles |
| `GET` | `/api/analytics/parquet/trend/{survey_id}?days=30` | Recent daily trend (max 366 days) |
| `GET` | `/api/analytics/parquet/missing/{survey_id}` | Non-response per question (branch skips counted as missing) |
| `GET` | `/api/analytics/parquet/completion/{survey_id}` | Fully completed / partial / untouched counts, completion rate, answer-depth buckets |
| `GET` | `/api/analytics/parquet/cross-tab/{survey_id}?row_question_id=&col_question_id=` | Cross-tabulation of two categorical questions (option-level for multi-select; numeric/date/free-text excluded) |

The helper `_require_survey()` is an exposure boundary: analytics are never served for a deleted survey, even if stale files exist.

### 7.8 `datasets.py`

Mounted twice: `/api/datasets` (primary) and `/datasets` (alias router for legacy clients).

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/upload` | Parse CSV/XLSX/XLS (max 10,000 rows), store metadata + raw rows, return 20-row preview |
| `POST` | `/{dataset_id}/mapping` | Validate and replace all column-role mappings; sets status `ready` |
| `GET` | `/{dataset_id}` | Metadata + mappings |
| `GET` | `/` or `""` | Paginated dataset list |
| `DELETE` | `/{dataset_id}` | Purge raw rows/mappings; refuses if a run is queued/running; marks `purged` |
| `GET` | `/{dataset_id}/anonymized/download` | Latest completed run release |
| `POST` | `/{dataset_id}/synthetic-demo` | OpenDP noise comparison for chartable columns |

Allowed roles: `direct_identifier`, `quasi_identifier`, `sensitive`, `free_text`, `gps_lat`, `gps_lon`, `date`, `duration_seconds`, `ignore`. Mapping validation requires exactly one role per column and at most one `gps_lat`/`gps_lon`.

### 7.9 `collectors.py`

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/surveys/{survey_id}/collectors` | Create `enumerator_app` or `public_link`; public links get a random `secrets.token_urlsafe(32)` |
| `GET` | `/api/surveys/{survey_id}/collectors` | List collectors with live response counts and shareable URL |
| `PATCH` | `/api/collectors/{collector_id}` | Update status/limit/expiry |
| `DELETE` | `/api/collectors/{collector_id}` | Hard delete if no responses; otherwise soft-close |

Share URLs use `FRONTEND_URL` or `http://localhost:5173` and point to `/public/survey/{token}`.

### 7.10 `public_survey.py`

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/public/surveys/{public_token}` | None | Return minimal survey structure for an anonymous respondent |
| `POST` | `/api/public/surveys/{public_token}/responses` | None | Accept a public submission |

Collector validation checks: token exists, status `active`, not expired, and response limit not reached. Errors use distinct `code` values (`not_found`, `closed`, `expired`, `limit_reached`) so the frontend can show specific messages.

Public submissions set `enumerator_id = None`, GPS is optional, and the same fraud/analytics Celery tasks are queued.

> **Security gap (documented in the module):** no rate limiting, CAPTCHA, or bot detection. The public token is obscurity, not access control.

---

## 8. Services (`app/services/`)

### 8.1 `ai_service.py` — LLM integration

Uses LiteLLM to call OpenRouter.

- `generate_questions(topic, n, question_type)`:
  - builds a strict JSON prompt,
  - extracts JSON from the model response with a regex,
  - validates each candidate (`validate_question`): minimum length, MCQ option count, leading phrases,
  - returns `QuestionCandidate` objects with `validation_status` and notes.
- `suggest_branch_logic(questions)`:
  - sends question IDs/types/options,
  - parses a JSON array,
  - rejects unknown IDs, self-loops, backward jumps, invalid operators, and empty values,
  - returns `BranchSuggestion` objects.
- Requires `OPENROUTER_API_KEY` starting with `sk-or-v1-`; reads the key fresh from the environment on each call to avoid `lru_cache` staleness.

### 8.2 `fraud_detection/` — Current fraud pipeline

#### `features.py`

Pure feature functions with optional DB session or in-memory population:

| Feature | Meaning |
|---|---|
| `duration_zscore` | Z-score of duration vs the enumerator's own history; falls back to global population when the enumerator has <10 responses or is `None` (public respondent) |
| `gps_deviation` | Haversine km from the enumerator's historical GPS centroid; `None` for public respondents or unavailable GPS |
| `straightlining_score` | Proportion of consecutive MCQ answers with the same value (free text excluded) |
| `jaccard_duplicate_similarity` | Max Jaccard similarity against responses from **different** enumerators |
| `peer_deviation` | Mean `1 - proportion(answer)` across the respondent's answers vs the survey-wide distribution |

#### `model.py`

- `FEATURE_COLUMNS` = the five features above (`jaccard_similarity` is the model column name for duplicate similarity).
- `build_feature_matrix()` builds a DataFrame, handles public responses, and median-imputes missing values.
- `train_isolation_forest()` fits `IsolationForest(contamination, random_state, n_estimators=100)`.
- `score_responses()` uses `score_samples()` (continuous; more negative = more anomalous).
- `save_model()` / `load_model()` persist pickles under `app/models_dir/isolation_forest_survey_<id>.pkl` (or `_global.pkl`).
- Loading a missing survey model falls back to the global model.

#### `tasks.py`

| Task | Behavior |
|---|---|
| `score_new_response(response_id)` | Loads the survey model (or fits a baseline if absent), scores one response, upserts `FraudScore`, generates an explanation. Idempotent. Retries up to 3 times. |
| `retrain_fraud_model(survey_id=None)` | Rebuilds features for all responses (or one survey), retrains, saves the model, and upserts scores for every response. |

Explanations are human-readable strings based on thresholds (duration z-score, GPS > 5 km, straightlining > 0.5, Jaccard > 0.7, peer deviation > 0.5).

#### `evaluation/`

Synthetic fraud-injection harness used to measure detector quality.

- `injectors.py` — in-memory `MockResponse`/`MockAnswer`/`MockQuestion` dataclasses and injectors:
  - `inject_speeding` — compress durations,
  - `inject_gps_teleport` — move GPS ≥ N km from the centroid,
  - `inject_straightlining` — force identical MCQ choices,
  - `inject_duplicate` — copy answers from another response,
  - `inject_peer_deviation` — choose rare options,
  - `clone_response` — deep-enough copy for mutation.
- `synthetic_clean_data.py` — deterministic clean population generator; `load_or_generate_clean_responses()` uses real responses when at least 30 exist, otherwise synthetic data.
- `harness.py` — `run_evaluation()` injects a configured fraction of fraud types, trains/scores the model, ranks by anomaly score, and computes precision, recall, F1, precision@10/20/50, per-fraud-type recall, and top flagged IDs. Returns an `EvaluationReport` dataclass.

### 8.3 `fraud_service.py` — Legacy synchronous scoring

An older, self-contained implementation that computes five features, fits an `IsolationForest` on the fly per request, normalizes scores to 0–1, and writes `FraudScore` rows.

- Still used by `app/seed.py` for initial demo scores.
- Imported by `app/routers/fraud.py` but not called there.
- New code should use `app/services/fraud_detection/`.

### 8.4 `anonymization/` — Current async pipeline

#### `generalizers.py`

Pure, dependency-free functions:

| Function | Output |
|---|---|
| `generalize_gps(lat, lon, precision=1)` | Floors coordinates to 1 decimal (~11 km cell); `(None, None)` on invalid input |
| `bucket_duration(seconds, bucket_size_minutes=5)` | `"0-5 min"`, `"5-10 min"`, …; `"unknown"` for None/negative/non-numeric |
| `date_only(timestamp)` | Date object from datetime/date/ISO string |
| `bucket_numeric(value, bucket_size=10)` | `"20-30"`, `"-10-0"`, … |
| `compute_equivalence_key(record, quasi_identifiers)` | SHA-256 hex over sorted quasi-identifier values |

#### `pii_engine.py`

Presidio HTTP client plus deterministic India-specific regex redaction.

- `redact_free_text(text, _cache=None) -> (redacted, failed)`:
  1. POST to Presidio Analyzer,
  2. clean/filter overlapping entities,
  3. POST to Presidio Anonymizer,
  4. apply regex redactions,
  5. **fail closed** (`<REDACTION_UNAVAILABLE>`, `failed=True`) on any network/non-200/malformed response — never returns the original text.
- `apply_pattern_redactions()` covers URL, email, card (Luhn-checked), IPv4, PAN, Indian phone, Aadhaar, passport, driver license, DOB, employee ID, address, and textual dates.
- `clean_analyzer_results()` removes known non-PII survey answers, low-confidence persons, reclassifies street addresses, resolves overlapping spans, and corrects passport/driver-license confusion.
- `anonymize_column_value(col_name, val, _cache)` applies column-name-based rules first (DOB year, employee ID, Aadhaar, PAN, passport, driver license, name, email, phone, address), then falls back to Presidio. The cache guarantees identical values get identical pseudonyms within a batch.
- `register_custom_presidio_recognizers()` posts employee-ID and passport recognizers to the analyzer at startup; failure is non-fatal.

#### `tasks.py`

Celery pipeline:

```text
start_anonymization_run
   ├── load run + item IDs (responses or dataset rows)
   ├── chunk into 500-record batches
   └── chain(
         group(anonymize_batch for each chunk),
         compute_k_anonymity
       )
             │
             ├── if violations → coarsen_and_reprocess (up to 3 passes) → finalize_run
             └── else → finalize_run
```

| Task | Purpose |
|---|---|
| `mark_run_failed` | `link_error` callback; marks the run failed and stores the exception |
| `start_anonymization_run` | Sets status `running`, records total, dispatches batches |
| `anonymize_batch` | Generalizes/redacts one batch; idempotent via existing-row checks; increments Redis progress only for new rows; per-row insert fallback on unique conflicts |
| `compute_k_anonymity` | Groups by equivalence key, finds classes below `k`, checks l-diversity if configured, dispatches coarsening or finalization |
| `coarsen_and_reprocess` | Re-generalizes GPS (precision 1 → 0), then suppresses remaining violators (`equivalence_class_key = "SUPPRESSED"`); loops synchronously to avoid a race with finalization |
| `finalize_run` | Marks completed, syncs processed count from Redis, sets progress 100%, deletes the progress key |

Survey-response payloads contain generalized GPS, duration bucket, date, and redacted answers. Dataset payloads use column roles (see §8.6), numeric quasi-identifiers are bucketed into ranges, and direct identifiers are dropped.

Redis keys: `anon_run:<id>:processed` (live count), `anon_run:<id>:status`, and set `anon_runs:active`.

### 8.5 `anonymization_service.py` — Legacy synchronous anonymization

Implements the original inline k-anonymity flow used by the legacy endpoint:

- rounds GPS to one decimal,
- buckets duration,
- truncates timestamps to date,
- redacts free text through the same `redact_free_text()` used by the async pipeline,
- stores `AnonymizedRecord` rows,
- computes risk metric as `1 / group_size` over the generalized quasi-identifiers.

New work should use the async `anonymization/` package; the legacy path remains for backward compatibility and comparison endpoints.

### 8.6 `dataset/upload.py` — File parsing

- Accepts `.csv`, `.xlsx`, `.xls`; first Excel sheet only.
- Enforces max 10,000 rows.
- Rejects empty files, zero rows, zero columns, and unsupported extensions.
- Sanitizes column names (strips whitespace, names blanks `unnamed_column`, resolves duplicates with `_2`, `_3`, …).
- Converts pandas/numpy cells to JSON-safe Python values (NaN/NaT → `None`, timestamps → ISO strings, numpy numbers → Python numbers).

### 8.7 `synthetic_demo/noise_mechanism.py` — Differential privacy demo

Uses IBM OpenDP directly (contrib features enabled).

| Function | Mechanism |
|---|---|
| `add_laplace_noise(series, epsilon)` | Discrete Laplace; scale = `(max − min) / ε`; output clipped to original range; NaN preserved |
| `perturb_categorical(series, epsilon)` | k-Randomized Response; `P(keep) = e^ε / (e^ε + k − 1)` |
| `generate_noised_dataset(df, roles, epsilon)` | Drops `direct_identifier`; passes through free text/GPS/date/duration/ignore; noises numeric and categorical quasi-identifiers/sensitive columns independently |
| `compute_distribution_comparison(real, noised, ...)` | Chart-ready histogram/category counts for real vs. noised data |

Role sets: `NUMERIC_NOISEABLE_ROLES`, `CATEGORICAL_NOISEABLE_ROLES`, `DROP_ROLES`, `PASSTHROUGH_ROLES`.

**Limitation:** columns are noised independently; cross-column correlations are not preserved.

### 8.8 `analytics/` — Parquet + DuckDB pipeline

#### `export.py` — MySQL → Parquet

- Builds a **one-row-per-answer** analytical table with typed columns (`value_type`, `value_text`, `value_num`, `value_bool`, `value_date`, `value_json`).
- `parse_typed_value()` classifies literals as missing/numeric/boolean/date/choice/multi-choice/text; multi-select also gets normalized JSON.
- Redacts free text with Presidio (fail-closed) before writing; never reads GPS, enumerator identity, session IDs, durations, or timings.
- Computes `question_set_hash` (SHA-256 over ordered question definitions) and stamps `PARQUET_SCHEMA_VERSION = 3` in Arrow metadata.
- Writes three files per generation: `data.parquet`, `questions.parquet`, `responses.parquet` (submission snapshot including zero-answer responses).
- Publishes atomically: write to `gen-*` directory → fsync → swap `current` symlink with `os.replace`.
- Serializes publication/retention per survey with an `fcntl.flock` lock; keeps current + one previous generation.
- `delete_survey_files()` supports retention cleanup.

#### `service.py` — Outbox orchestration

| Function | Purpose |
|---|---|
| `claim_pending_outbox()` | Bounded claim of `pending`, stale `processing`, and retryable `failed` rows using `FOR UPDATE SKIP LOCKED`; marks `processing` and commits immediately |
| `add_outbox_row()` | Inserts the outbox row inside the submission transaction |
| `mark_survey_pending()` | Re-flags processed/failed rows after questionnaire changes and resets their retry budget |
| `enqueue_export()` | Queues one export batch after commit; non-fatal on failure |
| `sweep_orphaned_surveys()` | Deletes published files for surveys no longer in MySQL |
| `process_pending_outbox()` | Claims rows, rebuilds each affected survey on a fresh session, updates row statuses, returns a summary |

Retry policy: failures return rows to `pending` until `ANALYTICS_EXPORT_MAX_ATTEMPTS`, then mark `failed` with the error. Duplicate delivery is safe because claims are exclusive and publication is a deterministic full rebuild.

#### `queries.py` — DuckDB read layer

Every call opens a fresh in-memory read-only DuckDB connection and reads only through the `current` symlink.

| Function | Output |
|---|---|
| `has_published_data`, `survey_ids_with_data` | Availability checks |
| `submission_summary` | Response/answer/question counts, missing answers, first/last submission |
| `answer_distribution` | Category counts, answered response count, multi-select option counts |
| `numeric_summary` | min/max/mean/std/p25/p50/p75 |
| `response_trend` | Daily counts over the most recent `limit_days` |
| `missing_response_analysis` | Per-question answered counts and total responses |

Bounds: `MAX_CATEGORIES = 1000`, `MAX_TREND_POINTS = 366`. Missing published data raises `AnalyticsDataUnavailable`, which routers translate to 404.

#### `tasks.py`

`export_analytics_batch` is a thin Celery wrapper around `process_pending_outbox()`; it logs and re-raises so the broker can retry.

### 8.9 Active vs. legacy service map

| Concern | Active path | Legacy path |
|---|---|---|
| Fraud detection | `services/fraud_detection/` + Celery tasks | `services/fraud_service.py` (seed only) |
| Anonymization | `services/anonymization/` + Celery tasks | `services/anonymization_service.py` (legacy endpoints) |
| Analytics | `services/analytics/` (outbox + Parquet + DuckDB) | SQL aggregate endpoints in `routers/analytics.py` |
| Datasets | `services/dataset/` + `services/synthetic_demo/` | — |
| AI | `services/ai_service.py` | — |

---

## 9. Background Jobs

All tasks are registered by `app/celery_app.py`.

| Task | Module | Triggered by | Purpose |
|---|---|---|---|
| `score_new_response` | `fraud_detection/tasks.py` | Response submission (enumerator + public) | Score one response and upsert `FraudScore` |
| `retrain_fraud_model` | `fraud_detection/tasks.py` | `POST /api/fraud/score/{id}`, `POST /api/fraud/retrain` | Retrain survey/global model and refresh scores |
| `start_anonymization_run` | `anonymization/tasks.py` | Anonymization run creation endpoints | Start the batch pipeline |
| `anonymize_batch` | `anonymization/tasks.py` | `start_anonymization_run` | Generalize/redact one 500-row batch |
| `compute_k_anonymity` | `anonymization/tasks.py` | Batch group completion | Check k/l thresholds, dispatch coarsening/finalization |
| `coarsen_and_reprocess` | `anonymization/tasks.py` | k/l violations | Coarsen GPS, then suppress remaining violators |
| `finalize_run` | `anonymization/tasks.py` | Pipeline completion | Mark run completed and sync progress |
| `mark_run_failed` | `anonymization/tasks.py` | Celery `link_error` | Mark a run failed with the exception |
| `export_analytics_batch` | `analytics/tasks.py` | Response submission, question mutations, manual endpoint | Claim and publish one bounded outbox batch |

Enqueue calls from request handlers are wrapped in `try/except`; failure leaves durable outbox/pending state for a later run.

---

## 10. Scripts (`scripts/`)

### `add_sample_responses.py`

- Adds deterministic sample responses to an existing seeded survey.
- **MySQL only** — refuses SQLite/other engines.
- Default survey: `Household Water & Sanitation Survey`; default count: 25; default seed: 2026.
- Idempotent via `respondent_session_id = sample-response-<seed>-<n>`.
- Creates answers and an `AnalyticsOutbox` row for every response.
- CLI options: `--survey-id`, `--count`, `--seed`.

```bash
uv run python scripts/add_sample_responses.py --count 50 --seed 42
```

### `evaluate_fraud_detection.py`

- CLI for the synthetic fraud injection harness.
- Options: `--survey-id`, `--injection-rate`, `--seed`, `--contamination`.
- Connects to MySQL if available; otherwise the harness falls back to a synthetic population.
- Prints precision, recall, F1, precision@k, and per-fraud-type recall.
- Writes a full JSON report to `evaluation_reports/eval_<survey>_<timestamp>.json`.

```bash
uv run python scripts/evaluate_fraud_detection.py --survey-id 1 --injection-rate 0.1 --seed 42
```

---

## 11. Migrations (`alembic/`)

| File | Purpose |
|---|---|
| `alembic.ini` | Alembic config; URL is overridden in `env.py` |
| `alembic/env.py` | Imports `Base` and `get_settings()`, sets `sqlalchemy.url` from `DATABASE_URL`, supports offline/online modes |
| `alembic/script.py.mako` | Template for new revisions |
| `alembic/README` | Generic Alembic note |
| `versions/32d717c89bd6_add_anonymization_tables.py` | First revision: creates `anonymization_runs` and `anonymized_responses` (plus index) |
| `versions/45e818d91f21_add_dataset_upload_tables.py` | Creates dataset tables and extends `anonymization_runs` with `source_type`/`dataset_id` |
| `versions/a5f3c1d2e894_add_analytics_outbox.py` | Creates `analytics_outbox`; idempotent because startup `create_all()` may have already created it |

```bash
uv run alembic upgrade head
```

> `main.py` also performs ad-hoc schema patches at startup (collectors, paradata columns, `dataset_row_id`, nullable enumerator). These are not all represented as Alembic revisions, so both mechanisms matter in practice.

---

## 12. Tests (`tests/`)

The suite uses pytest and covers pure functions, Celery task orchestration, and router behavior (SQLite/temp directories where possible; Presidio HTTP is mocked).

| Test file | Focus |
|---|---|
| `routers/test_analytics_parquet.py` | Availability gating, summary/distribution endpoints, deleted-survey exposure, synchronous export endpoint |
| `routers/test_collectors.py` | Collector create/list/update/delete, response counts, public links, enumerator channel enforcement |
| `routers/test_datasets_router.py` | CSV upload, 10k row limit, mapping validation (missing/invalid/multiple GPS), purge conflict rules |
| `routers/test_public_survey.py` | Public survey retrieval and submission, invalid/closed/expired/limit-reached collectors |
| `services/test_analytics_pipeline.py` | Typed mapping, privacy exclusions, fail-closed redaction, Parquet schema/layout, generation pruning, outbox claims/retries/retention, DuckDB queries, empty submissions |
| `services/test_dataset_upload.py` | CSV/Excel parsing, limits, extensions, empty files, duplicate columns, JSON safety |
| `services/test_generalizers.py` | GPS rounding, duration buckets, date parsing, numeric buckets, equivalence keys |
| `services/test_noise_mechanism.py` | Laplace and k-RR behavior, clipping, NaN handling, role-based dataset noise, distribution payloads |
| `services/test_pii_engine.py` | India-specific regexes, Presidio result cleaning, fail-closed behavior, caches, column-based anonymization |
| `services/fraud_detection/test_features.py` | Duration z-score, GPS deviation, straightlining, Jaccard, peer deviation |
| `services/fraud_detection/test_features_public.py` | Public respondents (`enumerator_id=None`) and GPS-unavailable behavior |
| `services/fraud_detection/test_model.py` | IsolationForest flags injected anomalies |
| `services/fraud_detection/evaluation/test_injectors.py` | Each synthetic fraud injector |
| `services/fraud_detection/evaluation/test_synthetic_clean_data.py` | Clean population structure and determinism |
| `services/fraud_detection/evaluation/test_harness.py` | End-to-end evaluation report |
| `test_anonymization_pipeline.py` | Full async survey pipeline: all rows, k-anonymity, finalization, idempotency, Presidio failure flag |
| `test_dataset_anonymization_pipeline.py` | Full dataset anonymization path |

Run everything with:

```bash
uv run pytest tests/ -v
```

---

## 13. Configuration Reference

| Variable | Required | Default | Notes |
|---|---|---|---|
| `DATABASE_URL` | Yes (production) | local MySQL URL | `mysql+pymysql://user:pass@host/db` |
| `SECRET_KEY` | Yes (production) | dev placeholder | Change before deployment |
| `OPENROUTER_API_KEY` | For AI features | empty | Must start with `sk-or-v1-` |
| `LLM_MODEL` | No | OpenRouter model id | Any LiteLLM-compatible model string |
| `REDIS_URL` | Yes for async | `redis://localhost:6379/0` | Broker + result backend + progress |
| `PRESIDIO_ANALYZER_URL` | For PII redaction | `http://localhost:5002` | Docker Compose uses `:3000` internally |
| `PRESIDIO_ANONYMIZER_URL` | For PII redaction | `http://localhost:5001` | Docker Compose uses `:3000` internally |
| `CORS_ORIGINS` | No | `["http://localhost:5173"]` | JSON array |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | `60` | JWT lifetime |
| `ANALYTICS_DATA_DIR` | No | `data/analytics` | Shared volume in Compose |
| `ANALYTICS_EXPORT_BATCH_SIZE` | No | `2000` | Outbox rows per run |
| `ANALYTICS_EXPORT_MAX_ATTEMPTS` | No | `5` | Retry cap |
| `ANALYTICS_EXPORT_STALE_MINUTES` | No | `10` | Crash recovery window |
| `FRONTEND_URL` | No | `http://localhost:5173` | Read directly by `routers/collectors.py` for share links |

---

## 14. End-to-End Flows

### Login

1. `POST /api/auth/login` with email/password.
2. Router loads the user and verifies the bcrypt hash.
3. `create_access_token()` creates an HS256 JWT (`sub`, `role`, `exp`).
4. Response sets `access_token` as an httpOnly, `SameSite=Lax`, path `/` cookie.
5. `GET /api/auth/me` hydrates the user on app load.
6. `require_role()` enforces admin/organization/enumerator access server-side.

### Survey creation and editing

1. Admin creates a survey; backend also creates its `enumerator_app` collector.
2. Questions are added/updated/deleted individually.
3. Branch rules are saved as a full replacement set after validating question ownership.
4. Question mutations re-flag analytics rows so the Parquet files are rebuilt with a new `question_set_hash`.
5. AI endpoints can generate questions and suggest forward-only branch rules.

### Response submission

1. Enumerator (or public respondent) submits answers, timing data, and GPS.
2. Backend validates the survey is active and the enumerator collector is open.
3. Enumerators must provide GPS; public respondents may omit it.
4. `Response` + `Answer` rows and an `AnalyticsOutbox` row commit atomically.
5. `score_new_response.delay()` and `export_analytics_batch.delay()` are queued after commit.
6. Enqueue failures are logged and do not fail the submission.

### Fraud detection

1. Every submission queues `score_new_response`.
2. The task loads or fits the survey model, computes five features, scores the response, and upserts `FraudScore`.
3. Admins can trigger a full `retrain_fraud_model`, review scores, and set statuses.
4. The evaluation harness measures detector quality against injected fraud patterns.

### Anonymization

1. Admin creates a run with `k` (and optional `l`).
2. A queued `AnonymizationRun` is dispatched to Celery.
3. Records are chunked into 500-row batches, generalized/redacted, and stored as `AnonymizedResponse`.
4. k-anonymity (and l-diversity when configured) is checked per equivalence class.
5. Violating classes are coarsened (GPS precision 1 → 0) and then suppressed if still violating.
6. Progress is readable live from Redis; finalization marks the run complete.
7. Results can be previewed, downloaded as CSV/JSON, and raw dataset rows can be purged.

### Analytics

1. Each submission writes an outbox row in the same transaction.
2. `export_analytics_batch` claims a bounded batch and rebuilds each affected survey's Parquet files.
3. Files are published atomically under `data/analytics/surveys/survey_id=<id>/current/`.
4. Admin-only endpoints query those files through DuckDB and return aggregates.
5. A retention sweep removes files for deleted surveys.

### Public links

1. Admin creates a `public_link` collector; backend generates a random token.
2. Share URL: `{FRONTEND_URL}/public/survey/{token}`.
3. `GET /api/public/surveys/{token}` validates the collector and returns the survey.
4. `POST /api/public/surveys/{token}/responses` re-validates the collector, stores the response with `enumerator_id=None`, and queues the same downstream tasks.

---

## 15. Notes, Gotchas, and Documentation Drift

- **Two anonymization implementations exist.** The async package is current; `anonymization_service.py` is legacy but still reachable through the legacy endpoints.
- **Two fraud implementations exist.** The async `fraud_detection/` package is current; `fraud_service.py` is used by the seeder and kept for compatibility.
- **Two analytics implementations exist.** The Parquet/DuckDB layer is current; the SQL aggregate endpoints remain for the existing dashboard.
- **`main.py` contains runtime schema patches** in addition to Alembic migrations. They are MySQL-specific and idempotent.
- **Public endpoints have no rate limiting/CAPTCHA.** This is called out explicitly in `routers/public_survey.py`.
- **`/datasets` is an alias** of `/api/datasets`, provided for older clients.
- **Route order matters** in `anonymization.py`: `/anonymization-runs/redis-queue` must stay before `/anonymization-runs/{run_id}`.
- **`app/models_dir/` is in `.dockerignore`**, but Docker Compose mounts a `fraud-models` volume there so trained models survive container rebuilds.
- **`data/analytics/` and `evaluation_reports/` are runtime output**, not source code.
- **`ARCHITECTURE.md` is partly out of date** (it mentions `migrations/` instead of `alembic/`, and an older fraud/anonymization layout). This guide reflects the current backend.
- **The root README mentions `requirements.txt`**, but dependencies are managed by `pyproject.toml` + `uv.lock`; use `uv sync` rather than pip.
- **Never commit `.env`** — it contains real credentials in local setups.

---

## 16. Common Commands

```bash
# Install dependencies
uv sync

# Run the API
uv run uvicorn main:app --reload --port 8000

# Run the Celery worker (separate terminal)
uv run celery -A app.celery_app worker --loglevel=info

# Apply migrations
uv run alembic upgrade head

# Seed demo data
uv run python -m app.seed

# Add deterministic sample responses
uv run python scripts/add_sample_responses.py --count 25 --seed 2026

# Run the fraud evaluation harness
uv run python scripts/evaluate_fraud_detection.py --survey-id 1

# Run all tests
uv run pytest tests/ -v
```

---

## 17. Related Documentation

| Document | Contents |
|---|---|
| [`README.md`](README.md) | Backend quick start |
| [`ANALYTICS.md`](ANALYTICS.md) | Parquet/DuckDB pipeline design, reliability, privacy, API |
| [`../README.md`](../README.md) | Project features, API reference, setup |
| [`../ARCHITECTURE.md`](../ARCHITECTURE.md) | System-level architecture and data flows |
| [`../DATABASE_SCHEMA.md`](../DATABASE_SCHEMA.md) | Database schema reference |
| [`../compose.yaml`](../compose.yaml) | Docker Compose services and volumes |
