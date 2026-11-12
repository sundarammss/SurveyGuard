# SurveyGuard — System Architecture

## 1. Overall Architecture

**Pattern:** Layered Monolith (Backend) + Single-Page Application (Frontend) + Async Task Queue

The system follows a monolithic backend architecture with clear separation of concerns across layers: Router → Controller (routers) → Service → Repository (SQLAlchemy ORM). The frontend is a fully decoupled SPA. Async tasks are offloaded to Celery workers via Redis broker.

**Major Components:**
- **React 19 SPA** — Survey builder, enumerator interface, admin dashboards, anonymization hub, analytics
- **FastAPI Backend** — REST API gateway, authentication, business logic, ML inference orchestration
- **MySQL Database** — Persistent storage for users, surveys, responses, fraud scores, anonymization runs
- **Redis** — Celery message broker + result backend + real-time progress counters
- **Celery Workers** — Async anonymization pipeline (k-anonymity, l-diversity, PII redaction)
- **Microsoft Presidio** — HTTP microservices for PII detection (analyzer) and redaction (anonymizer)
- **OpenRouter API** — LLM gateway for AI question generation and branch logic suggestions
- **scikit-learn IsolationForest** — Fraud detection ML model (in-process, no separate service)

---

## 2. Frontend

- **Framework:** React 19 + TypeScript 6.0
- **Build Tool:** Vite 8.x with `@vitejs/plugin-react`, `@tailwindcss/vite`, and `@tanstack/router-plugin`
- **Routing:** `@tanstack/react-router` — file-based, type-safe, auto code-splitting
- **State Management:** `@tanstack/react-query` (server state), XState 5 (survey navigator finite state machine), React Context (sidebar collapse)
- **Forms:** `@tanstack/react-form`
- **Tables:** `@tanstack/react-table`
- **Charts:** Recharts v3 (bar, line, distribution charts)
- **Styling:** TailwindCSS v4, custom dark theme with emerald accent
- **Animation:** Motion (Framer Motion v12)
- **Validation:** Zod v4 (shared TypeScript types + runtime validation)
- **Icons:** Lucide React
- **Utilities:** `date-fns` (date bucketing), `html-to-image` (PNG chart export), `tailwind-merge`, `@xyflow/react` (branch logic flow editor)

**Folder Structure:**

```
frontend/
  src/
    main.tsx                              # Entry: RouterProvider + QueryClientProvider
    index.css                             # TailwindCSS v4 + dark theme tokens
    routeTree.gen.ts                      # Auto-generated route tree
    routes/
      __root.tsx                          # Root layout, toast provider, auth init
      index.tsx                           # Redirect to /login or /admin or /enumerator
      login/
        login.tsx                         # Layout with branding
        login/index.tsx                   # Portal selector (3 role cards)
        login/admin.tsx                   # Admin login
        login/enumerator.tsx              # Enumerator login
        login/organization.tsx            # Organization login
      admin/
        admin.tsx                         # Layout with sidebar + auth guard
        admin/index.tsx                   # Dashboard with stat cards
        admin/surveys/
          index.tsx                       # Survey list
          new.tsx                         # Create survey + AI generation
          $surveyId.tsx                   # Survey builder + branch logic
        admin/anonymization/
          index.tsx                       # Unified Anonymization Hub (2 tabs)
          $surveyId.tsx                   # Per-survey pipeline detail
        admin/fraud/
          index.tsx                       # Fraud scores list
          $scoreId.tsx                    # Score detail view
        admin/analytics/parquet.tsx       # Survey Analytics workspace (tabs: Overview/Questions/Cross-tab/Data quality/Pipeline) over DuckDB/Parquet
        admin/datasets/
          index.tsx                       # External datasets management
          $datasetId/synthetic-demo.tsx   # DP demo page
      enumerator/
        enumerator.tsx                    # Layout + auth guard
        enumerator/index.tsx              # Active surveys list
        enumerator/surveys/$surveyId.tsx  # Survey taking interface
    components/
      layout/
        Header.tsx
        Sidebar.tsx                       # Role-based navigation
        SidebarContext.tsx                # Collapse state (localStorage)
        PageContainer.tsx
        JobNotificationPanel.tsx
      ui/                                # 12 reusable components
        Badge.tsx, Button.tsx, Card.tsx, EmptyState.tsx,
        Input.tsx, LoadingSpinner.tsx, Modal.tsx, Select.tsx,
        StatusBadge.tsx, Table.tsx, Tabs.tsx, Toast.tsx
      charts/
        AnswerDistribution.tsx
        FraudDistribution.tsx
        ResponsesOverTime.tsx
      survey-builder/
        BranchEdge.tsx, ConditionPanel.tsx, FlowEditor.tsx, QuestionNode.tsx
    lib/
      api.ts                             # Fetch wrapper with cookie auth
      queries.ts                         # All TanStack Query hooks
      schemas.ts                         # Zod schemas + TypeScript interfaces
      survey-machine.ts                  # XState state machine (branch logic)
```

