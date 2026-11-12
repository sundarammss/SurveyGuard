# SurveyGuard Analytics Pipeline (Parquet + DuckDB)

Analytical exports for survey responses, built **only from dependencies the
project already declares** (`pyproject.toml`): SQLAlchemy + PyMySQL (source of
truth), Celery + Redis (background export), pandas + PyArrow (Parquet writing),
and DuckDB (query engine). **No package was added or upgraded for this feature.**

MySQL stays the source of truth. This document explains the data flow,
reliability semantics, privacy decisions, and the exact run commands.

---

## Data flow

```
submit_response (responses.py)
submit_public_response (public_survey.py)
        │  same transaction: AnalyticsOutbox row inserted with the answers
        ▼
MySQL (source of truth: responses, answers, questions)
        │
        ▼  Celery: export_analytics_batch.delay()   (post-commit, non-fatal)
export_analytics_batch task (services/analytics/tasks.py)
        │  claim_pending_outbox()   ← bounded batch (default 2000 rows),
        │    FOR UPDATE SKIP LOCKED, status=pending → processing
        ▼
Full per-survey re-materialization (services/analytics/export.py)
        │  streaming MySQL read (yield_per → consistent read, no locks)
        │  typed mapping, PII redaction (fail-closed),
        │  write all files into a private generation dir + fsync
        │  single os.replace of the `current` symlink  ← atomic publication
        ▼
data/analytics/surveys/survey_id=<id>/
        current -> gen-<timestamp>-<rand>/     (one atomic generation)
                data.parquet          (one row per answer)
                questions.parquet     (question metadata)
                responses.parquet     (one row per submission, incl. empty)
        │
        ▼  admin-only FastAPI endpoints (routers/analytics.py)
DuckDB in-memory read connections (queries.py) → JSON results
```

In Docker Compose the `api` and `worker` containers share the named volume
`analytics-data` mounted at `/app/data/analytics`; without a shared mount the
worker would publish into its own container filesystem and the API could never
read the files.

## Reliability semantics

| Concern | Mechanism |
| --- | --- |
| Committed responses never lost | Transactional outbox: the outbox row commits **atomically with** the submission; the Parquet write is a separate retryable step (never a dual write inside the request) |
| Bounded batch processing | Celery task claims ≤ `ANALYTICS_EXPORT_BATCH_SIZE` outbox rows per run |
| Persistent checkpoints | Outbox rows are the checkpoint: only `pending`/stale-`processing`/retryable-`failed` rows carry work |
| Worker crash | Claimed rows expire (`ANALYTICS_EXPORT_STALE_MINUTES`) and are reclaimed; the full re-materialization makes a partial publish harmless |
| Duplicate task delivery | `FOR UPDATE SKIP LOCKED` (MySQL 8) prevents double-claiming; `response_id` UNIQUE makes ingestion idempotent |
| Idempotent retries | A retry rebuilds the same generation and publishes it via the atomic symlink swap |
| Updates / deletions | Full per-survey rebuild — never timestamp-based. Question add/update/delete re-flags the survey's rows (`mark_survey_pending`, hooked in `surveys.py`), resets their retry budget and queues an export after commit, so a questionnaire change can revive previously failed rows and refresh files promptly |
| Survey deleted | Every export run reconciles published survey directories against MySQL and removes orphaned files (even when all outbox rows were already processed), then closes claimed outbox rows as `deleted`. Read endpoints additionally 404 for a survey that no longer exists |
| Long MySQL transactions | Materialization streams (`yield_per`); each survey export runs on its own short session; outbox status updates commit separately |
| Partially written files | All three files are written into a private `gen-*` directory and fsynced; one `os.replace` swaps the `current` symlink. Readers see either the old complete generation or the new complete generation — never a partial file or mixed questionnaire versions |
| Concurrent workers | Publication and retention are serialized per survey with an advisory file lock (`fcntl.flock`), so two workers cannot swap/prune each other's generations. `FOR UPDATE SKIP LOCKED` still prevents duplicate row claims |
| Failure logging | Per-survey errors are logged; outbox rows carry `attempts` + `error_message`; after `ANALYTICS_EXPORT_MAX_ATTEMPTS` they move to `failed` |

