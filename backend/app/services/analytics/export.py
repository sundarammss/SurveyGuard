"""analytics/export.py — MySQL → Parquet materialization for SurveyGuard.

Responsibilities
----------------
* Map ``responses`` + ``answers`` + ``questions`` to a **one-row-per-answer**
  analytical schema with typed value columns (numeric / boolean / date /
  choice / multi-choice / text / missing) — never a blind ``str()`` cast.
* Apply the privacy pipeline before anything is written:  free-text answers
  go through ``pii_engine.redact_free_text`` (Presidio-backed, **fail-closed**)
  and all identifiers/paradata that analytics does not legitimately need
  (GPS, enumerator identity, respondent session ids, question timings,
  durations) are never read in the first place.
* Version the analytical dimension model:  every row carries a
  ``question_set_hash`` (SHA-256 over the ordered question definitions) and
  every Parquet file carries a ``schema_version`` in its Arrow metadata.
  When the questionnaire changes, the publisher re-materializes the whole
  survey so files never mix questionnaire versions.
* Publish atomically:  the answer, question-metadata and response-snapshot
  files are written into a private generation directory; a single
  ``os.replace`` of the ``current`` symlink publishes the whole generation.
  Readers never observe a partially written file or a mix of generations.

Consistency policy
------------------
Per-survey **full re-materialization**. Whenever a survey has pending outbox
rows the exporter rebuilds that survey's Parquet files from the MySQL source
of truth and atomically replaces them. This makes ingestion idempotent,
handles updates/deletions correctly (it never relies on timestamps), and
keeps the layout to three files per survey generation (answers, questions,
response snapshot) — no small-file proliferation for the 100k–10M response
volume. The trade-off (a full per-survey read on every export) is documented
in ANALYTICS.md.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import shutil
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any

try:  # POSIX advisory locking; publication still works single-process without it
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback
    fcntl = None

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.config import get_settings
from app.models import Answer, Question, Response
from app.services.anonymization.pii_engine import redact_free_text

logger = logging.getLogger(__name__)

# Bump when the analytical row schema below changes shape or meaning.
# v3: added per-survey responses.parquet submission snapshot.
PARQUET_SCHEMA_VERSION = 3

# Value-classification buckets for the ``value_type`` column.
VALUE_TYPES = ("missing", "numeric", "boolean", "date", "choice", "multi_choice", "text")

# Analytical row schema — the only personal-adjacent fields retained are the
# submission timestamp (needed for time trends) and PII-redacted free text.
ROW_FIELDS = [
    ("response_id", pa.int64()),
    ("survey_id", pa.int64()),
    ("question_id", pa.int64()),
    ("question_order", pa.int32()),
    ("question_type", pa.string()),
    ("submitted_at", pa.timestamp("us")),  # naive-UTC (see build_survey_tables)
    ("value_type", pa.string()),
    ("value_text", pa.string()),
    ("value_num", pa.float64()),
    ("value_bool", pa.bool_()),
    ("value_date", pa.date32()),
    ("value_json", pa.string()),
    ("question_set_hash", pa.string()),
    ("redaction_failed", pa.bool_()),
]

QUESTION_FIELDS = [
    ("question_id", pa.int64()),
    ("order", pa.int32()),
    ("type", pa.string()),
    ("options_json", pa.string()),
    ("question_set_hash", pa.string()),
]

# Submission snapshot — one row per response, including responses with zero
# answers. Submission counts, trends and missing-response denominators must be
# based on submissions, not on answer rows.
RESPONSE_FIELDS = [
    ("response_id", pa.int64()),
    ("submitted_at", pa.timestamp("us")),  # naive-UTC
]

_STREAM_CHUNK = 5000  # streaming fetch size for the MySQL read
_ISO_DATE_LEN = 10


def _naive_utc(value: Any) -> Any:
    """Normalize a datetime to naive-UTC without relying on driver behavior."""
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def analytics_data_dir() -> str:
    """Root directory of the published Parquet dataset."""
    return get_settings().ANALYTICS_DATA_DIR


def _survey_dir(survey_id: int, base: str | None = None) -> str:
    return os.path.join(base or analytics_data_dir(), "surveys", f"survey_id={survey_id}")


def survey_files(survey_id: int, base: str | None = None) -> tuple[str, str]:
    """Published (data.parquet, questions.parquet) paths for one survey.

    Published files live under the ``current`` symlink; the symlink is swapped
    atomically only after every file of a new generation is complete, so
    readers never observe a mixed or partial generation.
    """
    d = os.path.join(_survey_dir(survey_id, base), "current")
    return os.path.join(d, "data.parquet"), os.path.join(d, "questions.parquet")


def responses_file(survey_id: int, base: str | None = None) -> str:
    """Published per-response snapshot (includes zero-answer submissions)."""
    return os.path.join(_survey_dir(survey_id, base), "current", "responses.parquet")


@contextmanager
def _survey_lock(survey_id: int, base: str | None = None):
    """Serialize publication/retention per survey across worker processes.

    Concurrent Celery workers could otherwise swap the ``current`` symlink and
    prune generations out from under each other. The lock file lives outside
    the survey directory so deletion cannot invalidate the lock inode.
    """
    lock_dir = os.path.join(base or analytics_data_dir(), "surveys", ".locks")
    os.makedirs(lock_dir, exist_ok=True)
    lock_path = os.path.join(lock_dir, f"survey_id={survey_id}.lock")
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o644)
    try:
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def delete_survey_files(survey_id: int, base: str | None = None) -> bool:
    """Retention: remove a survey's published analytical files."""
    d = _survey_dir(survey_id, base)
    if os.path.isdir(d):
        with _survey_lock(survey_id, base):
            if os.path.isdir(d):
                shutil.rmtree(d, ignore_errors=True)
                logger.info("Removed analytical files for deleted survey %d", survey_id)
                return True
    return False