**Main Pages:**
1. **Login Portal** — 3-role card selector → admin/org/enumerator login forms
2. **Admin Dashboard** — 4 stat cards (surveys, responses, fraud, anonymization)
3. **Survey Builder** — Create/edit surveys, add questions (with AI generation), manage branch logic via React Flow
4. **Anonymization Hub** — Two-tab view: platform surveys + external datasets; pipeline controls
5. **Fraud Scores** — Score list with filtering/sorting, detail view with response data, manual review workflow
6. **Analytics Dashboard** — Response trends, fraud distribution, answer frequency, k-anonymity metrics
7. **Datasets** — Upload CSV/Excel, column role mapping, run anonymization, DP demo, purge
8. **Enumerator Interface** — Active surveys list, survey-taking with branch logic execution, GPS capture

**Authentication Flow:**
- User selects role on login portal (admin/enumerator/organization)
- Submits credentials to `POST /api/auth/login`
- Server validates credentials against bcrypt hash; returns JWT in httpOnly cookie
- Frontend includes cookie automatically via `credentials: 'include'`
- `GET /api/auth/me` hydrates user state on app load
- Route guards: `require_role` FastAPI dependency; frontend layout checks redirect to login

**API Communication:**
- Custom fetch wrapper (`api.ts`) with methods for GET/POST/PUT/PATCH/DELETE
- Automatic `credentials: 'include'` for session cookies
- `ApiClientError` class for non-OK responses
- Vite dev server proxies `/api` → `http://localhost:8000`

---

## 3. Backend

- **Framework:** FastAPI (Python 3.14+) with lifespan events
- **Entry Point:** `backend/main.py` — creates app, includes all routers, runs uvicorn on port 8000
- **Dependency Injection:** FastAPI `Depends()` — `get_db()` for SQLAlchemy sessions, `get_current_user()` for auth, `require_role(role)` for authorization

**Folder Structure:**

```
backend/
  main.py                   # FastAPI entry point, CORS, router includes
  app/
    config.py               # Pydantic Settings (env vars)
    database.py             # SQLAlchemy engine + SessionLocal + Base
    auth.py                 # JWT + bcrypt + get_current_user + require_role
    celery_app.py           # Celery app factory (Redis broker/backend)
    schemas.py              # Pydantic request/response models
    seed.py                 # Database seeder (admin/org/enumerator + test data)
    models/
      __init__.py           # User, Survey, Question, BranchRule, Response,
                            # Answer, FraudScore, AnonymizedRecord,
                            # AnonymizationRun, AnonymizedResponse
      dataset.py            # UploadedDataset, UploadedDatasetRow, DatasetColumnMapping
    routers/
      auth.py               # POST /api/auth/login, logout, GET /me
      surveys.py            # CRUD surveys, questions, branch rules
      responses.py          # POST/GET survey responses
      ai.py                 # POST generate-questions, suggest-branch-logic
      fraud.py              # POST trigger scoring, GET scores, PATCH status
      anonymization.py      # Legacy sync + new Celery async pipeline endpoints
      analytics.py          # GET dashboard stats + DuckDB/Parquet aggregates
      datasets.py           # Upload, map, purge, DP demo
    services/
      ai_service.py                   # LiteLLM integration for question/branch generation
      fraud_service.py                # IsolationForest + feature engineering
      anonymization_service.py        # Legacy sync k-anonymity + Presidio
      anonymization/
        __init__.py
        tasks.py                      # Celery async pipeline (620 lines)
        generalizers.py               # GPS, duration, date generalization
        pii_engine.py                 # Presidio HTTP client + India regex patterns
      dataset/
        upload.py                     # CSV/Excel parsing + validation
      synthetic_demo/
        noise_mechanism.py            # OpenDP Laplace + k-RR (296 lines)
  tests/
    services/
      test_noise_mechanism.py         # 27 tests
      test_generalizers.py            # Unit tests
      test_pii_engine.py              # Integration tests with HTTP mocking
      test_dataset_upload.py          # Unit tests
    routers/
      test_datasets_router.py         # Integration tests
    test_anonymization_pipeline.py    # Full pipeline integration test
    test_dataset_anonymization_pipeline.py
  pyproject.toml
  alembic.ini
  migrations/                         # Alembic DB migrations
  .env
```