**Consistency policy (documented trade-off):** re-materialization is per
survey, so a survey export reads all of that survey's rows from MySQL. For
100k–10M responses spread across surveys this keeps per-publish cost
predictable, guarantees correctness for updates/deletions, avoids small-file
proliferation (three files per survey generation), and requires no delta-file
compaction logic. Two generations are retained per survey (current + previous)
so in-flight readers get a grace window. Per-partition incremental updates are
a possible future optimization if one survey dominates the volume.

## Analytical data model

One row **per answer** (`data.parquet`), enabling cross-question aggregation:

| Column | Type | Semantics |
| --- | --- | --- |
| `response_id` | int64 | Submission identity (joinable, not personal data) |
| `survey_id` | int64 | Tenant / survey isolation key |
| `question_id`, `question_order`, `question_type` | int64/int32/string | Question identity + presentation order |
| `submitted_at` | timestamp (naive-UTC) | Time trends |
| `value_type` | string | `missing` / `numeric` / `boolean` / `date` / `choice` / `multi_choice` / `text` |
| `value_text` | string | Text/choice values (free text is PII-redacted) |
| `value_num` | float64 | Numeric answers — **not** string-coerced |
| `value_bool` | bool | Boolean answers |
| `value_date` | date32 | ISO dates |
| `value_json` | string | Normalized JSON array for multi-select answers |
| `question_set_hash` | string(16) | SHA-256 over the survey's ordered question defs |
| `redaction_failed` | bool | Free text could not be verifiably redacted |

Typing is decided per literal (bool literals → bool, ISO dates → date, finite
numbers → numeric, else choice/multi-choice/text), so `"1"`/`"0"` stay numeric
and `nan`/`inf` never silently become numbers.

**Schema versioning:**
* `PARQUET_SCHEMA_VERSION` is stamped as `surveyguard.schema_version` in each
  file's Arrow metadata.
* `question_set_hash` changes whenever the questionnaire changes
  (add/update/delete question re-flags the survey). Each file describes
  exactly one questionnaire version — historical analytical results are never
  silently mixed with a changed questionnaire.

`questions.parquet` (per survey) carries question id/order/type/options plus
the hash, enabling missing-response analysis.

`responses.parquet` (per survey) is a **submission snapshot**: one row per
response (`response_id`, `submitted_at`), including responses with **zero
answers**. Submission counts, time trends and non-response denominators come
from this file, not from answer rows, so an empty submission is still a
submission. A blank answer (`value_type = 'missing'`) remains an answer row
and is reported as a "skipped answer" in the summary, but is **not** counted
as an answered response in the non-response table.

## Privacy

* **Excluded by construction** — the export never reads: GPS fields, enumerator
  identity, `respondent_session_id`, collector identity, durations, question
  timings, or any user column.
* **Free text** flows through the existing pipeline's
  `pii_engine.redact_free_text` (Presidio analyzer/anonymizer, India-specific
  regex post-processing). If Presidio is unavailable the export is
  **fail-closed**: the value becomes `<REDACTION_UNAVAILABLE>` and the row is
  flagged `redaction_failed=True` — original text is never released.
* Removing direct identifiers does **not** make free text anonymous;
  `value_text` should still be treated as potentially sensitive.
* DuckDB endpoints return **aggregates only** (counts, distributions,
  percentiles) and are `require_role("admin")` — no raw response listing is
  exposed through this layer. Files live under the un-published
  `ANALYTICS_DATA_DIR` (a shared `analytics-data` volume in Compose).
* Retention: deleting a survey removes its published analytical files on the
  next export run; `delete_survey_files()` is also callable directly.
* Future text-to-SQL / RAG integrations must be restricted to
  `services/analytics/queries.py`-style aggregate queries — never raw
  `value_text` retrieval — while `redaction_failed=True` rows remain present.

## Configuration (`app/config.py`, env-overridable)