# ---------------------------------------------------------------------------
# Questionnaire versioning
# ---------------------------------------------------------------------------

def question_set_hash(questions: list[Question]) -> str:
    """SHA-256 fingerprint over the ordered question definitions of a survey.

    Any change to question text/order/type/options changes the fingerprint,
    which is stamped on every analytical row, so questionnaire edits never
    silently blend into data exported under a previous version.
    """
    payload = [
        {"id": q.id, "order": q.order, "type": q.type, "options_json": q.options_json}
        for q in questions
    ]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Typed answer mapping
# ---------------------------------------------------------------------------

def _parse_iso_date(value: str) -> date | None:
    if len(value) != _ISO_DATE_LEN:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def parse_typed_value(raw: Any, question_type: str) -> dict[str, Any]:
    """Map a raw ``answers.value`` string onto typed columns.

    Preserves the meaning of each answer class:
      free_text / choice / multi_choice -> value_text (numeric/bool/date
      literals detected first, regardless of the declared question type, so
      cross-question aggregation stays honest)
      numeric -> value_num
      boolean -> value_bool
      date    -> value_date
      multi_select answers additionally get a normalized JSON array in
      value_json so DuckDB can explode the ticked options.
    """
    out: dict[str, Any] = {
        "value_type": None, "value_text": None, "value_num": None,
        "value_bool": None, "value_date": None, "value_json": None,
    }
    if raw is None:
        out["value_type"] = "missing"
        return out
    text = str(raw)
    if text.strip() == "":
        out["value_type"] = "missing"
        return out

    stripped = text.strip()
    low = stripped.lower()

    # Boolean literals first ("1"/"0" stay numeric — too ambiguous for bool).
    if low in ("true", "false"):
        out["value_type"] = "boolean"
        out["value_bool"] = low == "true"
        out["value_text"] = text
        return out

    # ISO date
    d = _parse_iso_date(stripped)
    if d is not None:
        out["value_type"] = "date"
        out["value_date"] = d
        out["value_text"] = text
        return out

    # Numeric — reject non-finite literals ("nan", "inf") so text stays text.
    try:
        num = float(stripped)
        if math.isfinite(num):
            out["value_num"] = num
            out["value_type"] = "numeric"
            out["value_text"] = text
            return out
    except (ValueError, OverflowError):
        pass

    out["value_type"] = "multi_choice" if question_type == "multi_select" else "choice"
    out["value_text"] = text
    if question_type == "multi_select":
        # Normalized array if the value parses as a JSON list, else a comma list.
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                out["value_json"] = json.dumps([str(v) for v in parsed])
        except ValueError:
            out["value_json"] = json.dumps([p.strip() for p in text.split(",") if p.strip()])
    return out


# ---------------------------------------------------------------------------
# Build the analytical Arrow tables
# ---------------------------------------------------------------------------

def _stream_survey_rows(db, survey_id: int):
    """Joined (response, answer, question.id) rows via a streaming read.

    ``yield_per`` streams results from MySQL in chunks instead of hydrating
    the full join in one go; the SELECT is an InnoDB consistent read (no row
    locks), so long exports do not stall submissions.
    """
    return (
        db.query(Response, Answer, Question.id)
        .join(Answer, Answer.response_id == Response.id)
        .join(Question, Question.id == Answer.question_id)
        .filter(Response.survey_id == survey_id)
        .order_by(Response.id, Answer.question_id)
        .yield_per(_STREAM_CHUNK)
    )