**Layers:**

| Layer | Path | Responsibility |
|-------|------|---------------|
| **Router** | `app/routers/*.py` | HTTP route definitions, path params, query params, request body parsing, response serialization |
| **Controller** | (inline in routers) | Orchestration, calling services, handling responses/errors |
| **Service** | `app/services/*.py` | Business logic, ML inference, LLM calls, anonymity algorithms |
| **Repository** | (SQLAlchemy ORM) | Data access via `app/models/*.py`, queries in routers/services |
| **Task** | `app/services/anonymization/tasks.py` | Celery async job definitions |

**Authentication:**
- **Password Hashing:** bcrypt via `hash_password()` / `verify_password()`
- **JWT:** PyJWT, HS256 algorithm, `sub` = user ID, expiry = 60 min (configurable)
- **Cookie-based:** JWT stored in httpOnly cookie named `access_token`
- **Dependency:** `get_current_user()` reads cookie, decodes JWT, queries DB; `require_role("admin")` allows admin + organization

**Middleware:**
- CORS Middleware — configured via `settings.CORS_ORIGINS` (default `http://localhost:5173`)

**Validation:** Pydantic v2 schemas in `app/schemas.py` and inline in routers; OpenAPI auto-generated

**Error Handling:** FastAPI `HTTPException` with status codes; Celery `link_error` callback `mark_run_failed`

---

## 4. Database

- **Type:** MySQL 8.x
- **ORM:** SQLAlchemy 2.0 (declarative base)
- **Driver:** PyMySQL
- **Migrations:** Alembic

**Tables/Entities and Relationships:**

```
users (id, name, email, password_hash, role)
  |
  |--< surveys (id, title, description, created_by -> users.id, created_at, is_active)
  |     |
  |     |--< questions (id, survey_id -> surveys.id, text, type, options_json,
  |     |               order, ai_generated, validation_status)
  |     |
  |     |--< branch_rules (id, survey_id -> surveys.id, from_question_id -> questions.id,
  |     |                  condition_json, to_question_id -> questions.id)
  |     |
  |     |--< responses (id, survey_id -> surveys.id, enumerator_id -> users.id,
  |                     submitted_at, duration_seconds, gps_lat, gps_lng)
  |           |
  |           |--< answers (id, response_id -> responses.id, question_id -> questions.id,
  |           |            value, answer_duration_seconds)
  |           |
  |           |--< fraud_scores (id, response_id -> responses.id [unique], score,
  |           |                  features_json, explanation, status)
  |           |
  |           |--< anonymized_records (id, response_id -> responses.id,
  |                                    generalized_fields_json, risk_metric)
  |
  |--< responses (enumerator_id)

anonymization_runs (id, survey_id -> surveys.id [nullable], source_type,
|                   dataset_id -> uploaded_datasets.id [nullable], status,
|                   k_threshold, l_diversity_threshold, progress_pct,
|                   total_records, processed_records, started_at, completed_at,
|                   error_message, created_by -> users.id, created_at)
|
|--< anonymized_responses (id, run_id -> anonymization_runs.id,
                           original_response_id -> responses.id [nullable],
                           anonymized_payload, equivalence_class_key, created_at)

uploaded_datasets (id, filename, uploaded_by -> users.id, row_count,
|                  column_names, status, created_at, purged_at)
|
|--< uploaded_dataset_rows (id, dataset_id -> uploaded_datasets.id,
|                           row_index, raw_data)
|
|--< dataset_column_mappings (id, dataset_id -> uploaded_datasets.id,
                              column_name, role)
```

