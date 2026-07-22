# SurveyGuard 🛡️

**SurveyGuard** is an end-to-end, privacy-preserving survey management, fraud detection, and data protection platform. It provides enterprise-grade data privacy mechanisms including $k$-anonymity, $\ell$-diversity, automated PII redaction via Microsoft Presidio, differential privacy distribution preview using IBM OpenDP, AI-assisted survey creation, and real-time fraud analytics.

---

## 🚀 Key Features & Capabilities

### 1. 🛡️ Unified Anonymization Hub (`/admin/anonymization`)
A single management interface covering both internal platform data and external datasets:
- **Platform Surveys Tab**:
  - Run $k$-anonymity ($k \ge 2$) and $\ell$-diversity ($\ell \ge 2$) pipelines on survey responses.
  - Background asynchronous task execution via Celery & Redis with real-time progress polling.
  - Equivalence class grouping, PII redaction failure alerts, and CSV/JSON release export.
- **External Datasets Tab**:
  - Upload external CSV/Excel files (up to 10,000 records).
  - Flexible column role assignment: *Quasi-Identifier*, *Free-Text PII*, *Direct Identifier*, *GPS Latitude/Longitude*, *Date*, *Duration*, *Sensitive*, or *Ignore*.
  - Automated GPS coordinate generalization (1 decimal place) and duration bucketization.
  - Compliance raw-data purge feature to permanently delete pre-anonymization records.

### 2. 🔐 Differential Privacy (DP) Synthetic Distribution Preview (`/admin/datasets/$datasetId/synthetic-demo`)
A lightweight, interactive demonstration of privacy-preserving data release:
- **OpenDP Engine Integration**: Uses `opendp` mechanisms directly for formal $\varepsilon$-Differential Privacy.
- **Dynamic Privacy Budget ($\varepsilon$)**: Interactive slider ranging from $\varepsilon = 0.1$ (very strong privacy / high noise) to $\varepsilon = 5.0$ (mild noise).
- **Numeric Noise**: OpenDP Discrete Laplace mechanism ($\text{scale} = \text{sensitivity}/\varepsilon$) with domain clipping.
- **Categorical Noise**: OpenDP $k$-Randomized Response ($k$-RR) with optimal probability $P(\text{keep}) = \frac{e^\varepsilon}{e^\varepsilon + k - 1}$.
- **Side-by-Side Distribution Charts**: Recharts visualizations comparing Real vs. DP-Noised counts.
- **Export Capabilities**: One-click PNG chart export powered by `html-to-image`.

### 3. 🤖 AI-Powered Survey Generation & Smart Branching
- **AI Question Candidate Generator**: Generate structured survey questions and response choices dynamically via OpenRouter LLM API.
- **AI Branch Logic Assistant**: Automatically analyze question flows and suggest conditional branch rules (skip logic / jumps).
- **Interactive Branching Builder**: Define rule-based navigation paths based on respondent choices.

### 4. 📊 Fraud Detection & Analytics Dashboard (`/admin/analytics`)
- **Enumerator Risk Tracking**: Compute fraud risk scores based on submission speed, GPS anomalies, and response pattern uniformity.
- **Visual Analytics**: Interactive Recharts dashboards for response volume trends, fraud distribution, and answer frequencies.
- **Sortable Drill-Down Tables**: Built with `@tanstack/react-table` for deep inspection of flagged submissions.

### 5. 👥 Multi-Role Authentication & Access Control
- Role-based separation for **Admins / Organizations** and **Enumerators**.
- Protected layouts guarded by TanStack Router and FastAPI dependency injection.

---

## 🛠️ Technology Stack

### Frontend
- **Framework**: React 19, TypeScript, Vite
- **Routing & State**: `@tanstack/react-router` (file-based routing), `@tanstack/react-query` (server state)
- **Forms & Tables**: `@tanstack/react-form`, `@tanstack/react-table`, Zod validation
- **Visualization**: Recharts v3, `html-to-image`
- **Styling & Motion**: TailwindCSS v4, Motion (Framer Motion v12), Lucide React

### Backend
- **Framework**: FastAPI (Python 3.14+)
- **Database & ORM**: SQLAlchemy 2.0, MySQL / PyMySQL / SQLite
- **Async Workers**: Celery + Redis
- **Privacy & AI Libraries**: OpenDP (`opendp`), Presidio Analyzer/Anonymizer, LiteLLM (OpenRouter API), pandas, numpy, scikit-learn
- **Testing**: pytest (27/27 unit tests for DP mechanisms passing)

---

## 📦 Project Structure

```
Project/
├── backend/                        # FastAPI Backend Application
│   ├── app/
│   │   ├── routers/                # API Routers (anonymization, datasets, analytics, fraud, etc.)
│   │   ├── services/
│   │   │   ├── synthetic_demo/     # OpenDP Noise Mechanism Service & Logic
│   │   │   ├── anonymization_service.py
│   │   │   └── dataset/
│   │   └── models/                 # SQLAlchemy Data Models
│   ├── tests/
│   │   └── services/               # Pytest test suite for privacy mechanisms
│   └── requirements.txt
│
└── Final_year_project/             # React 19 Frontend Application
    ├── src/
    │   ├── routes/
    │   │   ├── admin/
    │   │   │   ├── anonymization/  # Unified Anonymization Hub (/admin/anonymization)
    │   │   │   ├── datasets/       # External Datasets & DP Demo (/admin/datasets/$id/synthetic-demo)
    │   │   │   ├── analytics/      # Fraud & Response Analytics Dashboard
    │   │   │   └── surveys/        # Survey Management & Builder
    │   │   └── enumerator/         # Enumerator Survey Interface
    │   ├── components/             # Reusable UI components & layouts
    │   └── lib/                    # API client, Zod schemas, TanStack Query hooks
    └── package.json

---

## ⚡ Getting Started

### 1. Backend Setup
```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run database migrations / initialize tables
python -m app.main  # or uvicorn app.main:app --reload
```

### 2. Frontend Setup
```bash
cd Final_year_project
pnpm install
pnpm dev
```

### 3. Running Backend Tests
```bash
cd backend
source .venv/bin/activate
python -m pytest tests/services/test_noise_mechanism.py -v
```

---

## 📄 License & Compliance

SurveyGuard is designed for privacy-preserving research and survey data publishing, incorporating differential privacy standards and automated PII redaction best practices.