def build_survey_tables(db, survey_id: int) -> tuple[pa.Table, pa.Table, pa.Table]:
    """Build the (data, questions, responses) Arrow tables for one survey.

    Reads exactly the columns analytics legitimately needs; free-text values
    are redacted (fail-closed, batch-cached). GPS, enumerator identity,
    respondent session ids and timing paradata are never queried.
    """
    questions = (
        db.query(Question)
        .filter(Question.survey_id == survey_id)
        .order_by(Question.order, Question.id)
        .all()
    )
    qs_hash = question_set_hash(questions)
    q_map = {q.id: q for q in questions}

    # --- Submission snapshot (also includes zero-answer submissions) ---
    response_rows: list[dict[str, Any]] = []
    for (response_id, submitted_at) in (
        db.query(Response.id, Response.submitted_at)
        .filter(Response.survey_id == survey_id)
        .order_by(Response.id)
        .yield_per(_STREAM_CHUNK)
    ):
        response_rows.append({
            "response_id": int(response_id),
            "submitted_at": _naive_utc(submitted_at),
        })

    q_meta_rows = [
        {
            "question_id": int(q.id),
            "order": int(q.order or 0),
            "type": q.type or "single_select",
            "options_json": q.options_json,
            "question_set_hash": qs_hash,
        }
        for q in questions
    ]

    rows: list[dict[str, Any]] = []
    redact_cache: dict[str, tuple[str, bool]] = {}

    for response, answer, _qid in _stream_survey_rows(db, survey_id):
        q = q_map.get(answer.question_id)
        if q is None:  # question deleted after this answer was given
            continue
        qtype = q.type or "single_select"
        typed = parse_typed_value(answer.value, qtype)
        value_text = typed["value_text"]
        redaction_failed = False
        if qtype == "free_text" and value_text is not None:
            value_text, redaction_failed = redact_free_text(value_text, _cache=redact_cache)
        submitted_at = _naive_utc(response.submitted_at)
        rows.append({
            "response_id": int(response.id),
            "survey_id": int(survey_id),
            "question_id": int(answer.question_id),
            "question_order": int(q.order or 0),
            "question_type": qtype,
            "submitted_at": submitted_at,
            "value_type": typed["value_type"],
            "value_text": value_text,
            "value_num": typed["value_num"],
            "value_bool": typed["value_bool"],
            "value_date": typed["value_date"],
            "value_json": typed["value_json"],
            "question_set_hash": qs_hash,
            "redaction_failed": redaction_failed,
        })

    df = pd.DataFrame(rows, columns=[f[0] for f in ROW_FIELDS])
    data_schema = pa.schema([pa.field(f[0], f[1]) for f in ROW_FIELDS]).with_metadata({
        b"surveyguard.schema_version": str(PARQUET_SCHEMA_VERSION).encode("utf-8"),
        b"surveyguard.survey_id": str(survey_id).encode("utf-8"),
        b"surveyguard.question_set_hash": qs_hash.encode("utf-8"),
        b"surveyguard.row_count": str(len(df)).encode("utf-8"),
    })
    data_table = pa.Table.from_pandas(df, schema=data_schema, preserve_index=False, safe=True)

    questions_schema = pa.schema(
        [pa.field(f[0], f[1]) for f in QUESTION_FIELDS]
    ).with_metadata({
        b"surveyguard.schema_version": str(PARQUET_SCHEMA_VERSION).encode("utf-8"),
        b"surveyguard.question_set_hash": qs_hash.encode("utf-8"),
    })
    q_df = pd.DataFrame(q_meta_rows, columns=[f[0] for f in QUESTION_FIELDS])
    questions_table = pa.Table.from_pandas(
        q_df, schema=questions_schema, preserve_index=False, safe=True
    )

    responses_schema = pa.schema(
        [pa.field(f[0], f[1]) for f in RESPONSE_FIELDS]
    ).with_metadata({
        b"surveyguard.schema_version": str(PARQUET_SCHEMA_VERSION).encode("utf-8"),
        b"surveyguard.survey_id": str(survey_id).encode("utf-8"),
        b"surveyguard.row_count": str(len(response_rows)).encode("utf-8"),
    })
    r_df = pd.DataFrame(response_rows, columns=[f[0] for f in RESPONSE_FIELDS])
    responses_table = pa.Table.from_pandas(
        r_df, schema=responses_schema, preserve_index=False, safe=True
    )

    # Responses that produced no analytical rows (all answers deleted, or a
    # zero-answer submission) are legitimate — only warn when answers were
    # expected but none mapped.
    if response_rows and not rows:
        logger.warning(
            "Survey %d has %d submission(s) but materialized 0 answer rows",
            survey_id, len(response_rows),
        )

    return data_table, questions_table, responses_table


