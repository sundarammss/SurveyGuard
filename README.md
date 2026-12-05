# SurveyGuard 🛡️

**SurveyGuard** is a survey management platform built as a final-year project. It supports survey design, field and public collection, Isolation Forest fraud scoring, survey and dataset anonymization workflows, and Presidio redaction.

## System Overview

The browser sends HTTP requests to FastAPI for survey editing, collection, administration, and analytics. FastAPI stores operational data in MySQL and dispatches anonymization, fraud scoring, and analytics export work to Celery through Redis.

```mermaid
flowchart LR
    Browser["React browser app"] -->|HTTP| API["FastAPI"]
    API -->|SQL| MySQL[("MySQL")]
    API -->|Queue jobs| Redis[("Redis")]
    Redis -->|Deliver jobs| Worker["Celery worker"]
    Worker -->|SQL| MySQL
    Worker -->|Publish| Parquet[("Analytics Parquet")]
    API -->|Read aggregates| Parquet
    Worker -->|HTTP| Presidio["Presidio"]
```

## Subdirectories & System Boundaries

- [Backend](./backend/README.md) owns the FastAPI routes, database models and migrations, background worker tasks, and operator scripts.
- [Frontend](./frontend/README.md) owns the browser application, survey runner, administrator and collector routes, and API client.

## Global Invariants

- The browser API client includes credentials. Login sets an HTTP-only `access_token` cookie, and the backend resolves users from that token. The admin role check also accepts the organization role. [frontend/src/lib/api.ts:api] [backend/app/routers/auth.py:login] [backend/app/auth.py:get_current_user] [backend/app/auth.py:require_role]
- Both enumerator and public submissions commit the response, answers, and analytics outbox entry before dispatching background work. [backend/app/routers/responses.py:submit_response] [backend/app/routers/public_survey.py:submit_public_response]
- Analytics exports publish each survey's Parquet generation together under a survey-specific lock. The analytics API exposes aggregate queries behind the admin role check. [backend/app/services/analytics/export.py:publish_survey_tables] [backend/app/routers/analytics.py:parquet_summary] [backend/app/routers/analytics.py:parquet_cross_tab]

## Global Side Effects

- The API and worker use the configured MySQL database. Celery uses Redis as its broker and result backend. The Compose services share model and analytics volumes. [compose.yaml:services.api] [compose.yaml:services.worker] [backend/app/celery_app.py:celery_app]
- The anonymization worker calls Presidio for free-text redaction. AI-assisted survey generation sends requests through LiteLLM. [backend/app/services/anonymization/pii_engine.py:redact_free_text] [backend/app/services/ai_service.py:generate_questions]

## System Verification