**Important Indexes:**
- `users.email` — unique index
- `responses.survey_id` — ForeignKey
- `anonymized_responses.equivalence_class_key` — explicit index (SHA-256 lookup for k-anonymity grouping)
- `fraud_scores.response_id` — unique constraint
- `anonymized_responses (run_id, original_response_id)` — unique constraint (idempotency)

**Database Flow:**
FastAPI routers receive `db: Session = Depends(get_db())` which yields a session from `SessionLocal()` bound to the MySQL engine. Celery tasks create their own sessions via `SessionLocal()` directly.

---

## 5. Machine Learning / AI

### 5a. Fraud Detection (scikit-learn IsolationForest) — IN-PROCESS

- **Model:** `sklearn.ensemble.IsolationForest`
- **Hyperparameters:** contamination=0.1, n_estimators=100, random_state=42
- **Training:** No pre-training; model is fitted on-the-fly per scoring request
- **Inference:** `decision_function()` returns raw anomaly scores, normalized to 0-1 via min-max scaling
- **Engineered Features (5 per response):**
  1. `duration_zscore` — z-score of response completion time vs survey mean
  2. `gps_deviation` — haversine distance from enumerator's GPS centroid (km)
  3. `straightlining_score` — proportion of identical consecutive answers
  4. `duplicate_similarity` — max Jaccard similarity vs other responses by same enumerator
  5. `peer_deviation` — cosine distance of answer vector vs survey-wide distribution
- **Storage:** Scores saved to `fraud_scores` table with JSON feature dump and human-readable explanation

### 5b. LLM Integration (LiteLLM / OpenRouter) — HTTP API

- **Provider:** OpenRouter API (configurable via `OPENROUTER_API_KEY` and `LLM_MODEL`)
- **Gateway:** LiteLLM Python library (supports 100+ models through unified interface)
- **Default Model:** `openrouter/google/gemma-4-26b-a4b-it:free`
- **AI Question Generation:** `POST /api/ai/generate-questions` — sends survey topic + requested count, receives structured JSON with question text, type, options
- **AI Branch Logic:** `POST /api/ai/suggest-branch-logic` — sends survey questions, receives conditional skip rules
- **Validation:** Generated questions validated for length, options count, leading phrases

### 5c. Differential Privacy (OpenDP) — IN-PROCESS

- **Library:** `opendp` v0.15.1
- **Laplace Mechanism:** `add_laplace_noise()` — Discrete Laplace for numeric columns; scale = (max - min) / epsilon
- **k-Randomized Response:** `perturb_categorical()` — for categorical columns; P(keep) = e^e / (e^e + k - 1)
- **Orchestrator:** `generate_noised_dataset()` applies per-column mechanism, drops direct identifiers, passes through free_text/gps/date/duration/ignore

### 5d. PII Redaction (Microsoft Presidio) — HTTP EXTERNAL SERVICE

- **Presidio Analyzer** (`:5002`) — NLP entity detection (names, emails, phones, etc.)
- **Presidio Anonymizer** (`:5001`) — Text replacement with placeholder tokens
- **India-specific patterns:** PAN, Aadhaar, Indian phone, passport, driver license, DOB, employee ID, address — via regex fallback
- **Fail-closed:** If Presidio is unreachable, `redact_free_text()` logs warning and sets `redaction_failed=True` in payload (pipeline continues)

