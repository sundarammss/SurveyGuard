# SurveyGuard

> An intelligent survey management platform with AI-powered question generation, visual branch logic, automated fraud detection, and privacy-preserving data anonymization.

---

## Table of Contents

- [Overview](#overview)
- [Features](#features)
  - [Authentication & Role Management](#authentication--role-management)
  - [Survey Management](#survey-management)
  - [AI-Powered Question Generation](#ai-powered-question-generation)
  - [Visual Branch Logic Editor](#visual-branch-logic-editor)
  - [AI Branch Logic Suggestions](#ai-branch-logic-suggestions)
  - [Response Collection](#response-collection)
  - [Fraud Detection](#fraud-detection)
  - [Data Anonymization](#data-anonymization)
  - [External Dataset Upload](#external-dataset-upload)
  - [Analytics Dashboard](#analytics-dashboard)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Setup & Installation](#setup--installation)
- [Environment Variables](#environment-variables)
- [API Reference](#api-reference)

---

## Overview

SurveyGuard is a full-stack survey platform built for field data collection teams. It combines a modern React-based admin interface with a FastAPI backend to provide end-to-end survey lifecycle management — from designing surveys with AI assistance to detecting fraudulent submissions and anonymizing respondent data for privacy compliance.

---

## Features

### Authentication & Role Management

- **JWT-based authentication** stored in HTTP-only cookies for secure session management
- **bcrypt password hashing** for all stored passwords
- **Three user roles:**
  - `admin` — Full access: create surveys, view all responses, manage fraud, run anonymization
  - `organization` — Same privileges as admin (elevated enumerator)
  - `enumerator` — Can only view active surveys and submit responses
- **Role-based route guards** on both frontend (redirect) and backend (FastAPI dependency injection)
- Separate login pages for admin and enumerator portals

---

### Survey Management

- **Create, edit, and activate/deactivate surveys** with title and description
- **Question types supported:**
  - `single_select` — Radio button style (one answer)
  - `multi_select` — Checkbox style (multiple answers)
  - `free_text` — Open-ended text response
- **Add questions** manually with configurable answer options and display order
- **Reorder and delete questions** with automatic cleanup of related branch rules and answers
- **Track AI-generated questions** separately with an `ai_generated` flag per question
- **Question validation** — automatic checks for minimum length, option count, and biased phrasing (leading questions)
- Survey detail page with tabbed interface: Questions, Branch Logic, Responses

---

### AI-Powered Question Generation

Admins can generate survey questions automatically using a large language model via OpenRouter.

**How it works:**
1. Click **"Generate with AI"** in the Questions tab of any survey
2. Enter a survey topic (e.g., *"Water access in rural communities"*)
3. Select question type and number of questions (1–10)
4. AI generates questions with appropriate answer options
5. A review panel shows all generated questions — select which ones to add
6. Selected questions are added to the survey in bulk

**Features:**
- Uses **LiteLLM** with **OpenRouter** as the LLM provider
- Default model: `google/gemma-4-26b-a4b-it:free` (free tier)
- Automatic JSON parsing with fallback regex extraction
- Built-in question validation (bias detection, minimum length, option count)
- Visual status badges (✅ valid / ⚠ invalid) per generated question
- Questions tagged with `ai_generated = true` in the database

**API endpoint:** `POST /api/ai/generate-questions`

---

### Visual Branch Logic Editor

An interactive node-based flow editor (built with **React Flow / @xyflow**) for defining conditional skip logic between survey questions.

**Features:**
- **Drag-and-drop canvas** — each question is a draggable node
- **Connect questions** by dragging from a source handle to create a branch edge
- **Condition panel** — when creating a connection, set:
  - Operator: `equals`, `not_equals`, or `contains`
  - Value: select from existing answer options (auto-populated for MCQ questions) or type freely
- **Edit existing conditions** by clicking on any edge label
- **Delete edges** by selecting and pressing `Delete` key or via edge delete button
- **Cycle detection** — prevents circular loops (A → B → A)
- **Duplicate detection** — prevents identical rules
- **Auto-layout** — questions arranged in a grid on load
- **Minimap** and **zoom controls** built-in
- **Unsaved changes indicator** with Reset and Save Rules buttons
- **Condition preview** — live formula preview before confirming (`If answer = "Yes" → go to Q4`)

**API endpoint:** `POST /api/surveys/{survey_id}/branch-rules`

---

### AI Branch Logic Suggestions

Admins can get AI-generated suggestions for branch/skip logic rules based on the survey's questions and their options.

**How it works:**
1. Open the **Branch Logic** tab of any survey with 2+ questions
2. Click **"✨ AI Suggest"** in the toolbar
3. AI analyses all questions and their answer options
4. A slide-up review panel displays 2–5 high-quality suggested rules, each with:
   - From question → Condition → To question
   - 💡 Rationale explaining *why* this skip makes sense
   - Checkbox to include/exclude each suggestion
5. Click **"Apply X to Canvas"** — selected suggestions become live edges on the flow canvas
6. Click **Save Rules** to persist them to the database

**Guardrails applied to AI output:**
- Only uses question IDs that actually exist in the survey
- Only uses option values that exist for that question
- Never suggests self-loops or backward skips
- Validates all IDs before applying to canvas

**API endpoint:** `POST /api/ai/suggest-branch-logic`

---

### Response Collection

- **Enumerator survey interface** — mobile-friendly form for data collection
- **Branch logic enforcement** — questions are shown/skipped dynamically based on saved rules
- **GPS coordinates** captured per response (latitude/longitude)
- **Response duration** tracked automatically (seconds)
- **Answer duration** tracked per individual question
- Enumerators can only submit responses for **active** surveys
- Submitted responses stored with full audit trail (enumerator ID, timestamp)

**API endpoint:** `POST /api/responses/`

---

### Fraud Detection

Automated statistical fraud scoring for all submissions in a survey using **Scikit-learn IsolationForest**.

**Five fraud detection features computed per response:**

| Feature | Description |
|---------|-------------|
| **Duration Z-score** | How far the response time deviates from the survey average |
| **GPS Deviation** | Haversine distance from enumerator's GPS centroid (km) |
| **Straightlining Score** | Proportion of identical consecutive answers |
| **Duplicate Similarity** | Max Jaccard similarity vs other responses by same enumerator |
| **Peer Deviation** | Cosine distance of answer distribution vs survey-wide distribution |

**Workflow:**
1. Admin clicks "Run Fraud Detection" for a survey
2. All 5 features are computed for each response
3. IsolationForest assigns an anomaly score (0–1, higher = more suspicious)
4. Results stored with `pending` status
5. Admin reviews scores in the Fraud Detection page
6. Each score can be updated to: `pending`, `reviewed`, `confirmed_fraud`, or `dismissed`

**Additional fraud views:**
- Filterable list by survey, status, and minimum score threshold
- Per-score detail page with feature breakdown
- Per-enumerator fraud score distribution chart

**API endpoints:** `POST /api/fraud/score/{survey_id}`, `GET /api/fraud/scores`, `PATCH /api/fraud/scores/{score_id}`

---

### Data Anonymization

Privacy-preserving anonymization of survey response data using **Microsoft Presidio** for PII detection and **k-anonymity / l-diversity** algorithms.

**Two pipeline modes:**

#### Synchronous (Legacy)
- `POST /api/surveys/{survey_id}/anonymize` — anonymize all responses immediately
- Returns diff of original vs anonymized values

#### Async Pipeline (Celery-based)
- `POST /api/surveys/{survey_id}/anonymization-runs` — submit a background job → 202 Accepted
- `GET /api/anonymization-runs/{run_id}` — poll status with live Redis progress counter
- `GET /api/anonymization-runs/{run_id}/results` — paginated anonymized results

**Anonymization techniques:**
- **PII Redaction** — Presidio detects names, emails, phone numbers, ID numbers, and replaces them with `[REDACTED]`
- **k-Anonymity** — ensures each quasi-identifier group has at least `k` records (configurable, default k=3)
- **l-Diversity** — optional additional constraint ensuring sensitive attribute diversity within each equivalence class
- **GPS generalization** — coordinates rounded to reduce precision
- **Date generalization** — dates rounded to month/year

**Supported column roles for dataset mapping:**
`direct_identifier`, `quasi_identifier`, `sensitive`, `free_text`, `gps_lat`, `gps_lon`, `date`, `duration_seconds`, `ignore`

---

### External Dataset Upload

Admins can upload external CSV datasets for anonymization (not just survey responses).

**Features:**
- Upload CSV files via drag-and-drop or file picker
- Automatic column name extraction and preview
- **Column role mapping** — assign a privacy role to each column
- Run the same k-anonymity / l-diversity anonymization pipeline on the uploaded data
- Download anonymized results
- **Purge datasets** — permanently delete uploaded data and records

**API endpoints:** `POST /api/datasets/upload`, `POST /api/datasets/{id}/map-columns`, `DELETE /api/datasets/{id}`

---

### Analytics Dashboard

**Admin Dashboard (overview):**
- Active surveys count
- Total responses collected
- Pending fraud reviews count
- Last anonymization run date

**Detailed Analytics page:**
- **Responses over time** — line/area chart of daily submission counts, filterable by survey
- **Answer distribution** — bar chart of response frequency per answer option per question
- **Fraud score distribution** — per-enumerator fraud score breakdown chart (via Recharts)

**API endpoints:** `GET /api/analytics/dashboard`, `GET /api/analytics/responses-over-time`, `GET /api/analytics/answer-distribution`, `GET /api/analytics/fraud-distribution`

---

## Tech Stack

### Frontend

| Technology | Purpose |
|-----------|---------|
| **React 19** | UI framework |
| **TypeScript** | Type safety |
| **TanStack Router** | File-based routing with type-safe navigation |
| **TanStack Query** | Server state management and caching |
| **@xyflow/react (React Flow)** | Interactive node-based branch logic editor |
| **Recharts** | Analytics charts |
| **Lucide React** | Icon library |
| **Zod** | Schema validation |
| **Vanilla CSS** | Styling with CSS custom properties (design tokens) |
| **Vite** | Build tool |
| **pnpm** | Package manager |

### Backend

| Technology | Purpose |
|-----------|---------|
| **FastAPI** | REST API framework |
| **Python 3.11+** | Runtime |
| **SQLAlchemy** | ORM |
| **MySQL / PyMySQL** | Primary database |
| **Pydantic v2** | Data validation and serialization |
| **bcrypt** | Password hashing |
| **PyJWT** | JWT token generation and verification |
| **LiteLLM** | Universal LLM API client |
| **OpenRouter** | LLM provider (free models available) |
| **Scikit-learn** | IsolationForest for fraud detection |
| **NumPy / Pandas** | Feature engineering for fraud scoring |
| **Microsoft Presidio** | PII detection and anonymization |
| **Celery** | Async task queue for long-running anonymization jobs |
| **Redis** | Celery broker + progress tracking |
| **Uvicorn** | ASGI server |

---

## Project Structure

```
Project/
├── README.md
├── backend/                         # FastAPI backend
│   ├── app/
│   │   ├── routers/
│   │   │   ├── auth.py              # Login / logout / register
│   │   │   ├── surveys.py           # Survey CRUD + questions + branch rules
│   │   │   ├── ai.py                # AI question generation + branch suggestions
│   │   │   ├── responses.py         # Response submission + retrieval
│   │   │   ├── fraud.py             # Fraud scoring and review
│   │   │   ├── anonymization.py     # Data anonymization (sync + async Celery)
│   │   │   ├── analytics.py         # Dashboard and chart data
│   │   │   └── datasets.py          # External CSV upload and processing
│   │   ├── services/
│   │   │   ├── ai_service.py        # LLM question generation + branch suggestions
│   │   │   ├── fraud_service.py     # IsolationForest fraud detection
│   │   │   ├── anonymization_service.py  # k-anonymity / l-diversity
│   │   │   └── anonymization/tasks.py    # Celery async tasks
│   │   ├── models/                  # SQLAlchemy ORM models
│   │   ├── schemas.py               # Pydantic request/response schemas
│   │   ├── auth.py                  # JWT + bcrypt helpers
│   │   ├── config.py                # Settings loaded from .env
│   │   └── database.py              # SQLAlchemy engine and session
│   ├── main.py                      # FastAPI app + router registration
│   ├── .env                         # Environment variables (not committed)
│   └── requirements.txt
│
└── Final_year_project/              # React frontend
    └── src/
        ├── routes/
        │   ├── admin/
        │   │   ├── index.tsx              # Dashboard
        │   │   ├── surveys/$surveyId.tsx  # Survey builder (questions + branch logic)
        │   │   ├── analytics/             # Charts and analytics
        │   │   ├── fraud/                 # Fraud review list + detail
        │   │   ├── anonymization/         # Anonymization management
        │   │   └── datasets/              # Dataset upload UI
        │   └── enumerator/                # Enumerator survey-taking portal
        ├── components/
        │   ├── survey-builder/
        │   │   ├── FlowEditor.tsx         # React Flow branch logic editor
        │   │   ├── ConditionPanel.tsx     # Branch condition panel
        │   │   ├── QuestionNode.tsx       # Node card component
        │   │   └── BranchEdge.tsx         # Custom animated edge
        │   ├── layout/                    # Header, Sidebar, PageContainer
        │   ├── charts/                    # Reusable Recharts wrappers
        │   └── ui/                        # Button, Card, Modal, Badge, Table, etc.
        ├── lib/
        │   ├── queries.ts                 # All TanStack Query / Mutation hooks
        │   ├── schemas.ts                 # Zod schemas + TypeScript types
        │   └── api.ts                     # Fetch API client with auth cookies
        └── index.css                      # Global styles and CSS design tokens
```

---

## Setup & Installation

### Prerequisites

- Python 3.11+
- Node.js 18+ and pnpm
- MySQL server running locally
- Redis server running locally
- Microsoft Presidio Analyzer (port 5002) and Anonymizer (port 5001) services running

### Backend Setup

```bash
cd backend

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment (see below)
nano .env

# Start the API server
uvicorn main:app --reload --port 8000
```

### Frontend Setup

```bash
cd Final_year_project

# Install dependencies
pnpm install

# Start development server
pnpm dev

# Build for production
pnpm build
```

### Celery Worker (required for async anonymization)

```bash
cd backend
source .venv/bin/activate
celery -A app.services.anonymization.tasks worker --loglevel=info
```

---

## Environment Variables

Create `backend/.env`:

```env
# Database
DATABASE_URL=mysql+pymysql://root:<password>@localhost/surveyguard

# JWT Secret — generate with: python -c "import secrets; print(secrets.token_hex(32))"
SECRET_KEY=<your-random-secret-key>

# LLM via OpenRouter — free key at https://openrouter.ai/settings/keys
LLM_MODEL=openrouter/google/gemma-4-26b-a4b-it:free
OPENROUTER_API_KEY=sk-or-v1-<your-key>

# Redis (Celery broker)
REDIS_URL=redis://localhost:6379/0

# Presidio microservices
PRESIDIO_ANALYZER_URL=http://localhost:5002
PRESIDIO_ANONYMIZER_URL=http://localhost:5001
```

> **Note:** `OPENROUTER_API_KEY` must start with `sk-or-v1-`. Sign up free at [openrouter.ai](https://openrouter.ai) — no credit card required.

---

## API Reference

| Method | Endpoint | Description | Min. Role |
|--------|----------|-------------|-----------|
| `POST` | `/api/auth/login` | Login and set auth cookie | Public |
| `POST` | `/api/auth/logout` | Clear auth cookie | Any |
| `POST` | `/api/auth/register` | Register new user | Public |
| `GET` | `/api/surveys/` | List surveys | Any |
| `POST` | `/api/surveys/` | Create survey | Admin |
| `GET` | `/api/surveys/{id}` | Get survey with questions | Any |
| `POST` | `/api/surveys/{id}/questions` | Add question | Admin |
| `PUT` | `/api/surveys/{id}/questions/{qid}` | Update question | Admin |
| `DELETE` | `/api/surveys/{id}/questions/{qid}` | Delete question | Admin |
| `POST` | `/api/surveys/{id}/branch-rules` | Replace all branch rules | Admin |
| `GET` | `/api/surveys/{id}/branch-rules` | Get branch rules | Any |
| `POST` | `/api/ai/generate-questions` | AI question generation | Admin |
| `POST` | `/api/ai/suggest-branch-logic` | AI branch logic suggestions | Admin |
| `POST` | `/api/responses/` | Submit survey response | Enumerator |
| `GET` | `/api/responses/?survey_id=` | List responses for survey | Admin |
| `POST` | `/api/fraud/score/{survey_id}` | Run fraud detection | Admin |
| `GET` | `/api/fraud/scores` | List fraud scores (filterable) | Admin |
| `GET` | `/api/fraud/scores/{id}` | Get single fraud score | Admin |
| `PATCH` | `/api/fraud/scores/{id}` | Update fraud status | Admin |
| `GET` | `/api/fraud/summary` | Per-enumerator fraud chart data | Admin |
| `POST` | `/api/surveys/{id}/anonymize` | Run anonymization (sync) | Admin |
| `POST` | `/api/surveys/{id}/anonymization-runs` | Start async anonymization | Admin |
| `GET` | `/api/anonymization-runs/{run_id}` | Poll async run status | Admin |
| `GET` | `/api/anonymization-runs/{run_id}/results` | Get paginated results | Admin |
| `POST` | `/api/datasets/upload` | Upload CSV dataset | Admin |
| `POST` | `/api/datasets/{id}/map-columns` | Map column roles | Admin |
| `DELETE` | `/api/datasets/{id}` | Purge uploaded dataset | Admin |
| `GET` | `/api/analytics/dashboard` | Dashboard summary stats | Admin |
| `GET` | `/api/analytics/responses-over-time` | Daily response time series | Admin |
| `GET` | `/api/analytics/answer-distribution` | Answer frequency by question | Admin |
| `GET` | `/api/analytics/fraud-distribution` | Per-enumerator fraud data | Admin |

---

*SurveyGuard — Final Year Project © 2026*
