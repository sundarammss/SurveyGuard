"""Celery stages for durable synthetic runs."""
from functools import partial
import logging
from pathlib import Path

import httpx
from redis import Redis
from sqlalchemy import update

from app.celery_app import celery_app
from app.config import get_settings
from app.database import SessionLocal
from app.models import SyntheticResponse, SyntheticRun
from app.services.synthetic.generation import (
    Ollama, RespondentError, RunError, generate_interview, inference_slot,
)
from app.services.synthetic.personas import PersonaIndexError, select_personas

logger = logging.getLogger(__name__)
ACTIVE_PHASES = ("queued", "selecting_personas", "generating_responses")


def update_run(run_id, *conditions, **values):
    with SessionLocal.begin() as db:
        return db.execute(update(SyntheticRun).where(SyntheticRun.id == run_id, *conditions).values(**values)).rowcount


def read_run(run_id):
    with SessionLocal() as db:
        return db.get(SyntheticRun, run_id)


def fail_run(run_id, reason, *, position=None):
    run = SyntheticRun
    conditions = [run.phase.in_(ACTIVE_PHASES)]
    if position is not None:
        conditions.append(run.completed_count + run.failed_count == position)
    else:
        conditions.append(run.phase.in_(("queued", "selecting_personas")))
    update_run(run_id, *conditions, phase="failed", reason=reason)


def run_position(run):
    return run.completed_count + run.failed_count


def select_for_run(run, settings, ollama):
    candidates = select_personas(Path(settings.SYNTHETIC_PERSONA_INDEX), run.audience, run.requested_count, run.id)
    if candidates:
        ollama.verify_model()
        update_run(
            run.id, SyntheticRun.phase == "selecting_personas",
            candidates=candidates, phase="generating_responses",
        )
    else:
        update_run(
            run.id, SyntheticRun.phase == "selecting_personas", candidates=[], phase="shortfall",
            reason="No eligible personas matched the target audience.",
        )


def save_outcome(run, persona_id, answers, error):
    """Advance the cursor and store the complete interview in the same transaction."""
    position = run_position(run)
    failed = run.failed_count + int(error is not None)
    completed = run.completed_count + int(error is None)
    phase = "generating_responses"
    reason = None
    if completed == run.requested_count:
        phase = "completed"
    elif position + 1 == len(run.candidates):
        phase = "shortfall"
        reasons = []
        if len(run.candidates) < run.requested_count:
            reasons.append(f"Only {len(run.candidates)} eligible personas were available.")
        if failed:
            reasons.append(f"{failed} persona(s) could not complete the survey. {error or run.last_failure}")
        reason = " ".join(reasons)
    with SessionLocal.begin() as db:
        updated = db.execute(update(SyntheticRun).where(
            SyntheticRun.id == run.id,
            SyntheticRun.phase == "generating_responses",
            SyntheticRun.completed_count == run.completed_count,
            SyntheticRun.failed_count == run.failed_count,
        ).values(
            completed_count=completed, failed_count=failed, phase=phase, reason=reason,
            last_failure=error or run.last_failure,
        ))
        if updated.rowcount and answers is not None:
            db.add(SyntheticResponse(run_id=run.id, persona_id=persona_id, position=position, answers=answers))


def process_step(run_id, position, settings, ollama):
    update_run(run_id, SyntheticRun.phase == "queued", phase="selecting_personas")
    run = read_run(run_id)
    if not run or run.phase not in ACTIVE_PHASES:
        return None
    if run.phase == "selecting_personas":
        select_for_run(run, settings, ollama)
    elif position == run_position(run):
        persona = run.candidates[position]
        try:
            answers = generate_interview(run.snapshot, persona["description"], ollama.answer)
        except RespondentError as exc:
            save_outcome(run, persona["id"], None, str(exc))
        else:
            save_outcome(run, persona["id"], answers, None)
    run = read_run(run_id)
    return run_position(run) if run and run.phase == "generating_responses" else None


@celery_app.task(bind=True, ignore_result=True, time_limit=0, soft_time_limit=0, max_retries=5)
def generate_synthetic(self, run_id, position=None):
    settings = get_settings()
    try:
        with Redis.from_url(settings.REDIS_URL, socket_timeout=5) as redis, httpx.Client(
            base_url=settings.SYNTHETIC_OLLAMA_URL, timeout=settings.SYNTHETIC_REQUEST_TIMEOUT, trust_env=False,
        ) as http:
            slot = partial(
                inference_slot, redis, settings.SYNTHETIC_GENERATION_CONCURRENCY, settings.SYNTHETIC_REQUEST_TIMEOUT,
            )
            next_position = process_step(run_id, position, settings, Ollama(http, settings.SYNTHETIC_MODEL, slot))
        if next_position is not None:
            generate_synthetic.apply_async(args=[run_id, next_position], retry=False)
    except (RunError, PersonaIndexError) as exc:
        fail_run(run_id, str(exc), position=position)
    except Exception as exc:
        logger.exception("Synthetic run %s could not advance", run_id)
        if self.request.retries >= self.max_retries:
            run = read_run(run_id)
            if run and run.phase in ACTIVE_PHASES:
                fail_run(
                    run_id, "The worker could not continue this run after retries.",
                    position=run_position(run) if run.phase == "generating_responses" else None,
                )
        else:
            raise self.retry(exc=exc, countdown=min(60, 2 ** self.request.retries))