**How Backend Communicates with ML:**
- IsolationForest: imported directly in `fraud_service.py`, trained/scored in-process
- LLM: HTTP POST via LiteLLM to OpenRouter API
- OpenDP: imported directly in `noise_mechanism.py`, executed in-process
- Presidio: HTTP POST to local Presidio containers (port 5001, 5002)

---

## 6. External Services

| Service | Endpoint | Purpose | Authentication |
|---------|----------|---------|---------------|
| **MySQL 8.x** | `DATABASE_URL` | Primary database | Username/password |
| **Redis** | `REDIS_URL` | Celery broker + result backend + progress counters | None (local) |
| **Microsoft Presidio Analyzer** | `http://localhost:5002` | Detect PII entities in text | None (local container) |
| **Microsoft Presidio Anonymizer** | `http://localhost:5001` | Redact PII entities with placeholders | None (local container) |
| **OpenRouter API** | `https://openrouter.ai/api/v1` | LLM question/branch generation | `OPENROUTER_API_KEY` |

**Environment Variables:**

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `mysql+pymysql://root:...@localhost/surveyguard` | MySQL connection string |
| `SECRET_KEY` | `surveyguard-dev-secret-key-...` | JWT signing secret |
| `LLM_MODEL` | `openrouter/google/gemma-4-26b-a4b-it:free` | OpenRouter model ID |
| `OPENROUTER_API_KEY` | -- | OpenRouter API key |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection string |
| `PRESIDIO_ANALYZER_URL` | `http://localhost:5002` | Presidio analyzer endpoint |
| `PRESIDIO_ANONYMIZER_URL` | `http://localhost:5001` | Presidio anonymizer endpoint |
| `CORS_ORIGINS` | `["http://localhost:5173"]` | Allowed CORS origins |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | JWT expiry |

---

## 7. Data Flow

### User Logs In
1. User selects role card on login portal -> navigates to `/login/admin` (or enumerator/org)
2. Fills email + password -> `POST /api/auth/login` with JSON body
3. FastAPI router queries `users` table by email -> `verify_password()` with bcrypt
4. On success: `create_access_token()` generates JWT with `sub` = user ID, `exp` = now + 60 min
5. Response sets `Set-Cookie: access_token=<jwt>; HttpOnly; Path=/`
6. Frontend reads cookie automatically -> app navigates to `/admin` or `/enumerator` based on role
7. On page load: `GET /api/auth/me` reads cookie -> returns `UserResponse`
8. TanStack Query caches user data; route guards redirect if missing/unauthorized

### Admin Creates a Survey
1. Admin navigates to `/admin/surveys/new`, fills title + description
2. Can click "AI Generate Questions" -> `POST /api/ai/generate-questions` sends `{survey_context, num_questions}`
3. Backend calls LiteLLM -> OpenRouter API -> returns structured question candidates
4. Admin accepts/rejects candidates -> adds questions to survey
5. Admin can define branch logic manually (React Flow visual editor) or via AI: `POST /api/ai/suggest-branch-logic`
6. On save: `POST /api/surveys/` -> creates survey record; `POST /api/surveys/{id}/questions` -> creates question records; `POST /api/surveys/{id}/branch-rules` -> saves branch rules
7. Admin activates survey (`is_active = True`) -> visible to enumerators

### User (Enumerator) Submits a Response
1. Enumerator logs in, sees active surveys at `/enumerator`
2. Clicks "Start Survey" -> navigates to `/enumerator/surveys/{id}`
3. XState survey machine loads survey structure + branch rules
4. Enumerator answers each question; branch rules dynamically skip/show questions
5. Each answer records `answer_duration_seconds`; question transitions logged
6. Browser geolocation API captures GPS coordinates upon submission
7. On submit: `POST /api/surveys/{id}/responses` sends answers array + GPS + total duration
8. Backend creates `Response` + `Answer` records in single transaction
9. Response immediately available for fraud scoring and anonymization