| Variable | Default | Meaning |
| --- | --- | --- |
| `ANALYTICS_DATA_DIR` | `data/analytics` | Root of published analytical files |
| `ANALYTICS_EXPORT_BATCH_SIZE` | `2000` | Outbox rows claimed per task run |
| `ANALYTICS_EXPORT_MAX_ATTEMPTS` | `5` | Claim attempts before `failed` |
| `ANALYTICS_EXPORT_STALE_MINUTES` | `10` | Age before a crashed claim is re-claimed |

No new services, images, or compose services were introduced. The only
Compose change is a shared named volume (`analytics-data`) mounted at
`/app/data/analytics` on both `api` and `worker`, so the API can read what the
worker publishes. The Celery worker target already serializes the new task
module via `app.celery_app`.

## API endpoints (admin-only, under `/api/analytics`)

| Endpoint | Purpose |
| --- | --- |
| `POST /parquet/export` | Run one bounded export batch now (works without Redis/Celery too) |
| `GET  /parquet/status/{survey_id}` | Outbox status counts + data availability |
| `GET  /parquet/summary/{survey_id}` | Submission counts, first/last submission |
| `GET  /parquet/answer-distribution/{survey_id}/{question_id}` | Per-category counts (+ multi-select per-option counts) |
| `GET  /parquet/numeric-summary/{survey_id}/{question_id}` | min/max/mean/std/percentiles |
| `GET  /parquet/trend/{survey_id}?days=30` | Per-day submission trend over the most recent `days` window |
| `GET  /parquet/missing/{survey_id}` | Non-response per question (branch-skips counted as missing — documented policy); includes `total_responses` |
| `GET  /parquet/completion/{survey_id}` | Submission-level completion stats: fully-completed/partial/untouched counts, full-completion rate, avg answer rate, answer-depth buckets (No answers → 100%) |
| `GET  /parquet/cross-tab/{survey_id}?row_question_id=&col_question_id=` | Cross-tabulation of two categorical questions (option-level counting for multi-select; numeric/date/free-text excluded from both axes; per-axis category cap 50, `*_truncated` flags reported) |

## Running it (existing environment only)

```bash
cd backend
uv run alembic upgrade head          # creates analytics_outbox (or rely on
                                     #   startup create_all in main.py)
uv run uvicorn main:app --port 8000  # FastAPI (outbox rows written on submit)
uv run celery -A app.celery_app worker -l info   # export worker
```

Or trigger an export synchronously from the API:
```bash
curl -X POST -H "Authorization: Bearer $ADMIN_JWT" http://localhost:8000/api/analytics/parquet/export
```

Tests (no Docker needed — SQLite + temp dirs):
```bash
cd backend
uv run pytest tests/services/test_analytics_pipeline.py tests/routers/test_analytics_parquet.py -q
uv run pytest tests/ -q        # full suite
```

## Known limitations

* **MySQL timestamp write-on-submit**: `submitted_at` is exported as naive-UTC
  because DuckDB's Python client loads TIMESTAMPTZ through the optional
  `pytz` package, which is not a declared dependency (none may be added).
  All timestamps are UTC end-to-end (Celery `enable_utc`), so this is lossless
  in practice.
* Presidio must be reachable for verifiably-redacted free text; otherwise the
  pipeline fails closed (`<REDACTION_UNAVAILABLE>`).
* **Trend window**: the trend endpoint returns the most recent `days` days
  (default 30, max 366); activity older than the window is excluded, while
  `summary.first_submitted` still reports the full history.
* **Numeric aggregates are exact**: no row-prefix limit is applied inside
  aggregate queries; result sets stay bounded, but scans cover the whole
  survey partition (correct statistics at 100k–10M rows).
* Files published by a pre-snapshot version of this pipeline (no
  `responses.parquet`) are treated as unavailable and are rebuilt on the next
  export; no manual cleanup is required.
* Concurrent claim/retry and publication were exercised against a real MySQL 8
  instance (`FOR UPDATE SKIP LOCKED`) and SQLite unit tests; the per-survey
  publication lock uses `fcntl` on POSIX (no-op on Windows).
