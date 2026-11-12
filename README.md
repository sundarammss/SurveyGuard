# SurveyGuard 🛡️

**SurveyGuard** is a production-grade, end-to-end privacy-preserving survey management platform built as a final-year project. It covers the full lifecycle of survey data: creation, collection by enumerators with real-time paradata & GPS capture, unsupervised IsolationForest fraud detection, K-anonymity/L-diversity anonymization, PII redaction via Microsoft Presidio, differential privacy simulation using IBM OpenDP, and a synthetic fraud injection evaluation harness — all within a single unified platform.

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
   - [Differential Privacy Synthetic Distribution Demo](#10--differential-privacy-synthetic-distribution-demo)
   - [Analytics Dashboard](#11--analytics-dashboard)
   - [Admin Dashboard](#12--admin-dashboard)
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
| 2 | **Survey Builder** | Create surveys with multiple question types, edit, manage lifecycle |
| 3 | **AI Question Generation** | LLM-powered question candidate generation via OpenRouter API |
| 4 | **AI Branch Logic & XState** | AI skip logic + XState v5 state machine for dynamic survey navigation |
| 5 | **Enumerator Paradata** | Mobile survey runner with start/end GPS capture, per-question timing, and duration tracking |
| 6 | **ML Fraud Detection** | Unsupervised IsolationForest model using 5 engineered paradata features + Evaluation Harness |
| 7 | **Anonymization Hub** | Unified UI for both survey-response and external-file anonymization |
| 8 | **K-Anonymity Pipeline** | k-anonymity + l-diversity on survey responses via async Celery workers |
| 9 | **External Dataset Pipeline** | Upload CSV/Excel, map column roles, run k-anonymity, purge raw data |
| 10 | **DP Synthetic Demo** | OpenDP Laplace + k-RR mechanisms, ε-slider, side-by-side distribution charts |
| 11 | **Analytics Dashboard** | Survey Analytics workspace (trends, question breakdowns, cross-tabs, data quality) over DuckDB/Parquet; fraud and k-anonymity visuals live in Fraud Detection / Anonymization |
| 12 | **Admin Dashboard** | Real-time stats, active run monitoring, system overview |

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

Full CRUD lifecycle for surveys, accessible at `/admin/surveys`.

**Features:**
- Create surveys with title and description
- Add / edit / delete questions with multiple question types (`single_select`, `multi_select`, `free_text`)
- Activate / deactivate surveys (Active → visible to enumerators; Draft → hidden)
- View all responses per survey
- Link surveys to the anonymization pipeline

**API Endpoints:**
```
GET    /api/surveys/                              List all surveys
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
- Supports any OpenRouter-compatible model (default: `openrouter/google/gemma-4-26b-a4b-it:free`)

**API Endpoints:**
```
POST /api/ai/generate-questions    Body: {survey_context: string, num_questions: int}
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
- Lists all active surveys assigned to the enumerator
- Executes conditional branch logic in real time using XState v5
- **Dual GPS Capture**: Captures native browser Geolocation at survey start (`gps_start`) and final submission (`gps_end`); handles denial gracefully without crashing or using placeholder `0,0` coordinates
- **Per-Question Timing**: Tracks high-precision entry/exit timestamps (`performance.now()`) per question and logs timings across forward and backward navigation
- **Total Duration**: Logs total submission duration in milliseconds
- Clean single-page form UX with animated progress indication

---

### 6. 🚨 IsolationForest Fraud Detection & Evaluation Harness

Unsupervised machine learning fraud detection at `/admin/fraud`.

**Features:**
- **5 Engineered Paradata Features** (`app/services/fraud_detection/features.py`):
  1. `duration_zscore`: Z-score of total response duration against the enumerator's own submission history (cold-start fallback to global population mean/stddev if <10 submissions).
  2. `gps_deviation`: Haversine distance (in km) from submission GPS to enumerator's historical centroid.
  3. `straightlining_score`: Proportion of consecutive MCQ questions answered with the identical choice (free-text excluded).
  4. `jaccard_similarity`: Maximum answer similarity against responses from *different* enumerators on the same survey.
  5. `peer_deviation`: Cosine/chi-square deviation of response choices from the population-wide answer distribution.
- **Unsupervised Model** (`app/services/fraud_detection/model.py`): `scikit-learn` `IsolationForest` trained on feature matrices; continuous anomaly scoring via `score_samples()`; persisted per survey in `backend/models_dir/`.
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
- Upload, Map, Run Pipeline, View Results, Download, DP Demo, Purge

---

### 8. 🔒 Survey Response Anonymization

Full k-anonymity + l-diversity pipeline for survey responses at `/admin/anonymization/$surveyId`.

**Privacy Mechanisms:**

| Mechanism | Description |
|-----------|-------------|
| **k-Anonymity** | Every released record shares quasi-identifiers with at least k−1 others (minimum k=2) |
| **l-Diversity** | Within each equivalence class, sensitive attribute values must have at least l distinct values (optional, minimum l=2) |
| **GPS Generalization** | Latitude/longitude rounded to 1 decimal place (~11 km grid) |
| **Duration Bucketization** | Response duration converted to ranges (0–5 min, 5–10 min, etc.) |
| **Numeric Bucketing** | Continuous numeric quasi-identifiers generalized to 10-unit ranges |
| **PII Redaction** | Free-text answers processed by **Microsoft Presidio** over HTTP to detect and mask names, Aadhaar, PAN, emails, phone numbers |
| **Consistency Cache** | Intra-dataset consistency cache ensures identical PII values receive identical pseudonyms |

**Pipeline Execution:**
- Celery + Redis async background workers — no request timeout risk for large datasets
- Real-time progress polling (every 2 seconds) with animated progress bar
- Dual-ID separation (`original_response_id` vs `dataset_row_id`) prevents foreign key constraint conflicts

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
1. **Upload** — `.csv`, `.xlsx`, `.xls`; max 10,000 rows
2. **Column Role Mapping** — Assign a privacy role to each column:

| Role | Treatment |
|------|-----------|
| `direct_identifier` | **Dropped** from output (Name, SSN, Email, Phone) |
| `quasi_identifier` | **Grouped** for k-anonymity (Age, Gender, ZIP) |
| `free_text` | **Redacted** by Presidio HTTP AI engine |
| `gps_lat` / `gps_lon` | **Generalized** to 1 decimal place |
| `date` | **Truncated** to date-only |
| `duration_seconds` | **Bucketized** into time ranges |
| `sensitive` | Passed through (used in l-diversity enforcement) |
| `ignore` | Passed through unchanged |

3. **Run Pipeline** — Set k-threshold; Celery job applies all transformations
4. **View Results** — Inspect anonymized records in a paginated preview modal
5. **Download** — Export anonymized release as CSV or JSON
6. **Purge** — Permanently delete raw pre-anonymization rows for compliance
7. **DP Demo** — Launch differential privacy simulation (see §10)

---

### 10. 🔬 Differential Privacy Synthetic Distribution Demo

Interactive privacy-budget demonstration at `/admin/datasets/$datasetId/synthetic-demo`.

**What it does:**
Applies formal ε-Differential Privacy mechanisms to each column independently and renders side-by-side Real vs. DP-Noised distribution charts using **IBM OpenDP**.

**Privacy Mechanisms (OpenDP):**

| Column Type | Mechanism | Formula |
|-------------|-----------|---------|
| **Numeric** (`quasi_identifier` / `sensitive`) | OpenDP Discrete Laplace | Scale = (max − min) / ε; clipped to [min, max] |
| **Categorical** (`quasi_identifier` / `sensitive`) | OpenDP k-Randomized Response | P(keep) = eᵉ / (eᵉ + k − 1) |
| `direct_identifier` | Dropped | Never noised or released |
| `free_text` / `gps` / `date` / `duration` / `ignore` | Passed through | No distribution chart generated |

---

### 11. 📊 Analytics Dashboard

Survey Analytics workspace at `/admin/analytics/parquet` — DuckDB aggregates over the published Parquet generation. Fraud scoring visuals live in the **Fraud Detection** tab (`/admin/fraud`): suspicion-score histogram plus per-enumerator average score (bar chart + sortable table with click-to-filter). k-Anonymity metrics live in the Anonymization pipeline detail page (`/admin/anonymization/$surveyId`).

**Survey Analytics** (`/admin/analytics/parquet`) tabs:
- **Overview tab**: KPI strip (submissions, full-completion rate, avg answer rate, unanswered count), 30/90/180-day submission trend with PNG export, completion donut, lowest-answer-rate questions
- **Questions tab**: Searchable question navigator with per-question answer rates; detail panel with distribution charts/tables (CSV export), numeric stats (mean/percentiles) and free-text privacy notes
- **Cross-tab tab**: Crosstabulation of any two non-free-text questions — stacked bar chart + heat table with row-share percentages (multi-select exploded per option; numeric/date/free-text excluded)
- **Data quality tab**: Completion-depth distribution (fully/partial/untouched) and a searchable, CSV-exportable non-response table with per-question answer-rate bars
- **Pipeline tab**: Outbox status (exported/pending/failed), manual bounded export trigger, privacy-by-construction notice
- Survey selector scopes the whole workspace; every figure is an aggregate — no endpoint in this layer can list individual responses

---

### 12. 🏠 Admin Dashboard

Overview page at `/admin` showing real-time platform health:
- Total surveys, total responses, active enumerators
- Recent anonymization runs with live status
- Fraud score summary & quick-access links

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
| **OpenDP (`opendp`)** | Formal ε-DP mechanisms (Laplace, k-RR) |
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
  ├── datasets.py      — External file upload, mapping, DP demo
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
│   │   │   ├── datasets.py                    ← External datasets + DP demo
│   │   │   ├── fraud.py                       ← Fraud detection & retrain endpoints
│   │   │   ├── responses.py                   ← Survey response submission
│   │   │   └── surveys.py                     ← Survey CRUD + branch rules
│   │   ├── services/
│   │   │   ├── anonymization/                 ← Celery anonymization tasks & PII engine
│   │   │   ├── fraud_detection/               ← ML Fraud Detection
│   │   │   │   ├── features.py                ← 5 Paradata feature functions
│   │   │   │   ├── model.py                   ← IsolationForest fit/score/persist
│   │   │   │   ├── tasks.py                   ← Celery async scoring & retrain tasks
│   │   │   │   └── evaluation/                ← Fraud Injection Evaluation Harness
│   │   │   │       ├── injectors.py           ← Fraud injection functions
│   │   │   │       ├── synthetic_clean_data.py← Reproducible clean response generator
│   │   │   │       └── harness.py             ← Evaluation harness & metrics
│   │   │   └── synthetic_demo/                ← OpenDP noise functions
│   │   ├── models/                            ← SQLAlchemy ORM models
│   │   └── main.py                            ← FastAPI app entry point
│   ├── scripts/
│   │   └── evaluate_fraud_detection.py        ← Evaluation Harness CLI script
│   ├── evaluation_reports/                    ← Generated evaluation JSON reports
│   ├── tests/                                 ← pytest test suite (168 tests)
│   ├── requirements.txt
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

```bash
# From the project root
cp .env.example .env
# Edit .env and replace every password and SECRET_KEY value.
docker compose up --build -d
```

Open `http://localhost:8080` (or the `APP_PORT` set in `.env`). The frontend
proxies `/api` requests internally to the API container, so no frontend API URL
configuration is required.

To view service logs or stop the stack:

```bash
docker compose logs -f
docker compose down
```

Database, Redis, and fraud-model data are stored in Docker volumes and remain
available after `docker compose down`. Use `docker compose down -v` only when
you deliberately want to erase that Docker data.

### 1. Backend Setup
```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

uvicorn main:app --reload --port 8000
```

### 2. Start Celery Worker
```bash
# In a second terminal, inside backend/ with venv activated
celery -A app.celery_app worker --loglevel=info
```

### 3. Run Fraud Evaluation Harness
```bash
cd backend
source .venv/bin/activate
python scripts/evaluate_fraud_detection.py --survey-id 1 --injection-rate 0.1 --seed 42
```

### 4. Add Sample Survey Responses
After running the base seed, add deterministic sample responses to the seeded
water-and-sanitation survey:

```bash
cd backend
uv run python scripts/add_sample_responses.py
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

### Backend Test Suite (168/168 Tests Passing — 100% Green)
```bash
cd backend
source .venv/bin/activate
python -m pytest tests/ -v
```

| Test Module | Tests | What's Tested |
|-------------|-------|---------------|
| `test_noise_mechanism.py` | 27 | OpenDP Laplace & k-RR mechanisms |
| `test_pii_engine.py` | 32 | Presidio PII redaction & consistency cache |
| `test_anonymization_pipeline.py` | 25 | k-anonymity & l-diversity Celery pipeline |
| `test_datasets_router.py` | 20 | External file upload, mapping & validation |
| `test_features.py` | 6 | Z-score, GPS deviation, straightlining, Jaccard, peer deviation |
| `test_model.py` | 1 | IsolationForest training & anomaly scoring |
| `test_injectors.py` | 6 | Speeding, GPS teleport, straightlining, duplicate, peer deviation injectors |
| `test_synthetic_clean_data.py` | 2 | Clean population generator & determinism checks |
| `test_harness.py` | 1 | End-to-end evaluation harness pipeline |

---

## 📄 Privacy Compliance & References

| Model | Reference |
|-------|-----------|
| k-Anonymity | Sweeney, L. (2002). k-anonymity: A model for protecting privacy. |
| l-Diversity | Machanavajjhala et al. (2007). l-diversity: Privacy beyond k-anonymity. |
| Differential Privacy | Dwork & Roth (2014). The Algorithmic Foundations of Differential Privacy. |
| k-Randomized Response | Kairouz et al. (2016). Discrete Distribution Estimation under Local Privacy. |
| IsolationForest | Liu, Ting, Zhou (2008). Isolation Forest for Anomaly Detection. |
| PII Redaction | Microsoft Presidio — NLP-based entity recognition and anonymization. |

---

*Built as a Final Year Project demonstrating privacy-engineering principles in a full-stack production application.*