### Fraud Detection is Executed
1. Admin triggers scoring: `POST /api/fraud/score/{survey_id}`
2. `score_survey_responses()` loads all responses + answers for that survey
3. Prefetches: answers_by_response, durations, responses_by_enumerator, all_values, response_vectors
4. For each response: `compute_features()` calculates 5 engineered features
5. Builds feature DataFrame -> fits `IsolationForest(contamination=0.1)` -> `decision_function()`
6. Normalizes raw anomaly scores to [0, 1] where higher = more suspicious
7. Saves `FraudScore` records with features + human-readable explanation
8. Admin reviews scores in fraud dashboard -> can PATCH status: `reviewed`, `confirmed_fraud`, `dismissed`

### Reports are Generated (Analytics)
1. Admin visits `/admin/analytics/parquet`
2. Frontend calls:
   - `GET /api/analytics/dashboard` -- aggregate stats for `/admin` (survey count, response count, pending fraud, latest run)
   - `GET /api/analytics/parquet/summary|trend|missing/{survey_id}` -- DuckDB aggregates over published Parquet
   - `GET /api/analytics/parquet/answer-distribution|numeric-summary/{survey_id}/{question_id}` -- per-question breakdowns
   - `GET /api/analytics/parquet/completion/{survey_id}` -- submission-level completion stats + answer-depth buckets
   - `GET /api/analytics/parquet/cross-tab/{survey_id}?row_question_id=&col_question_id=` -- categorical cross-tabulation (option-level for multi-select)
3. Backend queries DuckDB over the atomically published Parquet generations (`submitted_at`, typed values, PII-redacted text)
4. Returns JSON -> Recharts renders bar/line/donut charts; tables export as CSV; charts export as PNG via `html-to-image`

---

## 8. Security

| Feature | Implementation |
|---------|---------------|
| **JWT** | HS256, `PyJWT.encode/decode`, 60-min expiry, stored in httpOnly cookie |
| **Password Hashing** | bcrypt via `bcrypt.hashpw()` with `gensalt()` |
| **Authorization** | `require_role(role)` FastAPI dependency -- checks `current_user.role`; admin role allows admin + organization |
| **Input Validation** | Pydantic v2 schemas on all endpoints (auto-reject malformed requests) |
| **Rate Limiting** | None implemented |
| **CORS** | FastAPI CORSMiddleware with configurable `allow_origins` (default `http://localhost:5173`), credentials enabled |
| **Cookie Security** | httpOnly flag set on `access_token` cookie |
| **SQL Injection** | Mitigated by SQLAlchemy ORM parameterized queries |
| **Data Privacy** | k-anonymity, l-diversity, PII redaction, differential privacy, purge capability |

---

## 9. Deployment

**Current State:** No Docker/CI-CD configuration files exist in the repository. Deployment is manual.

**Production Architecture (inferred from README):**

```
Browser --HTTPS--> Nginx --proxy--> FastAPI (:8000)
                                    |
                                    |-- MySQL (:3306)
                                    |-- Redis (:6379)
                                    |-- Celery Worker (async tasks)
                                    |-- Presidio Analyzer (:5002)
                                    |-- Presidio Anonymizer (:5001)
```

**Startup Commands:**

```bash
# Backend
uvicorn app.main:app --reload --port 8000

# Celery Worker
celery -A app.celery_app worker --loglevel=info

# Presidio (Docker containers)
docker run -p 5001:3000 mcr.microsoft.com/presidio-anonymizer
docker run -p 5002:3000 mcr.microsoft.com/presidio-analyzer

# Frontend dev
pnpm dev    # Vite dev server -> http://localhost:5173

# Frontend production
pnpm build  # Output in dist/
```

**No Docker Compose, Dockerfile, Nginx conf, or CI/CD pipeline exist in the codebase.**

---

## 10. Project Structure (Every Important Folder)