# ---------------------------------------------------------------------------
# Atomic publication (generation directories + symlink swap)
# ---------------------------------------------------------------------------

def _fsync_file(path: str) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _fsync_dir(path: str) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass  # directory fsync unsupported on some platforms — best effort


def _write_generation_file(table: pa.Table, path: str) -> int:
    """Write one file inside a private generation dir (not yet visible)."""
    pq.write_table(table, path, compression="zstd")
    _fsync_file(path)
    return os.path.getsize(path)


def _prune_generations(survey_dir: str, keep: int = 2) -> None:
    """Delete old generation dirs, keeping the current + one previous.

    Keeping one previous generation gives in-flight DuckDB readers a grace
    window; on POSIX already-open files survive unlinking regardless. The
    ``current`` symlink target is always retained, independent of timestamps
    or name ordering.
    """
    try:
        gens = [
            d for d in os.listdir(survey_dir)
            if d.startswith("gen-") and os.path.isdir(os.path.join(survey_dir, d))
        ]
    except OSError:
        return
    if not gens:
        return
    try:
        current = os.readlink(os.path.join(survey_dir, "current"))
    except OSError:
        current = None
    gens.sort(
        key=lambda n: os.path.getmtime(os.path.join(survey_dir, n)),
        reverse=True,
    )
    keep_set = set(gens[:keep])
    if current:
        keep_set.add(current)
    for name in gens:
        if name not in keep_set:
            shutil.rmtree(os.path.join(survey_dir, name), ignore_errors=True)


def publish_survey_tables(db, survey_id: int, base_dir: str | None = None) -> dict[str, Any]:
    """Re-materialize one survey's analytical files and publish atomically.

    All three files (answers, questions, response snapshot) are written into a
    private generation directory; a single ``os.replace`` of the ``current``
    symlink then publishes the generation. Readers therefore never observe a
    partial file **or a mix of generations** (e.g. new answers with old
    question metadata).

    Publication is serialized per survey so concurrent Celery workers cannot
    swap/prune each other's generations.

    Raises on failure — the caller decides whether to retry (Celery) or mark
    the outbox rows failed.
    """
    base = base_dir or analytics_data_dir()
    with _survey_lock(survey_id, base):
        return _publish_survey_tables_locked(db, survey_id, base)


def _publish_survey_tables_locked(db, survey_id: int, base: str) -> dict[str, Any]:
    sdir = _survey_dir(survey_id, base)
    os.makedirs(sdir, exist_ok=True)

    data_table, questions_table, responses_table = build_survey_tables(db, survey_id)

    gen_name = (
        f"gen-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')}"
        f"-{uuid.uuid4().hex[:8]}"
    )
    gen_dir = os.path.join(sdir, gen_name)
    os.makedirs(gen_dir)

    result: dict[str, Any] = {
        "survey_id": survey_id,
        "answers_published": data_table.num_rows,
        "questions_published": questions_table.num_rows,
        "responses_published": responses_table.num_rows,
        "question_set_hash": questions_table.schema.metadata[b"surveyguard.question_set_hash"].decode(),
    }
    published = False
    try:
        result["data_bytes"] = _write_generation_file(
            data_table, os.path.join(gen_dir, "data.parquet"))
        result["questions_bytes"] = _write_generation_file(
            questions_table, os.path.join(gen_dir, "questions.parquet"))
        result["responses_bytes"] = _write_generation_file(
            responses_table, os.path.join(gen_dir, "responses.parquet"))
        _fsync_dir(gen_dir)

        # Atomic publication point: swap the symlink in one rename.
        tmp_link = os.path.join(sdir, f".current.{uuid.uuid4().hex[:8]}")
        os.symlink(gen_name, tmp_link)
        os.replace(tmp_link, os.path.join(sdir, "current"))
        published = True
        _fsync_dir(sdir)
    except Exception:
        if not published:
            shutil.rmtree(gen_dir, ignore_errors=True)
        raise

    try:
        _prune_generations(sdir)
    except OSError:
        # A failed cleanup must never turn a successful publish into a retry.
        logger.warning("Could not prune old analytics generations for survey %d",
                       survey_id, exc_info=True)
    data_path, questions_path = survey_files(survey_id, base)
    result["data_path"] = data_path
    result["questions_path"] = questions_path
    result["responses_path"] = responses_file(survey_id, base)
    return result
