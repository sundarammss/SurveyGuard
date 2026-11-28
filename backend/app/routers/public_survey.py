"""
routers/public_survey.py — Unauthenticated public survey endpoints.

⚠️  SECURITY GAP (deferred by project decision):
    These endpoints have NO rate limiting, NO CAPTCHA, and NO bot detection.
    Before going near real traffic, rate limiting and/or CAPTCHA MUST be added.
    The public token provides obscurity only — it is NOT an access-control mechanism.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Survey, Question, BranchRule, SurveyCollector,
    Response, Answer,
)
from app.schemas import (
    PublicSurveyOut, QuestionResponse, BranchRuleResponse,
    PublicResponseSubmission, ResponseResponse,
)
from app.routers.responses import validate_submission_questions

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/public", tags=["Public Survey"])


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _get_active_collector(token: str, db: Session, *, lock: bool = False) -> SurveyCollector:
    """Fetch collector by token and validate it is open for submissions.

    Raises distinct HTTPExceptions per failure mode so the frontend can show
    appropriate messages rather than a generic 404.
    """
    query = (
        db.query(SurveyCollector)
        .filter(SurveyCollector.public_token == token, SurveyCollector.collector_type == "public_link")
    )
    collector = (query.with_for_update() if lock else query).first()
    if not collector:
        raise HTTPException(
            status_code=404,
            detail={"code": "not_found", "message": "Survey not found"},
        )

    if collector.status != "active":
        raise HTTPException(
            status_code=410,
            detail={"code": "closed", "message": "This survey is no longer accepting responses"},
        )

    if collector.expires_at is not None:
        now = datetime.now(timezone.utc)
        expires = collector.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if now > expires:
            raise HTTPException(
                status_code=410,
                detail={"code": "expired", "message": "This survey link has expired"},
            )

    if collector.response_limit is not None:
        count = (
            db.query(func.count(Response.id))
            .filter(Response.collector_id == collector.id)
            .scalar()
            or 0
        )
        if count >= collector.response_limit:
            raise HTTPException(
                status_code=410,
                detail={"code": "limit_reached", "message": "This survey has reached its response limit"},
            )

    return collector


# ─── GET /public/surveys/{public_token} ───────────────────────────────────────

@router.get("/surveys/{public_token}", response_model=PublicSurveyOut)
def get_public_survey(
    public_token: str,
    db: Session = Depends(get_db),
):
    """Return survey structure for an unauthenticated public respondent.

    No authentication required.  Validates collector state before returning.
    Returns the same question/branch-rule shape consumed by the existing
    XState survey runner — no duplication of serialization logic.
    """
    collector = _get_active_collector(public_token, db)
    survey = db.query(Survey).filter(Survey.id == collector.survey_id).first()
    if not survey:
        raise HTTPException(
            status_code=404,
            detail={"code": "not_found", "message": "Survey not found"},
        )

    questions = (
        db.query(Question)
        .filter(Question.survey_id == survey.id)
        .order_by(Question.order)
        .all()
    )
    branch_rules = (
        db.query(BranchRule)
        .filter(BranchRule.survey_id == survey.id)
        .all()
    )

    return PublicSurveyOut(
        id=survey.id,
        title=survey.title,
        description=survey.description,
        questions=[
            QuestionResponse(
                id=q.id,
                survey_id=q.survey_id,
                text=q.text,
                type=q.type,
                options_json=q.options_json,
                order=q.order,
                ai_generated=q.ai_generated,
                validation_status=q.validation_status,
            )
            for q in questions
        ],
        branch_rules=[
            BranchRuleResponse(
                id=r.id,
                survey_id=r.survey_id,
                from_question_id=r.from_question_id,
                condition_json=r.condition_json,
                to_question_id=r.to_question_id,
            )
            for r in branch_rules
        ],
    )


# ─── POST /public/surveys/{public_token}/responses ────────────────────────────

@router.post(
    "/surveys/{public_token}/responses",
    status_code=status.HTTP_201_CREATED,
)
def submit_public_response(
    public_token: str,
    body: PublicResponseSubmission,
    db: Session = Depends(get_db),
):
    """Accept an unauthenticated public survey submission.

    Re-validates collector state on submission (a collector may close between
    page-load and submission — never trust client-side state).

    enumerator_id is set to None.  GPS fields are optional.
    Dispatches the same score_new_response Celery task as the enumerator flow.

    ⚠️  No rate limiting or CAPTCHA — see module docstring.
    """
    # Serialize the response limit check and write for each collector.
    collector = _get_active_collector(public_token, db, lock=True)

    survey = db.query(Survey).filter(Survey.id == collector.survey_id).first()
    if not survey:
        raise HTTPException(
            status_code=404,
            detail={"code": "not_found", "message": "Survey not found"},
        )

    validate_submission_questions(db, survey.id, body)
    timings_json: Optional[str] = None
    if body.question_timings:
        timings_json = json.dumps([t.model_dump() for t in body.question_timings])

    response = Response(
        survey_id=survey.id,
        enumerator_id=None,           # public respondent — no enumerator
        collector_id=collector.id,
        respondent_session_id=body.respondent_session_id,
        duration_seconds=body.duration_seconds,
        gps_lat=body.gps_lat,
        gps_lng=body.gps_lng,
        gps_start_lat=None,
        gps_start_lng=None,
        gps_end_lat=None,
        gps_end_lng=None,
        gps_available=bool(body.gps_available),
        total_duration_ms=body.total_duration_ms,
        question_timings_json=timings_json,
    )
    db.add(response)
    db.flush()

    for ans in body.answers:
        db.add(Answer(
            response_id=response.id,
            question_id=ans.question_id,
            value=ans.value,
            answer_duration_seconds=ans.answer_duration_seconds,
        ))

    # Transactional outbox row for the analytics pipeline, committed
    # atomically with the submission (see responses.py for rationale).
    from app.services.analytics.service import add_outbox_row
    add_outbox_row(db, response.id, survey.id)

    db.commit()
    db.refresh(response)

    # Dispatch the same fraud-scoring task as the enumerator flow.
    # Features gracefully handle enumerator_id=None (see features.py).
    try:
        from app.services.fraud_detection.tasks import score_new_response
        score_new_response.delay(response.id)
    except Exception as exc:
        logger.warning("Failed to queue fraud scoring for public response %d: %s", response.id, exc)

    # Asynchronous outbox export (bounded batch); non-fatal on failure.
    try:
        from app.services.analytics.tasks import export_analytics_batch
        export_analytics_batch.delay()
    except Exception as exc:
        logger.warning("Failed to queue analytics export for response %d: %s", response.id, exc)

    return {"id": response.id, "submitted_at": response.submitted_at.isoformat()}