| Folder | Responsibility |
|--------|---------------|
| `backend/` | FastAPI Python backend |
| `backend/app/` | Application package (config, database, auth, schemas, seed) |
| `backend/app/models/` | SQLAlchemy ORM entity definitions |
| `backend/app/routers/` | HTTP route definitions (8 routers) |
| `backend/app/services/` | Business logic, ML, LLM, anonymization algorithms |
| `backend/app/services/anonymization/` | Celery tasks, generalizers, PII engine |
| `backend/app/services/dataset/` | CSV/Excel upload parsing |
| `backend/app/services/synthetic_demo/` | OpenDP differential privacy mechanisms |
| `backend/tests/` | Backend test suite (7 test files, 27+ tests) |
| `backend/migrations/` | Alembic database migration scripts |
| `frontend/` | React 19 frontend |
| `frontend/src/routes/login/` | Login portal (3 role-based forms) |
| `frontend/src/routes/admin/` | Admin pages (dashboard, surveys, anonymization, fraud, analytics, datasets) |
| `frontend/src/routes/enumerator/` | Enumerator survey-taking interface |
| `frontend/src/components/layout/` | Sidebar, header, page container, job notifications |
| `frontend/src/components/ui/` | 12 reusable UI primitives |
| `frontend/src/components/charts/` | Recharts chart components (3) |
| `frontend/src/components/survey-builder/` | React Flow survey editor components |
| `frontend/src/lib/` | API client, TanStack Query hooks, Zod schemas, XState machine |
| `skills/` | Frontend design guidance documentation |

---

## 11. Architecture Relationships

```
Frontend (React 19 SPA, :5173)
    -> HTTP/JSON API
    -> Backend FastAPI (:8000)

Backend (FastAPI)
    -> MySQL Database (SQLAlchemy ORM)
    -> Redis (Celery broker/backend + progress counters)
    -> Presidio Analyzer (HTTP :5002)
    -> Presidio Anonymizer (HTTP :5001)
    -> OpenRouter LLM API (HTTP via LiteLLM)

Backend -> Celery Workers (via Redis)
    Celery Workers
        -> MySQL Database
        -> Presidio Analyzer (HTTP :5002)
        -> Presidio Anonymizer (HTTP :5001)
        -> Redis (progress counters)

Backend -> scikit-learn IsolationForest (in-process)

Backend -> OpenDP library (in-process)
```

---

## 12. SYSTEM ARCHITECTURE SUMMARY

### Components:
- **React SPA** -- Frontend UI (survey builder, enumerator interface, admin dashboards, analytics)
- **FastAPI Server** -- REST API gateway, auth, business logic, ML orchestration, LLM proxy
- **MySQL Database** -- Persistent store for all entities (users, surveys, responses, fraud scores, anonymization runs)
- **Redis** -- Celery message broker/result backend, real-time anonymization progress counters
- **Celery Workers** -- Async batch processing for k-anonymity/l-diversity/PII-redaction pipeline
- **Presidio Analyzer** -- HTTP microservice for PII entity detection (names, emails, phones, SSNs, etc.)
- **Presidio Anonymizer** -- HTTP microservice for PII text redaction/placeholder replacement
- **OpenRouter (LLM API)** -- External AI service for question generation and branch logic suggestions
- **IsolationForest (scikit-learn)** -- In-process ML model for fraud detection (trained on-the-fly)
- **OpenDP Library** -- In-process differential privacy mechanisms (Laplace, k-Randomized Response)

### Connections:
- React SPA -> FastAPI Server (HTTP/JSON, cookie-based auth)
- FastAPI Server -> MySQL (SQLAlchemy ORM sessions)
- FastAPI Server -> Redis (Celery task dispatch, progress reads)
- FastAPI Server -> Presidio Analyzer (:5002) (HTTP PII detection)
- FastAPI Server -> Presidio Anonymizer (:5001) (HTTP PII redaction)
- FastAPI Server -> OpenRouter API (HTTPS, LiteLLM gateway)
- Celery Workers -> MySQL (database sessions for batch inserts)
- Celery Workers -> Redis (task consumption, progress writes)
- Celery Workers -> Presidio Analyzer (:5002)
- Celery Workers -> Presidio Anonymizer (:5001)
- FastAPI Server -> IsolationForest (in-process Python import)
- FastAPI Server -> OpenDP (in-process Python import)