- Run the [backend pytest suite with temporary test data](./backend/README.md#verification).
- From `frontend`, run `pnpm build` to type-check and bundle the application.

---

## 📋 Table of Contents

1. [Feature Overview](#-feature-overview)
2. [Detailed Feature Documentation](#-detailed-feature-documentation)
   - [Authentication & Role-Based Access](#1--authentication--role-based-access)
   - [Survey Management](#2--survey-management)
   - [AI-Powered Survey Generation](#3--ai-powered-survey-generation)
   - [Conditional Branch Logic & XState Runner](#4--conditional-branch-logic--xstate-runner)
   - [Enumerator Survey Collection & Paradata Capture](#5--enumerator-survey-collection--paradata-capture)
   - [IsolationForest Fraud Detection & Evaluation Harness](#6--isolationforest-fraud-detection--evaluation-harness)
   - [Unified Anonymization Hub](#7--unified-anonymization-hub)
   - [Survey Response Anonymization](#8--survey-response-anonymization)
   - [External Dataset Anonymization](#9--external-dataset-anonymization)
   - [Analytics Dashboard](#10--analytics-dashboard)
   - [Admin Dashboard](#11--admin-dashboard)
3. [Technology Stack](#-technology-stack)
4. [Architecture](#-architecture)
5. [Project Structure](#-project-structure)
6. [API Reference](#-api-reference)
7. [Getting Started](#-getting-started)
8. [Environment Variables](#-environment-variables)
9. [Running Tests](#-running-tests)

---

## 🚀 Feature Overview

| # | Feature | Description |
|---|---------|-------------|
| 1 | **Multi-Role Auth** | Admin / Organization / Enumerator role separation with session-based auth |
| 2 | **Survey Builder** | Create surveys, edit questions and branch rules, and manage collectors |
| 3 | **AI Question Generation** | LLM-powered question candidate generation via OpenRouter API |
| 4 | **AI Branch Logic & XState** | AI skip logic + XState v5 state machine for dynamic survey navigation |
| 5 | **Survey Collection** | GPS and timing for field interviews, plus public survey links with optional expiry and response limits |
| 6 | **ML Fraud Detection** | Unsupervised IsolationForest model using 5 engineered paradata features + Evaluation Harness |
| 7 | **Anonymization Hub** | Unified UI for both survey-response and external-file anonymization |
| 8 | **Survey Anonymization** | Background redaction and equivalence-class checks with a live progress stepper |
| 9 | **External Dataset Pipeline** | Upload CSV/Excel, map column roles, run k-anonymity, purge raw data |
| 10 | **Analytics Dashboard** | Survey Analytics workspace (trends, question breakdowns, cross-tabs, data quality) over DuckDB/Parquet; fraud and k-anonymity visuals live in Fraud Detection / Anonymization |
| 11 | **Admin Dashboard** | Active surveys, total responses, pending reviews, and a legacy anonymization date |

---

## 📖 Detailed Feature Documentation

### 1. 🔐 Authentication & Role-Based Access

Three distinct user roles with completely separate interfaces:

| Role | Access | Login Path |
|------|--------|------------|
| **Admin** | Full platform access — surveys, anonymization, fraud, analytics | `/login/admin` |
| **Organization** | Same as Admin (organization-level access) | `/login/organization` |
| **Enumerator** | Survey collection interface only | `/login/enumerator` |

- Session-based authentication with HTTP-only cookies
- All admin routes are guarded by server-side `require_role("admin")` FastAPI dependency
- Frontend route layouts enforce role separation — enumerators cannot access admin pages

---

### 2. 📋 Survey Management

Administrators can create and view surveys at `/admin/surveys`. The survey detail page shows the active or draft status and provides separate controls for collection channels.

**Features:**
- Create surveys with a title, description, and a default active enumerator collector
- Add / edit / delete questions with multiple question types (`single_select`, `multi_select`, `free_text`)
- Open or close collection channels from the Collectors tab
- View all responses per survey
- Link surveys to the anonymization pipeline

**API Endpoints:**
```
GET    /api/surveys/                              List surveys visible to the caller
POST   /api/surveys/                              Create survey
GET    /api/surveys/{survey_id}                   Get survey detail with questions
POST   /api/surveys/{survey_id}/questions         Add question
PUT    /api/surveys/{survey_id}/questions/{id}    Edit question
DELETE /api/surveys/{survey_id}/questions/{id}    Delete question
```

---

### 3. 🤖 AI-Powered Survey Generation

At the survey builder, users can generate question candidates via an LLM.

**Features:**
- Describe a survey topic in natural language → AI returns structured question candidates
- Each candidate includes: question text, question type, and suggested answer choices
- Accept or reject candidates individually before adding to the survey
- Powered by LiteLLM (OpenRouter gateway) — model configurable via `LLM_MODEL` env var
- The configured default is `openrouter/meta-llama/llama-3.3-8b-instruct:free`.

**API Endpoints:**
```
POST /api/ai/generate-questions
{"topic": "Household water access", "n": 5, "question_type": "single_select"}
```

---

### 4. 🔀 Conditional Branch Logic & XState Runner

AI-assisted and manually configurable skip/jump rules for dynamic survey flows.

**Features:**
- Powered by an **XState v5 state machine** (`src/lib/survey-machine.ts`)
- Define rules: *"If question X answer is Y, jump to question Z"*
- AI can analyse existing questions and suggest branch rules automatically
- Rules are persisted and executed in the enumerator interface at runtime
- Prevents respondents from seeing irrelevant questions

**API Endpoints:**
```
POST /api/surveys/{survey_id}/branch-rules    Save branch rules (replaces existing set)
GET  /api/surveys/{survey_id}/branch-rules    Get all rules for a survey
POST /api/ai/suggest-branch-logic             AI suggests rules based on survey questions
```

---

### 5. 📱 Enumerator Survey Collection & Paradata Capture

Mobile-friendly survey-taking interface at `/enumerator/surveys/$surveyId`.

**Features:**
- Lists active surveys and excludes surveys with a closed enumerator collector.
- Executes conditional branch logic in real time using XState v5
- **GPS capture** requires location permission and starting coordinates before an interview begins. The runner attempts to capture ending coordinates and uses starting coordinates for the submission location if the attempt fails. The enumerator submission endpoint requires coordinates and `gps_available: true`.
- **Per-Question Timing**: Tracks high-precision entry/exit timestamps (`performance.now()`) per question and logs timings across forward and backward navigation
- **Total Duration**: Logs total submission duration in milliseconds
- Clean single-page form UX with animated progress indication

#### Public survey links

Administrators can create a `public_link` collector, share its URL, and close it when collection ends. The public survey at `/public/survey/$publicToken` runs without login, and its submission API accepts optional GPS. Survey loading and submission both check the collector's status, optional expiry, and optional response limit.

---

### 6. 🚨 IsolationForest Fraud Detection & Evaluation Harness

Unsupervised machine learning fraud detection at `/admin/fraud`.

**Features:**
- **5 Engineered Paradata Features** (`app/services/fraud_detection/features.py`):
  1. `duration_zscore`: Z-score of total response duration against the enumerator's own submission history (cold-start fallback to global population mean/stddev if <10 submissions).
  2. `gps_deviation`: Haversine distance (in km) from submission GPS to enumerator's historical centroid.
  3. `straightlining_score`: Proportion of consecutive MCQ questions answered with the identical choice (free-text excluded).
  4. `jaccard_similarity`: Maximum answer similarity against responses from *different* enumerators on the same survey.
  5. `peer_deviation` averages one minus the observed frequency of each selected answer within its question.
- **Unsupervised Model** (`app/services/fraud_detection/model.py`) trains a scikit-learn `IsolationForest` on feature matrices, scores with `score_samples()`, and stores model files in `backend/app/models_dir/`.
- **Async Celery Pipeline** (`app/services/fraud_detection/tasks.py`): `score_new_response` runs asynchronously on submission; `retrain_fraud_model` retrains model on demand.
- **Synthetic Fraud Injection Evaluation Harness** (`app/services/fraud_detection/evaluation/`):
  - Injects known, labeled fraud patterns (`speeding`, `gps_teleport`, `straightlining`, `duplicate`, `peer_deviation`) into clean populations.
  - Computes **Precision, Recall, F1**, **Precision@k (k=10, 20, 50)**, and per-fraud-type recall breakdown.
  - Executable CLI script: `python scripts/evaluate_fraud_detection.py --survey-id 1`.
- **Admin Review Workflow**: Browse fraud scores, inspect feature breakdowns, and update status to `reviewed` / `confirmed_fraud` / `dismissed`.

**API Endpoints:**
```
POST  /api/fraud/score/{survey_id}    Trigger fraud scoring / retraining for a survey
POST  /api/fraud/retrain              Queue Celery model retraining task
GET   /api/fraud/scores               List all fraud scores (filterable by status/enumerator)
GET   /api/fraud/scores/{score_id}    Get individual score details
PATCH /api/fraud/scores/{score_id}    Update review status
GET   /api/fraud/summary              Aggregated fraud distribution statistics
```

---

### 7. 🛡️ Unified Anonymization Hub

Central access point at `/admin/anonymization` with two tabs:

#### Tab A — Platform Surveys
- Lists every survey with response count and latest anonymization run status
- Status badges: No runs yet / Queued / Running / Completed / Failed
- "Anonymize Pipeline →" button links to the per-survey detail page

#### Tab B — External Datasets
- Full external file management workflow (see §9)
- Upload, Map, Run Pipeline, View Results, Download, Purge

---

### 8. 🔒 Survey Response Anonymization

The background anonymization workflow for survey responses is available at `/admin/anonymization/$surveyId`.

**Privacy Mechanisms:**

| Mechanism | Description |
|-----------|-------------|
| **k-Anonymity check** | Flags equivalence classes smaller than the configured minimum k, which must be at least 2 |
| **l-Diversity check** | The initial pass optionally checks distinct values when the threshold is at least 2. Coarsening rechecks group size against k |
| **GPS Generalization** | Latitude and longitude are floored to a one-decimal grid initially |
| **Duration Bucketization** | Response duration converted to ranges (0–5 min, 5–10 min, etc.) |
| **PII Redaction** | Free-text answers processed by **Microsoft Presidio** over HTTP to detect and mask names, Aadhaar, PAN, emails, phone numbers |
| **Redaction cache** | Within a batch, repeated inputs reuse cached redaction results |

**Pipeline Execution:**
- Celery workers process runs asynchronously through Redis.
- **Run Progress** shows **Queue → Anonymize → Results**, along with the processed record count and percentage. The selected run refreshes every two seconds until it completes or fails. A failed run displays the error when one is available.
- Select a row in **Run History for this Survey** to inspect a previous run. Completed runs show anonymized results and export review controls.
- Dual-ID separation (`original_response_id` vs `dataset_row_id`) prevents foreign key constraint conflicts
- Remaining threshold violations are suppressed. Downloads exclude suppressed rows and redaction failures, recheck k and optional l on the eligible subset, and require approval from another workspace administrator. Approval covers an exact content fingerprint; downloads record an audit event. Older dataset runs without a mapping snapshot must be rerun.

**API Endpoints:**
```
POST /api/surveys/{survey_id}/anonymization-runs           Start new run (k, optional l)
GET  /api/surveys/{survey_id}/anonymization-runs           List runs for a survey
GET  /api/surveys/{survey_id}/anonymization-runs/latest    Get latest run
GET  /api/anonymization-runs                               List all runs (with status filter)
GET  /api/anonymization-runs/{run_id}                      Get run status + progress
GET  /api/anonymization-runs/{run_id}/results              Paginated anonymized results
GET  /api/anonymization-runs/{run_id}/download             Download CSV / JSON release
GET  /api/anonymization-runs/redis-queue                   Redis queue inspector
```

---

### 9. 📂 External Dataset Anonymization

Upload and anonymize external CSV/Excel files via the Anonymization Hub.

**Workflow:**
1. **Upload** accepts CSV and `.xlsx` with up to 10,000 rows. Legacy `.xls` requires `xlrd` in the backend environment. The default dependency set omits it.
2. **Column Role Mapping** — Assign a privacy role to each column:

| Role | Treatment |
|------|-----------|
| `direct_identifier` | **Dropped** from output (Name, SSN, Email, Phone) |
| `quasi_identifier` | Used to form equivalence classes. Numeric values are bucketed into 10-unit ranges |
| `free_text` | **Redacted** by Presidio HTTP AI engine |
| `gps_lat` / `gps_lon` | **Generalized** to 1 decimal place |
| `date` | **Truncated** to date-only |
| `duration_seconds` | **Bucketized** into time ranges |
| `sensitive` | Retained. Values in recognized PII columns go through redaction |
| `ignore` | Retained. Values in recognized PII columns go through redaction |

3. **Run Pipeline** — Set k-threshold; Celery job applies all transformations
4. **View Results** — Inspect anonymized records in a paginated preview modal
5. **Download** — Export anonymized release as CSV or JSON
6. **Purge** — Permanently delete raw pre-anonymization rows for compliance

---

### 10. 📊 Analytics Dashboard

Survey Analytics workspace at `/admin/analytics/parquet` — DuckDB aggregates over the published Parquet generation. Fraud scoring visuals live in the **Fraud Detection** tab (`/admin/fraud`): suspicion-score histogram plus per-enumerator average score (bar chart + sortable table with click-to-filter). k-Anonymity metrics live in the Anonymization pipeline detail page (`/admin/anonymization/$surveyId`).

**Survey Analytics** (`/admin/analytics/parquet`) tabs:
- **Overview tab**: KPI strip (submissions, full-completion rate, avg answer rate, unanswered count), 30/90/180-day submission trend with PNG export, completion donut, lowest-answer-rate questions
- **Questions tab**: Searchable question navigator with per-question answer rates; detail panel with distribution charts/tables (CSV export), numeric stats (mean/percentiles) and free-text privacy notes
- **Cross-tab tab**: Crosstabulation of any two non-free-text questions — stacked bar chart + heat table with row-share percentages (multi-select exploded per option; numeric/date/free-text excluded)
- **Data quality tab**: Completion-depth distribution (fully/partial/untouched) and a searchable, CSV-exportable non-response table with per-question answer-rate bars
- **Pipeline tab**: Outbox status (exported/pending/failed), manual bounded export trigger, privacy-by-construction notice
- Survey selector scopes the whole workspace; every figure is an aggregate — no endpoint in this layer can list individual responses

---

### 11. 🏠 Admin Dashboard

The Operations Dashboard at `/admin` shows active surveys, total responses, and pending fraud reviews. The **Last anonymization run** card uses the linked response's submission date from the latest legacy anonymized record when available. If statistics fail to load, select **Try again**.

Use **Open navigation** in the header on phones and tablets. The desktop sidebar can collapse to an icon rail, and both layouts highlight the current section.

---

## 🛠️ Technology Stack

### Frontend

| Technology | Purpose |
|------------|---------|
| React 19 + TypeScript | UI framework |
| Vite 8.x | Build tool & dev server |
| **XState v5** | Survey runner state machine & branch logic |
| @tanstack/react-router | File-based type-safe routing |
| @tanstack/react-query | Server state & cache management |
| @tanstack/react-table | Sortable/filterable data tables |
| Recharts v3 | Chart visualizations |
| date-fns | Date bucketing & formatting |
| TailwindCSS v4 | Utility-first styling |
| Motion (Framer Motion v12) | Animations & transitions |

### Backend

| Technology | Purpose |
|------------|---------|
| FastAPI (Python 3.14+) | REST API framework |
| SQLAlchemy 2.0 | ORM |
| PyMySQL + MySQL 8.x | Primary database |
| Celery + Redis | Async task queue for anonymization & fraud tasks |
| **scikit-learn** | Unsupervised `IsolationForest` fraud anomaly detection |
| **Microsoft Presidio** | PII entity detection & text redaction (HTTP services) |
| LiteLLM | OpenRouter LLM gateway |
| pandas + numpy | DataFrame operations & numerical computation |
| pytest 9.x | Test framework |

---

## 🏗️ Architecture

```
Browser (React 19 SPA + XState v5)
        │  HTTP / JSON API
        ▼
FastAPI Application (port 8000)
  ├── auth.py          — Session authentication
  ├── surveys.py       — Survey CRUD + branch rules
  ├── responses.py     — Response submission + paradata capture
  ├── ai.py            — LLM question/branch generation
  ├── fraud.py         — Fraud scoring & model retraining
  ├── anonymization.py — k-anonymity pipeline orchestration
  ├── datasets.py      — External file upload and mapping
  └── analytics.py     — Aggregation & reporting
        │
        ├── MySQL (SQLAlchemy ORM) ── persistent storage
        ├── Redis ←→ Celery Workers ── async anonymization & fraud jobs
        ├── Presidio Analyzer  (HTTP :5002) ── PII detection
        └── Presidio Anonymizer (HTTP :5001) ── PII redaction
```

---

## 📁 Project Structure

```
Project/
├── README.md                                  ← This file
│
├── backend/                                   ← FastAPI Backend
│   ├── app/
│   │   ├── routers/
│   │   │   ├── ai.py                          ← AI generation endpoints
│   │   │   ├── analytics.py                   ← Analytics aggregation
│   │   │   ├── anonymization.py               ← k-anonymity pipeline
│   │   │   ├── auth.py                        ← Authentication
│   │   │   ├── datasets.py                    ← External datasets
│   │   │   ├── fraud.py                       ← Fraud detection & retrain endpoints
│   │   │   ├── responses.py                   ← Survey response submission
│   │   │   └── surveys.py                     ← Survey CRUD + branch rules
│   │   ├── services/
│   │   │   ├── anonymization/                 ← Celery anonymization tasks & PII engine
│   │   │   └── fraud_detection/               ← ML Fraud Detection
│   │   │       ├── features.py                ← 5 Paradata feature functions
│   │   │       ├── model.py                   ← IsolationForest fit/score/persist
│   │   │       ├── tasks.py                   ← Celery async scoring & retrain tasks
│   │   │       └── evaluation/                ← Fraud Injection Evaluation Harness
│   │   │           ├── injectors.py           ← Fraud injection functions
│   │   │           ├── synthetic_clean_data.py← Reproducible clean response generator
│   │   │           └── harness.py             ← Evaluation harness & metrics
│   │   └── models/                            ← SQLAlchemy ORM models
│   ├── main.py                                ← FastAPI app entry point
│   ├── scripts/
│   │   └── evaluate_fraud_detection.py        ← Evaluation Harness CLI script
│   ├── evaluation_reports/                    ← Generated evaluation JSON reports
│   ├── tests/                                 ← pytest test suite
│   ├── pyproject.toml                         ← Python dependencies
│   └── .env                                   ← Environment variables
│
└── frontend/                                  ← React 19 Frontend
    ├── src/
    │   ├── routes/
    │   │   ├── admin/
    │   │   ├── enumerator/
    │   │   │   └── surveys/$surveyId.tsx      ← Survey taking with GPS & timing
    │   │   └── login/
    │   └── lib/
    │       ├── geolocation.ts                 ← Non-throwing GPS capture helper
    │       ├── survey-machine.ts              ← XState v5 survey runner state machine
    │       ├── queries.ts                     ← TanStack Query hooks
    │       └── schemas.ts                     ← Zod & TypeScript schemas
    └── package.json
```

---

## 🔌 API Reference

### Collectors and Public Surveys

```
POST   /api/surveys/{survey_id}/collectors          Create a collector
GET    /api/surveys/{survey_id}/collectors          List collectors
PATCH  /api/collectors/{collector_id}              Change status, expiry, or response limit
DELETE /api/collectors/{collector_id}              Delete or close a collector
GET    /api/public/surveys/{public_token}          Load a public survey
POST   /api/public/surveys/{public_token}/responses Submit a public response
```

### Fraud Detection
```
POST  /api/fraud/score/{survey_id}    Trigger fraud scoring for survey responses
POST  /api/fraud/retrain              Queue Celery model retraining task
GET   /api/fraud/scores               List all fraud scores (filterable)
GET   /api/fraud/scores/{id}          Get individual score details
PATCH /api/fraud/scores/{id}          Update review status (reviewed/confirmed_fraud/dismissed)
GET   /api/fraud/summary              Aggregated fraud statistics
```

### Response Submission (with Paradata)
```
POST /api/surveys/{id}/responses
  Body: {
    duration_seconds: float,
    gps_lat: float, gps_lng: float,
    gps_start_lat: float, gps_start_lng: float,
    gps_end_lat: float, gps_end_lng: float,
    gps_available: bool,
    total_duration_ms: int,
    question_timings: [{question_id: int, duration_ms: float}],
    answers: [{question_id: int, value: string}]
  }
```

---

## ⚡ Getting Started

### Docker deployment

The complete application can run as Docker containers: the React frontend,
FastAPI API, Celery worker, MySQL, Redis, and Presidio services.

From the project root, copy `.env.example` if `.env` is missing.

```bash
if [ ! -e .env ]; then
  (umask 077 && cp .env.example .env)
fi
```

On a fresh install, edit `.env` to replace the placeholders. Use distinct,
URL-safe passwords for MySQL and a separate random value for `SECRET_KEY`.
Then start the stack and wait for it to be ready.

```bash
docker compose config --quiet
docker compose up -d --wait
```

Compose builds the schema, API, worker, and frontend images from local source. MySQL, Redis, and Presidio use published images. Docker can still fetch base images during a build.

Open `http://localhost:8080` (or the `APP_PORT` set in `.env`). The frontend
proxies `/api` requests internally to the API container, so no frontend API URL
configuration is required.

For a disposable local demo, load sample accounts and surveys after the API is
running. The seed creates accounts with shared demo credentials.

```bash
docker compose exec api uv run --no-sync python -m app.seed
```

To apply frontend changes to a running stack, rebuild the frontend service.

```bash
docker compose up -d --no-deps --build --wait frontend
```

To view service logs or stop the stack:

```bash
docker compose logs -f
docker compose down
```

Database, Redis, and fraud-model data are stored in Docker volumes and remain
available after `docker compose down`. Use `docker compose down -v` only when
you deliberately want to erase that Docker data.

#### MySQL authentication and startup

If Compose reports that MySQL is unhealthy and the API status is `Created`,
inspect the health-check output. The check connects as `surveyguard` and executes
`SELECT 1` before Compose starts the schema migration and API.
The commands here assume the default Compose project name `surveyguard`.

```bash
docker compose ps -a
docker inspect --format '{{range .State.Health.Log}}{{println .Output}}{{end}}' surveyguard-mysql-1
```

`ERROR 1045` means MySQL rejected the login. The MySQL image applies
`MYSQL_PASSWORD` and `MYSQL_ROOT_PASSWORD` when it initializes an empty volume.
For an existing volume, use the credentials stored in MySQL. Exported shell
variables take precedence over `.env` during Compose configuration.

If the local MySQL data is disposable, recreate the MySQL volume to apply the
password settings from `.env`. **This permanently deletes the MySQL database.**

```bash
docker compose stop mysql
docker compose rm -f mysql
docker volume rm surveyguard_mysql-data
docker compose up -d --wait
```

### 1. Backend Setup
```bash
cd backend
uv sync
uv run python -m app.schema_upgrade --register-presidio
uv run uvicorn main:app --reload --port 8000
```

### 2. Start Celery Worker
```bash
# In a second terminal, inside backend/
uv run celery -A app.celery_app worker --loglevel=info
```

### 3. Run Fraud Evaluation Harness
```bash
cd backend
uv run python scripts/evaluate_fraud_detection.py --survey-id 1 --injection-rate 0.1 --seed 42
```

### 4. Add Sample Survey Responses
After running the base seed, add deterministic sample responses to the seeded
water-and-sanitation survey:

```bash
cd backend
uv run python -m scripts.add_sample_responses
```

Use `--count`, `--seed`, or `--survey-id` to customize the import. The script
is safe to run repeatedly with the same seed; previously added sample
responses are skipped. Each response also creates an analytics outbox row for
the Celery export worker.

### 5. Frontend Setup & Build
```bash
cd frontend
pnpm install
pnpm dev          # Dev server at http://localhost:5173
pnpm build        # Production build in dist/
```

---

## 🧪 Running Tests

### Backend Test Suite
Follow the [backend verification command](./backend/README.md#verification) to run pytest with a temporary database and analytics directory.

| Test location | Coverage |
|---------------|----------|
| [Router tests](./backend/tests/routers) | Collectors, public surveys, dataset upload and mapping, and Parquet analytics endpoints |
| [Service tests](./backend/tests/services) | Fraud features, model training and evaluation, analytics export, upload parsing, redaction, generalization, and noise mechanisms |
| [Survey anonymization tests](./backend/tests/test_anonymization_pipeline.py) and [dataset anonymization tests](./backend/tests/test_dataset_anonymization_pipeline.py) | Background anonymization stages for survey responses and external datasets |

---

## 📄 Privacy Compliance & References

| Model | Reference |
|-------|-----------|
| k-Anonymity | Sweeney, L. (2002). k-anonymity: A model for protecting privacy. |
| l-Diversity | Machanavajjhala et al. (2007). l-diversity: Privacy beyond k-anonymity. |
| IsolationForest | Liu, Ting, Zhou (2008). Isolation Forest for Anomaly Detection. |
| PII Redaction | Microsoft Presidio — NLP-based entity recognition and anonymization. |

---

*Built as a final-year project demonstrating privacy engineering in a full-stack application.*

## Workspace administration and controlled exports

Platform administrators (legacy `admin` accounts without a workspace) create organizations from the **Organizations** section of the Operations dashboard and share the first administrator’s invitation code privately. The directory shows which organizations have an administrator. Tokens expire after 24 hours and can be redeemed once on the login page. Workspace administrators invite organization administrators or enumerators. Existing accounts and data remain together in the legacy workspace; new workspaces have isolated survey, dataset, response, analytics, and fraud access.

Create a second administrator in each workspace to review exports. On a completed run, review the results and approve the eligible export; the creator cannot approve their own run. Changes to the eligible output invalidate approval. Mapping and threshold checks reduce disclosure risk but do not establish that every dataset is safe to publish; reviewers must assess the selected columns and intended recipients.

Compose runs schema upgrades before starting API and worker containers. For manual deployment, stop old workers, back up the database, run `uv run python -m app.schema_upgrade --register-presidio` from `backend`, and start the updated API and workers together. Existing dataset runs without a mapping snapshot need a new run before export.

## Offline collection and redaction review

Enumerators can open surveys online to prepare them on their device, collect interviews without connectivity, and resume saved drafts after reopening. The dashboard indicates when the production application shell is ready for offline reopening. A production build served over HTTPS (or localhost) is required for that shell; the development server does not install it. GPS permission remains required.

Completed interviews are stored in IndexedDB before any upload. The dashboard retries while open and offers **Sync now**. Server receipts make retries duplicate-safe, including lost acknowledgements and concurrent requests. A changed survey definition, closed collector, or rejected submission remains in the queue with an explanation; it is not silently discarded or merged. Reauthenticate with the original enumerator account when the session expires. Keep the device secure: offline records are browser-local data, and clearing site storage removes unsynced interviews. Public-link collection is not enabled offline.

On completed anonymization runs, use **Review original and redacted data**. Review every row, flag an issue, mask an entire field, or exclude the row. Masking preserves the raw source and requires a subsequent review. Exclude a row if an unsafe field is used for anonymization grouping. Any review action invalidates prior export approval. Exclusions recheck the remaining groups against k/l thresholds. A different administrator still approves the exact release before download. Rows with automatic redaction failures or suppression remain ineligible even if marked reviewed. Review notes should not contain copied personal information.

Before starting the updated backend, run `uv run python -m app.schema_upgrade` from `backend` to create the receipt, review, and audit tables. Compose runs that step automatically. Existing completed runs now require row review before export. Existing generated output is not automatically re-redacted.

Targeted frontend reliability checks: from `frontend`, run `pnpm exec vitest run src/lib/offline.test.ts`. Backend regression tests cover retry conflicts, simultaneous retries, account boundaries, stale reviews, masking, and release gates.

For a browser smoke test, build the frontend and run `uv run python tests/browser_support/server.py` from `backend`. This starts a local server with a temporary SQLite database and fictional data. Run `node frontend/tests/offline-review.e2e.mjs` from the repository root with Playwright and Chromium available. Set `PLAYWRIGHT_MODULE` to the Playwright module path if installed separately, and `CHROMIUM_EXECUTABLE` if Chromium is outside the default path.
