from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, Survey, Response, Answer, Question, SurveyCollector
from app.schemas import (
    ResponseSubmission, ResponseResponse, ResponseDetail, AnswerResponse,
)
from app.auth import get_current_user, require_role

router = APIRouter(prefix="/api", tags=["Responses"])


import json
from app.services.fraud_detection.tasks import score_new_response
from app.services.analytics.service import add_outbox_row


@router.post("/surveys/{survey_id}/responses", response_model=ResponseResponse, status_code=status.HTTP_201_CREATED)
def submit_response(
    survey_id: int,
    body: ResponseSubmission,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Submit a survey response with answers and paradata."""
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    if not survey.is_active:
        raise HTTPException(status_code=400, detail="Survey is not active")

    collector = (
        db.query(SurveyCollector)
        .filter(
            SurveyCollector.survey_id == survey_id,
            SurveyCollector.collector_type == "enumerator_app",
        )
        .first()
    )
    if collector and collector.status != "active":
        raise HTTPException(
            status_code=410,
            detail="Enumerator collection channel is closed for this survey",
        )

    if current_user.role == "enumerator":
        if not body.gps_available or body.gps_lat is None or body.gps_lng is None:
            raise HTTPException(
                status_code=400,
                detail="GPS location is required for field enumerator survey submissions",
            )


    timings_json = json.dumps([t.model_dump() for t in body.question_timings]) if body.question_timings else None

    response = Response(
        survey_id=survey_id,
        enumerator_id=current_user.id,
        collector_id=collector.id if collector else None,
        duration_seconds=body.duration_seconds,
        gps_lat=body.gps_lat,
        gps_lng=body.gps_lng,
        gps_start_lat=body.gps_start_lat,
        gps_start_lng=body.gps_start_lng,
        gps_end_lat=body.gps_end_lat,
        gps_end_lng=body.gps_end_lng,
        gps_available=body.gps_available if body.gps_available is not None else False,
        total_duration_ms=body.total_duration_ms,
        question_timings_json=timings_json,
    )

    db.add(response)
    db.flush()

    for ans in body.answers:
        answer = Answer(
            response_id=response.id,
            question_id=ans.question_id,
            value=ans.value,
            answer_duration_seconds=ans.answer_duration_seconds,
        )
        db.add(answer)

    # Transactional outbox: the analytics queue row is committed atomically
    # with the submission itself (NOT a dual write — the Parquet export is a
    # separate, retryable background step driven by this row).
    add_outbox_row(db, response.id, survey_id)

    db.commit()
    db.refresh(response)

    # Asynchronous background fraud scoring
    try:
        score_new_response.delay(response.id)
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("Failed to queue score_new_response task: %s", exc)

    # Asynchronous outbox export (bounded batch). Failure to enqueue is
    # non-fatal: rows stay pending and any later export run picks them up.
    try:
        from app.services.analytics.tasks import export_analytics_batch
        export_analytics_batch.delay()
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("Failed to queue export_analytics_batch task: %s", exc)

    return ResponseResponse(
        id=response.id,
        survey_id=response.survey_id,
        enumerator_id=response.enumerator_id,
        submitted_at=response.submitted_at,
        duration_seconds=response.duration_seconds,
        gps_lat=response.gps_lat,
        gps_lng=response.gps_lng,
        enumerator_name=current_user.name,
    )


@router.get("/surveys/{survey_id}/responses", response_model=list[ResponseResponse])
def list_responses(
    survey_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """List all responses for a survey (admin only).

    Uses LEFT JOIN so public-link responses (enumerator_id=NULL) are included.
    """
    from sqlalchemy import outerjoin
    rows = (
        db.query(Response, User.name)
        .outerjoin(User, Response.enumerator_id == User.id)
        .filter(Response.survey_id == survey_id)
        .all()
    )
    result = []
    for resp, enumerator_name in rows:
        r = ResponseResponse.model_validate(resp)
        r.enumerator_name = enumerator_name  # None for public responses
        result.append(r)
    return result


@router.get("/responses/{response_id}", response_model=ResponseDetail)
def get_response_detail(
    response_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get response detail with answers and question text."""
    response = db.query(Response).filter(Response.id == response_id).first()
    if not response:
        raise HTTPException(status_code=404, detail="Response not found")

    enumerator = None
    if response.enumerator_id is not None:
        enumerator = db.query(User).filter(User.id == response.enumerator_id).first()

    answers = []
    for ans in response.answers:
        question = db.query(Question).filter(Question.id == ans.question_id).first()
        answers.append(AnswerResponse(
            id=ans.id,
            response_id=ans.response_id,
            question_id=ans.question_id,
            value=ans.value,
            answer_duration_seconds=ans.answer_duration_seconds,
            question_text=question.text if question else None,
        ))

    return ResponseDetail(
        id=response.id,
        survey_id=response.survey_id,
        enumerator_id=response.enumerator_id,
        submitted_at=response.submitted_at,
        duration_seconds=response.duration_seconds,
        gps_lat=response.gps_lat,
        gps_lng=response.gps_lng,
        enumerator_name=enumerator.name if enumerator else None,
        answers=answers,
    )
