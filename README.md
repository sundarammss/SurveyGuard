# SurveyGuard 🛡️

**SurveyGuard** is a production-grade, end-to-end privacy-preserving survey management platform built as a final-year project. It covers the full lifecycle of survey data: creation, collection by enumerators, fraud detection, K-anonymity/L-diversity anonymization, PII redaction via Microsoft Presidio, differential privacy simulation using IBM OpenDP, and rich visual analytics — all within a single unified platform.

---

## 📋 Table of Contents

1. [Feature Overview](#-feature-overview)
2. [Detailed Feature Documentation](#-detailed-feature-documentation)
   - [Authentication & Role-Based Access](#1--authentication--role-based-access)
   - [Survey Management](#2--survey-management)
   - [AI-Powered Survey Generation](#3--ai-powered-survey-generation)
   - [Conditional Branch Logic](#4--conditional-branch-logic)
   - [Enumerator Survey Collection](#5--enumerator-survey-collection)
   - [Fraud Detection](#6--fraud-detection)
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
| 4 | **AI Branch Logic** | AI suggests conditional skip/jump rules based on question flows |
| 5 | **Enumerator Interface** | Mobile-friendly survey form with branch logic execution |
| 6 | **Fraud Detection** | Automated risk scoring per enumerator; flag suspicious submissions |
| 7 | **Anonymization Hub** | Unified UI for both survey-response and external-file anonymization |
| 8 | **K-Anonymity Pipeline** | k-anonymity + l-diversity on survey responses via async Celery workers |
| 9 | **External Dataset Pipeline** | Upload CSV/Excel, map column roles, run k-anonymity, purge raw data |
| 10 | **DP Synthetic Demo** | OpenDP Laplace + k-RR mechanisms, ε-slider, side-by-side distribution charts |
| 11 | **Analytics Dashboard** | Response trends, fraud distribution, answer frequency, k-anonymity metrics |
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
- Add / edit / delete questions with multiple question types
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

### 4. 🔀 Conditional Branch Logic

AI-assisted and manually configurable skip/jump rules for dynamic survey flows.

**Features:**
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

### 5. 📱 Enumerator Survey Collection

Mobile-friendly survey-taking interface at `/enumerator`.

**Features:**
- Lists all active surveys assigned to the enumerator
- Executes conditional branch logic in real time — questions are shown/skipped based on answers
- Captures GPS coordinates (browser geolocation API), submission timestamp, and duration
- Responses are immediately available for admin review and anonymization
- Clean single-page form UX with progress indication

---

### 6. 🚨 Fraud Detection

Automated suspicion scoring for every survey submission at `/admin/fraud`.

**Features:**
- **Risk Score Calculation**: Each submission receives a `suspicion_score` (0–100) based on:
  - Submission speed (too fast = suspicious)
  - GPS coordinate anomalies (impossible travel distance)
  - Response uniformity (all same answers = suspicious)
  - Duplicate detection
- **Score Dashboard**: Browse all fraud scores with filtering and sorting
- **Score Detail View**: Per-submission breakdown with raw response data
- **Manual Review**: Admins can mark scores as reviewed / confirmed fraud / cleared
- **Fraud Summary API**: Aggregated stats for analytics

**API Endpoints:**
```
POST  /api/fraud/score/{survey_id}    Trigger fraud scoring for a survey
GET   /api/fraud/scores               List all fraud scores (filterable)
GET   /api/fraud/scores/{score_id}    Get individual score details
PATCH /api/fraud/scores/{score_id}    Update review status
GET   /api/fraud/summary              Aggregated fraud statistics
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
| **PII Redaction** | Free-text answers processed by **Microsoft Presidio** over HTTP to detect and mask names, emails, phone numbers, etc. |
| **Suppression** | Records that cannot be placed in a valid equivalence class are suppressed from release |

**Pipeline Execution:**
- Celery + Redis async background workers — no request timeout risk for large datasets
- Real-time progress polling (every 2 seconds) with animated progress bar
- Status badges: Queued → Running → Completed / Failed
- Toast notifications on terminal state transitions

**Run History:**
- Full history of all runs per survey, clickable to view any past report
- Latest run auto-loaded on page open (automatic state restoration)

**Export:**
- Download anonymized release as **CSV** or **JSON**
- Shows count of PII redaction failures with row-level flags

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
| `gps_lat` / `gps_lon` | **Generalized** to 1 decimal place (must be mapped as a pair) |
| `date` | **Truncated** to date-only (time stripped) |
| `duration_seconds` | **Bucketized** into time ranges |
| `sensitive` | Passed through (used in l-diversity enforcement) |
| `ignore` | Passed through unchanged |

3. **Run Pipeline** — Set k-threshold; Celery job applies all transformations
4. **View Results** — Inspect anonymized records in a paginated preview modal
5. **Download** — Export anonymized release as CSV or JSON
6. **Purge** — Permanently delete raw pre-anonymization rows for compliance
7. **DP Demo** — Launch differential privacy simulation (see §10)

**API Endpoints:**
```
POST   /api/datasets/upload                           Upload CSV/Excel file
POST   /api/datasets/{dataset_id}/mapping             Save column role mapping
GET    /api/datasets/{dataset_id}                     Get dataset + mapping info
GET    /api/datasets/                                 List all datasets (paginated)
DELETE /api/datasets/{dataset_id}                     Purge raw dataset rows
GET    /api/datasets/{dataset_id}/anonymized/download  Download anonymized release
POST   /api/datasets/{dataset_id}/synthetic-demo      Run DP synthetic distribution demo
```

---

### 10. 🔬 Differential Privacy Synthetic Distribution Demo

Interactive privacy-budget demonstration at `/admin/datasets/$datasetId/synthetic-demo`.

**What it does:**
Applies formal ε-Differential Privacy mechanisms to each column independently and renders side-by-side Real vs. DP-Noised distribution charts, demonstrating how the overall shape is preserved while individual values are altered.

**Privacy Mechanisms (OpenDP):**

| Column Type | Mechanism | Formula |
|-------------|-----------|---------|
| **Numeric** (`quasi_identifier` / `sensitive`) | OpenDP Discrete Laplace | Scale = (max − min) / ε; clipped to [min, max] |
| **Categorical** (`quasi_identifier` / `sensitive`) | OpenDP k-Randomized Response | P(keep) = eᵉ / (eᵉ + k − 1) |
| `direct_identifier` | Dropped | Never noised or released |
| `free_text` / `gps` / `date` / `duration` / `ignore` | Passed through | No distribution chart generated |

**UI Controls:**
- **ε slider** (0.1 → 5.0):
  - `ε = 0.1` → *Very strong privacy (very noisy)*
  - `ε = 1.0` → *Strong privacy*
  - `ε = 2.0` → *Moderate privacy*
  - `ε = 3.5` → *Mild privacy*
  - `ε = 5.0` → *Weak privacy (close to real distribution)*
- **Generate Comparison** button — triggers synchronous POST (fast for ≤10,000 rows)
- Per-chart **PNG export** via `html-to-image`
- Summary stats: total rows, columns charted, dropped direct-identifier columns, ε used

**Persistent disclaimer banner (always visible, not hidden in tooltip):**
> This demo perturbs each column independently. Cross-column relationships (correlations) are NOT preserved. This is a distribution-shape preview only, not full synthetic data generation.

**Tests:** 27/27 pytest unit tests passing across all 4 mechanism functions.

---

### 11. 📊 Analytics Dashboard

Comprehensive data analytics at `/admin/analytics`.

**Sections:**

#### Response Trends
- Line/bar chart of survey responses over time (daily/weekly bucketing via `date-fns`)
- Filter by survey

#### Fraud Distribution
- Distribution of suspicion scores across all enumerators
- Identify score clusters and outliers

#### Answer Frequency
- Select a survey + question → bar chart of answer choice distribution

#### k-Anonymity Metrics
- Equivalence class group size distribution
- Count of records below threshold (suppressed)

**Export:** Chart sections exportable as PNG via `html-to-image`

**Drill-Down Tables:** Sortable/filterable tables powered by `@tanstack/react-table`

**API Endpoints:**
```
GET /api/analytics/dashboard               Headline stats (surveys, responses, fraud, runs)
GET /api/analytics/responses-over-time    Time-series data (optional survey_id filter)
GET /api/analytics/answer-distribution    Per-question answer counts
GET /api/analytics/fraud-distribution     Suspicion score distribution
```

---

### 12. 🏠 Admin Dashboard

Overview page at `/admin` showing real-time platform health:
- Total surveys, total responses, active enumerators
- Recent anonymization runs with live status
- Fraud score summary
- Quick-access links to all major sections

---

## 🛠️ Technology Stack

### Frontend

| Technology | Purpose |
|------------|---------|
| React 19 + TypeScript | UI framework |
| Vite 8.x | Build tool & dev server |
| @tanstack/react-router | File-based type-safe routing |
| @tanstack/react-query | Server state & cache management |
| @tanstack/react-form | Form validation |
| @tanstack/react-table | Sortable/filterable data tables |
| Recharts v3 | Chart visualizations |
| date-fns | Date bucketing & formatting |
| html-to-image | PNG export of charts |
| TailwindCSS v4 | Utility-first styling |
| Motion (Framer Motion v12) | Animations & transitions |
| Lucide React | Icon library |
| Zod | Schema validation |

### Backend

| Technology | Purpose |
|------------|---------|
| FastAPI (Python 3.14+) | REST API framework |
| SQLAlchemy 2.0 | ORM |
| PyMySQL | MySQL driver |
| MySQL 8.x | Primary database |
| Celery + Redis | Async task queue for anonymization jobs |
| **OpenDP (`opendp`)** | Formal ε-DP mechanisms (Laplace, k-RR) |
| **Microsoft Presidio** | PII entity detection & text redaction (HTTP services) |
| LiteLLM | OpenRouter LLM gateway |
| pandas + numpy | DataFrame operations & numerical computation |
| pytest 9.x | Test framework |

---

## 🏗️ Architecture

```
Browser (React 19 SPA)
        │  HTTP / JSON API
        ▼
FastAPI Application (port 8000)
  ├── auth.py          — Session authentication
  ├── surveys.py       — Survey CRUD + branch rules
  ├── responses.py     — Response submission
  ├── ai.py            — LLM question/branch generation
  ├── fraud.py         — Suspicion scoring
  ├── anonymization.py — k-anonymity pipeline orchestration
  ├── datasets.py      — External file upload, mapping, DP demo
  └── analytics.py     — Aggregation & reporting
        │
        ├── MySQL (SQLAlchemy ORM) ── persistent storage
        ├── Redis ←→ Celery Workers ── async anonymization jobs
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
│   │   │   ├── fraud.py                       ← Fraud detection
│   │   │   ├── responses.py                   ← Survey response submission
│   │   │   └── surveys.py                     ← Survey CRUD + branch rules
│   │   ├── services/
│   │   │   ├── anonymization_service.py       ← k-anonymity + Presidio logic
│   │   │   └── synthetic_demo/
│   │   │       └── noise_mechanism.py         ← OpenDP noise functions
│   │   ├── models/                            ← SQLAlchemy ORM models
│   │   └── main.py                            ← FastAPI app entry point
│   ├── tests/
│   │   └── services/
│   │       └── test_noise_mechanism.py        ← 27 DP mechanism unit tests
│   ├── requirements.txt
│   └── .env                                   ← Environment variables
│
└── Final_year_project/                        ← React 19 Frontend
    ├── src/
    │   ├── routes/
    │   │   ├── admin/
    │   │   │   ├── index.tsx                  ← Admin Dashboard
    │   │   │   ├── analytics/index.tsx        ← Analytics Dashboard
    │   │   │   ├── anonymization/
    │   │   │   │   ├── index.tsx              ← Unified Anonymization Hub
    │   │   │   │   └── $surveyId.tsx          ← Per-survey anonymization detail
    │   │   │   ├── datasets/
    │   │   │   │   ├── index.tsx              ← External datasets (standalone)
    │   │   │   │   └── $datasetId/
    │   │   │   │       └── synthetic-demo.tsx ← DP demo page
    │   │   │   ├── fraud/
    │   │   │   │   ├── index.tsx              ← Fraud scores list
    │   │   │   │   └── $scoreId.tsx           ← Score detail view
    │   │   │   └── surveys/
    │   │   │       ├── index.tsx              ← Survey list
    │   │   │       ├── new.tsx                ← Create survey + AI generation
    │   │   │       └── $surveyId.tsx          ← Survey builder + branch logic
    │   │   ├── enumerator/
    │   │   │   ├── index.tsx                  ← Enumerator my-surveys list
    │   │   │   └── surveys/$surveyId.tsx      ← Survey taking interface
    │   │   └── login/                         ← Login pages (admin/org/enumerator)
    │   ├── components/
    │   │   ├── layout/                        ← Header, Sidebar, PageContainer
    │   │   └── ui/                            ← Button, Card, Table, Modal, Badge…
    │   └── lib/
    │       ├── api.ts                         ← Fetch wrapper
    │       ├── queries.ts                     ← All TanStack Query hooks
    │       └── schemas.ts                     ← Zod + TypeScript types
    └── package.json
```

---

## 🔌 API Reference

### Authentication
```
POST /api/auth/login      {email, password} → sets session cookie
POST /api/auth/logout     Clears session
GET  /api/auth/me         Returns current user info
```

### Surveys
```
GET    /api/surveys/
POST   /api/surveys/
GET    /api/surveys/{id}
POST   /api/surveys/{id}/questions
PUT    /api/surveys/{id}/questions/{qid}
DELETE /api/surveys/{id}/questions/{qid}
POST   /api/surveys/{id}/branch-rules
GET    /api/surveys/{id}/branch-rules
```

### AI
```
POST /api/ai/generate-questions      {survey_context, num_questions}
POST /api/ai/suggest-branch-logic    {survey_id}
```

### Fraud
```
POST  /api/fraud/score/{survey_id}
GET   /api/fraud/scores
GET   /api/fraud/scores/{id}
PATCH /api/fraud/scores/{id}
GET   /api/fraud/summary
```

### Anonymization (Survey Responses)
```
POST /api/surveys/{id}/anonymization-runs
GET  /api/surveys/{id}/anonymization-runs
GET  /api/surveys/{id}/anonymization-runs/latest
GET  /api/anonymization-runs
GET  /api/anonymization-runs/{run_id}
GET  /api/anonymization-runs/{run_id}/results
GET  /api/anonymization-runs/{run_id}/download?format=csv|json
GET  /api/anonymization-runs/redis-queue
```

### Datasets (External Files)
```
POST   /api/datasets/upload
POST   /api/datasets/{id}/mapping
GET    /api/datasets/{id}
GET    /api/datasets/
DELETE /api/datasets/{id}
GET    /api/datasets/{id}/anonymized/download?format=csv|json
POST   /api/datasets/{id}/synthetic-demo      {epsilon: float}
```

### Analytics
```
GET /api/analytics/dashboard
GET /api/analytics/responses-over-time?survey_id=
GET /api/analytics/answer-distribution?survey_id=&question_id=
GET /api/analytics/fraud-distribution?survey_id=
```

---

## ⚡ Getting Started

### Prerequisites
- Python 3.14+
- Node.js 20+ with `pnpm`
- MySQL 8.x
- Redis
- Presidio Analyzer running on port 5002
- Presidio Anonymizer running on port 5001

### 1. Backend Setup
```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

uvicorn app.main:app --reload --port 8000
```

### 2. Start Celery Worker
```bash
# In a second terminal, inside backend/ with venv activated
celery -A app.celery_app worker --loglevel=info
```

### 3. Start Presidio Services
```bash
docker run -p 5001:3000 mcr.microsoft.com/presidio-anonymizer
docker run -p 5002:3000 mcr.microsoft.com/presidio-analyzer
```

### 4. Frontend Setup
```bash
cd Final_year_project
pnpm install
pnpm dev          # Dev server at http://localhost:5173
```

### 5. Production Build
```bash
cd Final_year_project
pnpm build        # Output in dist/
```

---

## 🌍 Environment Variables

Create `backend/.env`:

```env
# Database
DATABASE_URL=mysql+pymysql://root:<password>@localhost/surveyguard

# Security
SECRET_KEY=<your-secret-key>

# LLM via OpenRouter
LLM_MODEL=openrouter/google/gemma-4-26b-a4b-it:free
OPENROUTER_API_KEY=<your-openrouter-api-key>

# Redis & Celery
REDIS_URL=redis://localhost:6379/0

# Presidio Services
PRESIDIO_ANALYZER_URL=http://localhost:5002
PRESIDIO_ANONYMIZER_URL=http://localhost:5001
```

---

## 🧪 Running Tests

### Backend Unit Tests (27 tests — all passing)
```bash
cd backend
source .venv/bin/activate
python -m pytest tests/services/test_noise_mechanism.py -v
```

| Test Class | Tests | What's Tested |
|------------|-------|---------------|
| `TestAddLaplaceNoise` | 6 | Bounds clipping, NaN propagation, length, noise applied |
| `TestPerturbCategorical` | 7 | k-RR flip rate at ε→0 and ε→∞, domain constraint, NaN |
| `TestGenerateNoisedDataset` | 7 | direct_id dropped, free_text unchanged, row count preserved |
| `TestComputeDistributionComparison` | 7 | Bin/category counts sum correctly, ordering, label alignment |

### Frontend Type Check
```bash
cd Final_year_project
pnpm build    # Runs tsc -b — zero type errors required
```

---

## 📄 Privacy Compliance & References

SurveyGuard implements the following formal privacy models:

| Model | Reference |
|-------|-----------|
| k-Anonymity | Sweeney, L. (2002). k-anonymity: A model for protecting privacy. |
| l-Diversity | Machanavajjhala et al. (2007). l-diversity: Privacy beyond k-anonymity. |
| Differential Privacy | Dwork & Roth (2014). The Algorithmic Foundations of Differential Privacy. |
| k-Randomized Response | Kairouz et al. (2016). Discrete Distribution Estimation under Local Privacy. |
| PII Redaction | Microsoft Presidio — NLP-based entity recognition and anonymization. |

---

*Built as a Final Year Project demonstrating privacy-engineering principles in a full-stack production application.*