### Technologies:
- **Frontend:** React 19, TypeScript 6.0, Vite 8.x, TanStack Router/Query/Form/Table, XState 5, Recharts 3, TailwindCSS v4, Motion 12, Zod 4, Lucide React, React Flow 12
- **Backend:** Python 3.14, FastAPI, SQLAlchemy 2.0, PyMySQL, Celery, Redis, bcrypt, PyJWT, Pydantic v2
- **ML/AI:** scikit-learn (IsolationForest), LiteLLM/OpenRouter, OpenDP v0.15.1, Microsoft Presidio
- **Data:** pandas 3.0, numpy
- **Infrastructure:** MySQL 8.x, Redis, Docker (Presidio only)
- **Testing:** pytest 9.x, respx, Vitest 4.x

### Authentication:
- Three roles: **admin**, **organization**, **enumerator** (each with separate login path)
- bcrypt password hashing
- JWT (HS256) stored in httpOnly cookie named `access_token`
- 60-minute token expiry (configurable via `ACCESS_TOKEN_EXPIRE_MINUTES`)
- FastAPI `Depends()` guard: `require_role("admin")` grants admin + organization access
- Frontend route layouts enforce role separation; redirect to `/login` if unauthenticated

### Database:
- **Type:** MySQL 8.x
- **ORM:** SQLAlchemy 2.0 (declarative)
- **11 tables:** users, surveys, questions, branch_rules, responses, answers, fraud_scores, anonymized_records, anonymization_runs, anonymized_responses, uploaded_datasets, uploaded_dataset_rows, dataset_column_mappings
- **Key relationships:** Survey -> Questions/Rules/Responses (1:N), Response -> Answers/FraudScore (1:N/1:1), AnonymizationRun -> AnonymizedResponse (1:N), Dataset -> Rows/Mappings (1:N)
- **Migrations:** Alembic (2 migration files)

### ML Pipeline:
- **Fraud Detection:** Compute 5 engineered features -> fit IsolationForest (contamination=0.1) -> normalize anomaly scores to [0,1] -> store with explanation. No persisted model (re-fitted per request).
- **LLM AI:** LiteLLM sends prompt to OpenRouter -> parse structured JSON response -> validate -> return to client.
- **PII Redaction (AI-adjacent):** Presidio Analyzer detects entities via NLP -> Anonymizer replaces with placeholders -> falls back to regex patterns for India-specific identifiers.
- **Differential Privacy:** OpenDP Laplace noise for numerics + k-RR for categoricals -> distribution comparison charts. Epsilon configurable (0.1-5.0). Cross-column correlations NOT preserved.

### External Services:
- **OpenRouter API** -- LLM gateway (AI question/branch generation). Required env: `OPENROUTER_API_KEY`
- **Microsoft Presidio** -- Two Docker containers (analyzer:5002, anonymizer:5001) for PII detection/redaction
- **MySQL** -- Local or remote database
- **Redis** -- Local or remote for Celery

### Data Flow:
1. **Login:** User submits credentials -> bcrypt verification -> JWT issued as httpOnly cookie
2. **Survey Creation:** Admin creates survey -> optionally generates questions/branch logic via LLM -> saves to MySQL
3. **Response Submission:** Enumerator answers survey (XState-executed branch logic) -> GPS captured -> POST to backend -> Response + Answer records created
4. **Fraud Detection:** Admin triggers scoring -> 5 features computed per response -> IsolationForest fitted -> scores normalized -> FraudScore records saved -> manual review workflow
5. **Anonymization:** Admin configures k/l thresholds -> POST creates AnonymizationRun (status=queued) -> Celery start_anonymization_run -> batch processing (500/batch) -> GPS generalization, duration bucketing, date truncation, Presidio PII redaction -> k-anonymity check -> coarsening ladder (3 passes max) -> finalize -> download as CSV/JSON
6. **Analytics:** Frontend queries aggregate endpoints -> SQL GROUP BY/COUNT -> JSON -> Recharts renders trends/distributions
7. **DP Demo:** Uploaded dataset -> column role mapping -> OpenDP per-column noise (Laplace/k-RR) -> side-by-side distribution charts with epsilon slider

---

*Generated from source code analysis. This document is intended for creating professional AWS/C4/Microsoft Visio style system architecture diagrams.*
