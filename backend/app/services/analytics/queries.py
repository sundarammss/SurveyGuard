"""analytics/queries.py — DuckDB read layer over the published Parquet files.

Safety properties
-----------------
* Every call opens a fresh **in-memory read-only** DuckDB connection
  (``duckdb.connect(":memory:")``). No writable database file is shared
  between FastAPI worker processes, so there is no multi-process write
  contention by construction.
* Only published generations are read: every query path goes through the
  ``current`` symlink, which is swapped atomically after all files of a
  generation are complete. Private generation directories are never queried.
* Query parameters are bound (no string interpolation of user input into
  SQL); result sets are bounded by explicit limits.
* Privacy: the analytical files themselves already exclude identifiers and
  paradata, so exposures reachable from here are aggregate only.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any

import duckdb

from app.services.analytics.export import analytics_data_dir, responses_file, survey_files

logger = logging.getLogger(__name__)

MAX_CATEGORIES = 1000      # bounded distribution rows
MAX_TREND_POINTS = 366     # bounded trend points
MAX_CROSS_TAB_CATEGORIES = 50   # per-axis category cap for cross-tabs
MAX_CROSS_TAB_CELLS = 2500      # absolute cell bound (50 x 50)


class AnalyticsDataUnavailable(Exception):
    """Raised when no analytical files have been published yet."""


def _survey_exists(survey_id: int, base: str | None = None) -> str | None:
    """Return the answers path when a complete published generation exists.

    Publication swaps all three files atomically, so requiring answers,
    question metadata and the response snapshot is a valid readiness check.
    """
    data_path, questions_path = survey_files(survey_id, base)
    if (
        not _files_ready(data_path)
        or not _files_ready(questions_path)
        or not _files_ready(responses_file(survey_id, base))
    ):
        return None
    return data_path


def has_published_data(survey_id: int, base: str | None = None) -> bool:
    return _survey_exists(survey_id, base) is not None


def _files_ready(path: str) -> bool:
    return os.path.exists(path) and os.path.getsize(path) > 0


def _connect() -> duckdb.DuckDBPyConnection:
    """Fresh in-memory connection per call — safe across processes."""
    return duckdb.connect(":memory:")


def survey_ids_with_data(base: str | None = None) -> list[int]:
    """Survey ids whose published analytical files are ready for querying."""
    root = os.path.join(base or analytics_data_dir(), "surveys")
    if not os.path.isdir(root):
        return []
    out: list[int] = []
    for name in sorted(os.listdir(root)):
        if not name.startswith("survey_id="):
            continue
        try:
            sid = int(name.split("=", 1)[1])
        except ValueError:
            continue
        data_path, questions_path = survey_files(sid, base)
        if (
            _files_ready(data_path)
            and _files_ready(questions_path)
            and _files_ready(responses_file(sid, base))
        ):
            out.append(sid)
    return out


# ---------------------------------------------------------------------------
# Query implementations
# ---------------------------------------------------------------------------


def submission_summary(survey_id: int, base: str | None = None) -> dict[str, Any]:
    """Submission counts from the response snapshot + answer-row totals.

    ``responses`` comes from ``responses.parquet`` so zero-answer submissions
    are counted; answer statistics come from the answer rows.
    """
    path = _survey_exists(survey_id, base)
    if not path:
        raise AnalyticsDataUnavailable(f"No published analytics for survey {survey_id}")
    con = _connect()
    try:
        answers = con.execute(
            """
            SELECT COUNT(*) AS answer_rows,
                   SUM(CAST(value_type = 'missing' AS INTEGER)) AS missing_answers
            FROM read_parquet(?)
            """,
            [path],
        ).fetchone()
        submissions = con.execute(
            """
            SELECT COUNT(*) AS responses,
                   MIN(submitted_at) AS first_submitted,
                   MAX(submitted_at) AS last_submitted
            FROM read_parquet(?)
            """,
            [responses_file(survey_id, base)],
        ).fetchone()
        questions_path = survey_files(survey_id, base)[1]
        n_questions = 0
        if _files_ready(questions_path):
            n_questions = con.execute(
                "SELECT COUNT(*) FROM read_parquet(?)", [questions_path]
            ).fetchone()[0]
        return {
            "survey_id": survey_id,
            "responses": int(submissions[0]),
            "answers": int(answers[0]),
            "questions": int(n_questions),
            "missing_answers": int(answers[1] or 0),
            "first_submitted": submissions[1].isoformat() if submissions[1] else None,
            "last_submitted": submissions[2].isoformat() if submissions[2] else None,
        }
    finally:
        con.close()


def answer_distribution(
    survey_id: int, question_id: int, base: str | None = None
) -> dict[str, Any]:
    """Per-category counts for one question (bounded).

    Multi-choice answers carry a normalized JSON array in ``value_json``;
    top-level DuckDB groups are bounded, and the (small) ``value_json``
    groups are exploded in Python to per-option counts — this keeps the
    SQL portable instead of relying on JSON-array extraction functions.
    """
    path = _survey_exists(survey_id, base)
    if not path:
        raise AnalyticsDataUnavailable(f"No published analytics for survey {survey_id}")
    con = _connect()
    try:
        rows = con.execute(
            f"""
            SELECT value_type, value_text, value_json, COUNT(*) AS count
            FROM read_parquet(?)
            WHERE question_id = ?
            GROUP BY value_type, value_text, value_json
            ORDER BY count DESC
            LIMIT {MAX_CATEGORIES}
            """,
            [path, question_id],
        ).fetchall()

        categoricals: list[dict[str, Any]] = []
        option_counts: dict[str, int] = {}
        for value_type, value_text, value_json, count in rows:
            if value_type == "missing":
                continue
            if value_type == "multi_choice" and value_json:
                for opt in json.loads(value_json):
                    option_counts[opt] = option_counts.get(opt, 0) + int(count)
            else:
                categoricals.append(
                    {"value": value_text, "value_type": value_type, "count": int(count)}
                )
        q_rows = con.execute(
            "SELECT COUNT(DISTINCT response_id) FROM read_parquet(?) "
            "WHERE question_id = ? AND value_type <> 'missing'",
            [path, question_id],
        ).fetchone()
        return {
            "survey_id": survey_id,
            "question_id": question_id,
            "answered_responses": int(q_rows[0]),
            "categories": categoricals[:MAX_CATEGORIES],
            "options": [
                {"option": o, "count": c}
                for o, c in sorted(option_counts.items(), key=lambda kv: -kv[1])[:MAX_CATEGORIES]
            ],
        }
    finally:
        con.close()


def numeric_summary(
    survey_id: int, question_id: int, base: str | None = None
) -> dict[str, Any]:
    """Numerical summaries over ``value_num`` values of one question."""
    path = _survey_exists(survey_id, base)
    if not path:
        raise AnalyticsDataUnavailable(f"No published analytics for survey {survey_id}")
    con = _connect()
    try:
        row = con.execute(
            """
            SELECT COUNT(*)                                              AS numeric_answers,
                   MIN(value_num)                                        AS min,
                   MAX(value_num)                                        AS max,
                   AVG(value_num)                                        AS mean,
                   STDDEV_SAMP(value_num)                                AS std,
                   QUANTILE_CONT(value_num, 0.25)                        AS p25,
                   QUANTILE_CONT(value_num, 0.5)                         AS p50,
                   QUANTILE_CONT(value_num, 0.75)                        AS p75
            FROM read_parquet(?)
            WHERE question_id = ? AND value_type = 'numeric'
            """,
            [path, question_id],
        ).fetchone()
        numeric_answers = int(row[0] or 0)
        return {
            "survey_id": survey_id,
            "question_id": question_id,
            "numeric_answers": numeric_answers,
            "min": row[1] if numeric_answers else None,
            "max": row[2] if numeric_answers else None,
            "mean": row[3] if numeric_answers else None,
            "std": row[4] if numeric_answers else None,
            "percentiles": (
                {"p25": row[5], "p50": row[6], "p75": row[7]}
                if numeric_answers else None
            ),
        }
    finally:
        con.close()


def response_trend(
    survey_id: int, limit_days: int = MAX_TREND_POINTS, base: str | None = None
) -> dict[str, Any]:
    """Per-day submission counts over the **most recent** ``limit_days`` days.

    Uses the response snapshot (zero-answer submissions included) and filters
    by a date cutoff so the bounded window always covers recent activity —
    never the oldest rows in the file.
    """
    if not _survey_exists(survey_id, base):
        raise AnalyticsDataUnavailable(f"No published analytics for survey {survey_id}")
    limit_days = max(1, min(int(limit_days), MAX_TREND_POINTS))
    today = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0, tzinfo=None
    )
    cutoff = today - timedelta(days=limit_days - 1)
    con = _connect()
    try:
        rows = con.execute(
            """
            SELECT CAST(CAST(submitted_at AS DATE) AS VARCHAR) AS date,
                   COUNT(*)                                    AS count
            FROM read_parquet(?)
            WHERE submitted_at >= ?
            GROUP BY 1
            ORDER BY 1
            """,
            [responses_file(survey_id, base), cutoff],
        ).fetchall()
        return {"survey_id": survey_id, "trend": [{"date": r[0], "count": r[1]} for r in rows]}
    finally:
        con.close()


def missing_response_analysis(
    survey_id: int, base: str | None = None
) -> dict[str, Any]:
    """Per-question non-response counts against all submissions.

    ``answered_responses`` excludes rows whose ``value_type`` is ``'missing'``
    (blank answers are non-response, not answers), and the denominator comes
    from the response snapshot so zero-answer submissions are counted.

    Note: analysis includes branch-skipped questions (a respondent who was
    never routed to a question counts as 'missing'). This is the documented
    interpretation: 'non-response', not 'validity violation'.
    """
    path = _survey_exists(survey_id, base)
    if not path:
        raise AnalyticsDataUnavailable(f"No published analytics for survey {survey_id}")
    questions_path = survey_files(survey_id, base)[1]
    if not _files_ready(questions_path):
        return {"survey_id": survey_id, "total_responses": 0, "questions": []}
    con = _connect()
    try:
        total = con.execute(
            "SELECT COUNT(*) FROM read_parquet(?)", [responses_file(survey_id, base)]
        ).fetchone()[0]
        rows = con.execute(
            f"""
            WITH answered AS (
                SELECT question_id, COUNT(DISTINCT response_id) AS answered
                FROM read_parquet(?)
                WHERE value_type <> 'missing'
                GROUP BY question_id
            )
            SELECT q.question_id,
                   q.order,
                   q.type,
                   COALESCE(a.answered, 0) AS answered
            FROM read_parquet(?) q
            LEFT JOIN answered a USING (question_id)
            ORDER BY q.order, q.question_id
            LIMIT {MAX_CATEGORIES}
            """,
            [path, questions_path],
        ).fetchall()
        return {
            "survey_id": survey_id,
            "total_responses": int(total),
            "questions": [
                {
                    "question_id": r[0],
                    "order": r[1],
                    "type": r[2],
                    "answered_responses": int(r[3]),
                }
                for r in rows
            ],
        }
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Cross-tabulation + completion overview
# ---------------------------------------------------------------------------

def _categorical_kv() -> str:
    """Shared SQL fragment: one (response_id, key) row per ticked categorical
    answer.

    Deliberately restricted to ``choice``/``boolean`` single answers and
    exploded multi-choice options — numeric, date and free-text answers are
    excluded so each axis stays "categorical" like an industry cross-tab.
    """
    return f"""
        SELECT response_id, value_text AS k
        FROM read_parquet(?)
        WHERE question_id = ? AND value_type IN ('choice', 'boolean')
          AND value_text IS NOT NULL AND value_text <> ''
        UNION ALL
        SELECT response_id, opt
        FROM read_parquet(?), UNNEST(from_json(value_json, '["VARCHAR"]')) AS t(opt)
        WHERE question_id = ? AND value_type = 'multi_choice'
          AND value_json IS NOT NULL
    """


def cross_tabulation(
    survey_id: int,
    row_question_id: int,
    col_question_id: int,
    base: str | None = None,
) -> dict[str, Any]:
    """Count submissions per (row-question value x col-question value) cell.

    Multi-select questions are exploded per ticked option, so a response can
    contribute to several cells of an axis (documented, option-level counting).
    Categories beyond the top ``MAX_CROSS_TAB_CATEGORIES`` per axis are folded
    out and reported via ``row_truncated`` / ``col_truncated``.
    """
    path = _survey_exists(survey_id, base)
    if not path:
        raise AnalyticsDataUnavailable(f"No published analytics for survey {survey_id}")
    con = _connect()
    try:
        cell_rows = con.execute(
            f"""
            WITH r AS ({_categorical_kv()}),
                 c AS ({_categorical_kv()})
            SELECT r.k AS row_key, c.k AS col_key, COUNT(*) AS n
            FROM r JOIN c ON r.response_id = c.response_id
            GROUP BY 1, 2
            LIMIT {MAX_CROSS_TAB_CELLS + 1}
            """,
            [path, row_question_id, path, row_question_id,
             path, col_question_id, path, col_question_id],
        ).fetchall()

        paired = con.execute(
            f"""
            WITH r AS ({_categorical_kv()}),
                 c AS ({_categorical_kv()})
            SELECT COUNT(DISTINCT r.response_id)
            FROM r JOIN c ON r.response_id = c.response_id
            """,
            [path, row_question_id, path, row_question_id,
             path, col_question_id, path, col_question_id],
        ).fetchone()[0]

        answered_row = con.execute(
            "SELECT COUNT(DISTINCT response_id) FROM read_parquet(?) "
            "WHERE question_id = ? AND value_type <> 'missing'",
            [path, row_question_id],
        ).fetchone()[0]
        answered_col = con.execute(
            "SELECT COUNT(DISTINCT response_id) FROM read_parquet(?) "
            "WHERE question_id = ? AND value_type <> 'missing'",
            [path, col_question_id],
        ).fetchone()[0]

        row_totals: dict[str, int] = {}
        col_totals: dict[str, int] = {}
        cells = [(str(rk), str(ck), int(n)) for rk, ck, n in cell_rows]
        for rk, ck, n in cells:
            row_totals[rk] = row_totals.get(rk, 0) + n
            col_totals[ck] = col_totals.get(ck, 0) + n

        row_keys = sorted(row_totals.items(), key=lambda kv: (-kv[1], kv[0]))
        col_keys = sorted(col_totals.items(), key=lambda kv: (-kv[1], kv[0]))
        row_truncated = len(row_keys) > MAX_CROSS_TAB_CATEGORIES
        col_truncated = len(col_keys) > MAX_CROSS_TAB_CATEGORIES
        row_keys = row_keys[:MAX_CROSS_TAB_CATEGORIES]
        col_keys = col_keys[:MAX_CROSS_TAB_CATEGORIES]
        keep_rows = {k for k, _ in row_keys}
        keep_cols = {k for k, _ in col_keys}
        cells = [c for c in cells if c[0] in keep_rows and c[1] in keep_cols]

        return {
            "survey_id": survey_id,
            "row_question_id": row_question_id,
            "col_question_id": col_question_id,
            "cells": [{"row": r, "col": c, "count": n} for r, c, n in cells],
            "row_keys": [{"value": k, "total": t} for k, t in row_keys],
            "col_keys": [{"value": k, "total": t} for k, t in col_keys],
            "total_paired": int(paired),
            "row_answered": int(answered_row),
            "col_answered": int(answered_col),
            "row_truncated": row_truncated,
            "col_truncated": col_truncated,
        }
    finally:
        con.close()


_BUCKET_LABELS = ("No answers", "1–25%", "26–50%", "51–75%", "76–99%", "100%")


def completion_overview(survey_id: int, base: str | None = None) -> dict[str, Any]:
    """Submission-level completion stats from the snapshot + answer rows.

    Zero-answer submissions are included (they are submissions too). Rates
    are percentages in the 0-100 range with the survey's question count as
    the denominator.
    """
    path = _survey_exists(survey_id, base)
    if not path:
        raise AnalyticsDataUnavailable(f"No published analytics for survey {survey_id}")
    questions_path = survey_files(survey_id, base)[1]
    con = _connect()
    try:
        n_questions = 0
        if _files_ready(questions_path):
            n_questions = int(
                con.execute(
                    "SELECT COUNT(*) FROM read_parquet(?)", [questions_path]
                ).fetchone()[0]
            )

        row = con.execute(
            """
            WITH answered AS (
                SELECT response_id,
                       SUM(CAST(value_type <> 'missing' AS INTEGER)) AS n
                FROM read_parquet(?)
                GROUP BY response_id
            )
            SELECT COUNT(*)                                   AS total,
                   AVG(COALESCE(a.n, 0))                      AS avg_answers,
                   SUM(CASE WHEN ? > 0 AND COALESCE(a.n, 0) >= ? THEN 1 ELSE 0 END) AS fully,
                   SUM(CASE WHEN COALESCE(a.n, 0) = 0 THEN 1 ELSE 0 END)            AS untouched,
                   SUM(CASE WHEN COALESCE(a.n, 0) > 0
                             AND (? = 0 OR COALESCE(a.n, 0) < ?) THEN 1 ELSE 0 END) AS partial
            FROM read_parquet(?) r
            LEFT JOIN answered a ON a.response_id = r.response_id
            """,
            [path, n_questions, n_questions, n_questions, n_questions,
             responses_file(survey_id, base)],
        ).fetchone()

        total = int(row[0] or 0)
        avg_answers = float(row[1] or 0.0)
        fully = int(row[2] or 0)
        untouched = int(row[3] or 0)
        partial = int(row[4] or 0)

        bucket_row = con.execute(
            """
            WITH answered AS (
                SELECT response_id,
                       SUM(CAST(value_type <> 'missing' AS INTEGER)) AS n
                FROM read_parquet(?)
                GROUP BY response_id
            ),
            frac AS (
                SELECT CASE WHEN ? > 0
                            THEN CAST(COALESCE(a.n, 0) AS DOUBLE) / ?
                            ELSE 0.0 END AS f
                FROM read_parquet(?) r
                LEFT JOIN answered a ON a.response_id = r.response_id
            )
            SELECT
                SUM(CASE WHEN f = 0.0                       THEN 1 ELSE 0 END),
                SUM(CASE WHEN f > 0.0 AND f <= 0.25         THEN 1 ELSE 0 END),
                SUM(CASE WHEN f > 0.25 AND f <= 0.50        THEN 1 ELSE 0 END),
                SUM(CASE WHEN f > 0.50 AND f <= 0.75        THEN 1 ELSE 0 END),
                SUM(CASE WHEN f > 0.75 AND f < 1.0          THEN 1 ELSE 0 END),
                SUM(CASE WHEN f >= 1.0                      THEN 1 ELSE 0 END)
            FROM frac
            """,
            [path, n_questions, n_questions, responses_file(survey_id, base)],
        ).fetchone()
        buckets = [
            {"label": label, "count": int(count or 0)}
            for label, count in zip(_BUCKET_LABELS, bucket_row)
        ]

        avg_answer_rate = (avg_answers / n_questions * 100.0) if n_questions > 0 else 0.0
        full_completion_rate = (fully / total * 100.0) if total > 0 else 0.0
        return {
            "survey_id": survey_id,
            "total_responses": total,
            "questions": n_questions,
            "fully_completed": fully,
            "partial_completed": partial,
            "untouched": untouched,
            "full_completion_rate": round(full_completion_rate, 1),
            "avg_answer_rate": round(avg_answer_rate, 1),
            "avg_answers_per_response": round(avg_answers, 2),
            "buckets": buckets,
        }
    finally:
        con.close()
