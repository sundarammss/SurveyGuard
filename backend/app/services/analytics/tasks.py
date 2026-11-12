"""analytics/tasks.py — Celery entry points for the outbox export pipeline.

Dispatch model (mirrors the anonymization/fraud task modules):

    submit_response / submit_public_response
        └─ export_analytics_batch.delay()   (post-commit, non-fatal on error)
        + retention sweep reuses the same task; re-marking rows via
          mark_survey_pending() is enough to trigger the next run.

Duplicate delivery / idempotence: claim_pending_outbox marks claimed rows
'processing' immediately under FOR UPDATE SKIP LOCKED and the materializer
publishes via atomic replace, so a redelivered task is a no-op.
"""
from __future__ import annotations

import logging

from app.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="analytics.export_analytics_batch", bind=True)
def export_analytics_batch(self) -> dict:
    """Process one bounded batch of pending analytics-outbox rows."""
    from app.services.analytics.service import process_pending_outbox

    try:
        summary = process_pending_outbox()
    except Exception as exc:
        # acks_late + reject_on_worker_loss already covers crash recoveries;
        # log and re-raise so the broker schedules a retry via the queue.
        logger.error("export_analytics_batch crashed: %s", exc)
        raise
    logger.info("export_analytics_batch summary: %s", summary)
    return summary
