"""analytics/service.py — transactional-outbox orchestration.

Claim / retry / checkpoint semantics
------------------------------------
* claim_pending_outbox: selects at most ``limit`` outbox rows that are
  ``pending`` or stale-``processing`` (a previous worker crashed after
  claiming), under ``FOR UPDATE SKIP LOCKED`` so concurrent Celery workers
  never process the same response. Marks them ``processing`` and commits
  immediately — the claim itself is the persistent checkpoint.
* process_pending_outbox: per affected survey, re-materializes the whole
  survey's Parquet files from MySQL (short transactions, one per survey),
  then marks claimed rows ``processed``. Rows are idempotent: re-running a
  claim produces the same published files (atomic replace).
* Retry policy: on materialization failure the rows go back to ``pending``
  (``attempts`` retained) unless attempts reached the configured maximum,
  in which case they are marked ``failed`` with the error message.
* Duplicate task delivery: SKIP LOCKED claims make double-claiming
  impossible, and even if two runs race on different rows of the same
  survey the final published file is a deterministic full rebuild.
* Updates/deletions: because materialization is a full per-survey rebuild,
  any change in MySQL (added answers, deleted answers) is reflected as soon
  as the outbox row for that survey is re-processed — no timestamp logic.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Survey, AnalyticsOutbox
from app.services.analytics.export import delete_survey_files, publish_survey_tables

logger = logging.getLogger(__name__)


def _default_session_factory():
    from app.database import SessionLocal
    return SessionLocal()


# ---------------------------------------------------------------------------
# Claiming (persistent checkpoint + bounded batch)
# ---------------------------------------------------------------------------

def claim_pending_outbox(
    db: Session,
    limit: int | None = None,
    max_attempts: int | None = None,
    stale_minutes: int | None = None,
    survey_scope=None,
) -> list[int]:
    """Atomically claim up to ``limit`` outbox rows for processing.

    Claimed rows are moved to ``processing`` and committed before any file
    work begins, so a worker crash never loses a response from analytics —
    the row becomes reclaimable after ``stale_minutes``.

    Concurrency: the SELECT runs under ``FOR UPDATE SKIP LOCKED`` (MySQL 8)
    so a second Celery worker claims a disjoint set; a row a peer is
    currently processing is invisible until it goes stale or completes.
    SQLite (tests) silently ignores the FOR UPDATE clause.
    """
    settings = get_settings()
    limit = limit or settings.ANALYTICS_EXPORT_BATCH_SIZE
    max_attempts = max_attempts or settings.ANALYTICS_EXPORT_MAX_ATTEMPTS
    stale_minutes = stale_minutes or settings.ANALYTICS_EXPORT_STALE_MINUTES
    now = datetime.now(timezone.utc).replace(tzinfo=None)  # naive-UTC rows
    cutoff = now - timedelta(minutes=stale_minutes)

    stmt = (
        select(AnalyticsOutbox.id)
        .where(
            (AnalyticsOutbox.status == "pending")
            | (
                (AnalyticsOutbox.status == "processing")
                & (AnalyticsOutbox.last_attempted_at < cutoff)
            )
            | (
                (AnalyticsOutbox.status == "failed")
                & (AnalyticsOutbox.attempts < max_attempts)
            )
        )
        .order_by(AnalyticsOutbox.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    if survey_scope is not None:
        stmt = stmt.where(AnalyticsOutbox.survey_id.in_(survey_scope))
    ids = db.execute(stmt).scalars().all()
    if not ids:
        return []

    db.execute(
        update(AnalyticsOutbox)
        .where(AnalyticsOutbox.id.in_(ids))
        .values(
            status="processing",
            attempts=AnalyticsOutbox.attempts + 1,
            last_attempted_at=now,
        )
    )
    db.commit()
    return list(ids)


# ---------------------------------------------------------------------------
# Router-side hooks (transactional outbox insert / re-mark)
# ---------------------------------------------------------------------------

def mark_survey_pending(db: Session, survey_id: int) -> int:
    """Re-flag a survey's processed outbox rows as pending.

    Called by the survey/question mutation endpoints (add/update/delete
    question) so the next export rebuilds files with the new questionnaire
    fingerprint (question_set_hash) instead of silently mixing versions.

    A questionnaire change is new information, so rows that previously
    exhausted their retry budget get a fresh budget; otherwise a single
    transient failure would permanently block re-publication.
    """
    res = db.execute(
        update(AnalyticsOutbox)
        .where(AnalyticsOutbox.survey_id == survey_id)
        .where(AnalyticsOutbox.status.in_(["processed", "failed"]))
        .values(
            status="pending",
            processed_at=None,
            attempts=0,
            error_message=None,
            last_attempted_at=None,
        )
    )
    return res.rowcount or 0


def add_outbox_row(db: Session, response_id: int, survey_id: int) -> None:
    """Insert the outbox row inside the submission transaction.

    Idempotence: AnalyticsOutbox.response_id is UNIQUE, so a response is
    never ingested twice even under retried submissions/duplicate dispatch.
    """
    db.add(AnalyticsOutbox(response_id=response_id, survey_id=survey_id))


def enqueue_export() -> None:
    """Queue one bounded export batch (post-commit, non-fatal).

    Must be called only after the transaction that created/re-flagged outbox
    rows has committed — otherwise a worker could claim before the rows exist.
    """
    try:
        from app.services.analytics.tasks import export_analytics_batch
        export_analytics_batch.delay()
    except Exception:
        # Rows remain pending; any later submission/manual export drains them.
        logger.warning("Failed to enqueue analytics export task", exc_info=True)


def sweep_orphaned_surveys(db: Session) -> int:
    """Remove published files whose survey no longer exists in MySQL.

    The outbox-row sweep only sees surveys with claimable rows. A survey
    deleted **after** its rows were processed would otherwise leave its
    Parquet files readable forever, so every export run also reconciles the
    published directory against the source of truth.
    """
    from app.services.analytics.queries import survey_ids_with_data

    published = survey_ids_with_data()
    if not published:
        return 0
    existing = {
        sid for (sid,) in db.query(Survey.id)
        .filter(Survey.id.in_(published))
        .all()
    }
    removed = 0
    for survey_id in set(published) - existing:
        if delete_survey_files(survey_id):
            removed += 1
            logger.info("Retention: removed orphaned analytics for survey %d", survey_id)
    return removed


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

def process_pending_outbox(
    db: Session | None = None,
    claim_limit: int | None = None,
    max_attempts: int | None = None,
    session_factory: Any = None,
    survey_scope=None,
) -> dict[str, Any]:
    """Claim pending outbox rows and re-materialize the affected surveys.

    Each survey is materialized on a fresh short session (``session_factory``
    overrides which sessionmaker is used — tests inject an SQLite factory);
    failures are contained per survey. Returns a JSON-compatible summary.
    """
    settings = get_settings()
    max_attempts = max_attempts or settings.ANALYTICS_EXPORT_MAX_ATTEMPTS
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    owns_db = db is None
    if db is None:
        from app.database import SessionLocal
        db = SessionLocal()
    if session_factory is None:
        session_factory = _default_session_factory

    summary: dict[str, Any] = {
        "claimed": 0, "surveys_processed": [], "surveys_failed": [],
        "succeeded": 0, "failed": 0, "retention_deleted": 0,
        "surveys_removed": 0,
    }

    try:
        # Reconcile published files even when there is no claimable work.
        if survey_scope is None:
            summary["surveys_removed"] = sweep_orphaned_surveys(db)
        claimed_ids = claim_pending_outbox(db, claim_limit, max_attempts, survey_scope=survey_scope)
        summary["claimed"] = len(claimed_ids)
        if not claimed_ids:
            return summary

        claims = (
            db.query(AnalyticsOutbox)
            .filter(AnalyticsOutbox.id.in_(claimed_ids))
            .all()
        )
        by_survey: dict[int, list[int]] = {}
        for row in claims:
            by_survey.setdefault(row.survey_id, []).append(row.id)

        existing_surveys = {
            sid
            for (sid,) in db.query(Survey.id)
            .filter(Survey.id.in_(list(by_survey)))
            .all()
        }

        for survey_id, outbox_ids in by_survey.items():
            if survey_id not in existing_surveys:
                # Retention sweep: source data is gone — remove published
                # analytics files and close the outbox rows permanently.
                delete_survey_files(survey_id)
                db.execute(
                    update(AnalyticsOutbox)
                    .where(AnalyticsOutbox.id.in_(outbox_ids))
                    .values(status="deleted", processed_at=now)
                )
                db.commit()
                summary["retention_deleted"] += len(outbox_ids)
                continue

            # Fresh short session: the file export must never ride a long
            # transaction that also mutates outbox status.
            export_db = session_factory()
            succeeded = False
            error: str | None = None
            try:
                result = publish_survey_tables(export_db, survey_id)
                export_db.rollback()
                succeeded = True
                summary["succeeded"] += len(outbox_ids)
                summary["surveys_processed"].append({
                    "survey_id": survey_id,
                    "answers": result["answers_published"],
                })
            except Exception as exc:
                logger.exception("Analytics export failed for survey %d", survey_id)
                error = f"{type(exc).__name__}: {exc}"[:500]
                summary["failed"] += len(outbox_ids)
                summary["surveys_failed"].append({"survey_id": survey_id, "error": error})
            finally:
                export_db.close()

            # Bounded per-row update (the claimed rows are already in memory).
            claim_rows = (
                db.query(AnalyticsOutbox)
                .filter(AnalyticsOutbox.id.in_(outbox_ids))
                .all()
            )
            for row in claim_rows:
                row.last_attempted_at = now
                if succeeded:
                    row.status = "processed"
                    row.processed_at = now
                    row.error_message = None
                elif (row.attempts or 0) >= max_attempts:
                    row.status = "failed"
                    row.error_message = error
                else:
                    row.status = "pending"  # retriable — remains a checkpoint
                    row.error_message = error
            db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        if owns_db:
            db.close()

    return summary
