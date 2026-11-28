from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from hashlib import sha256
from app.models import SubmissionReceipt
from app.submission_identity import survey_fingerprint

from app.workspace_access import require_survey, survey_ids
from app.database import get_db
from app.models import User, Survey, Response, Answer, Question, SurveyCollector
from app.schemas import (
    PublicResponseSubmission, ResponseSubmission, ResponseResponse, ResponseDetail, AnswerResponse,
)
from app.auth import get_current_user, require_role

router = APIRouter(prefix="/api", tags=["Responses"])


import json
from app.services.fraud_detection.tasks import score_new_response
from app.services.analytics.service import add_outbox_row


def validate_submission_questions(
    db: Session, survey_id: int, body: ResponseSubmission | PublicResponseSubmission,
) -> None:
    answer_ids = [answer.question_id for answer in body.answers]
    if len(answer_ids) != len(set(answer_ids)):
        raise HTTPException(status_code=422, detail="Each question may have only one answer")
    submitted_ids = set(answer_ids) | {timing.question_id for timing in body.question_timings or []}
    if not submitted_ids:
        return
    valid_ids = {question_id for (question_id,) in db.query(Question.id).filter(
        Question.survey_id == survey_id, Question.id.in_(submitted_ids),
    )}
    if submitted_ids != valid_ids:
        raise HTTPException(status_code=422, detail="Submission contains a question outside this survey")


@router.post("/surveys/{survey_id}/responses", response_model=ResponseResponse, status_code=status.HTTP_201_CREATED)
def submit_response(
    survey_id: int,
    body: ResponseSubmission,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Submit a survey response with answers and paradata."""
    survey = require_survey(db, survey_id, current_user)
    if body.collected_by is not None and body.collected_by != current_user.id:
        raise HTTPException(status_code=403, detail="Sign in as the enumerator who collected this interview")
    digest = sha256(body.model_dump_json().encode()).hexdigest()
    receipt_key = (current_user.id, str(body.submission_id))

    def replay(receipt):
        if receipt.survey_id != survey_id or receipt.payload_hash != digest:
            raise HTTPException(status_code=409, detail="Submission ID was already used with different contents")
        saved = db.get(Response, receipt.response_id)
        result = ResponseResponse.model_validate(saved)
        result.enumerator_name = current_user.name
        return result

    if body.submission_id:
        receipt = db.get(SubmissionReceipt, receipt_key)
        if receipt:
            return replay(receipt)
    if body.definition_fingerprint and body.definition_fingerprint != survey_fingerprint(survey):
        raise HTTPException(status_code=409, detail="Survey changed since this interview was prepared. Keep this interview and contact your administrator.")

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


    validate_submission_questions(db, survey_id, body)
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

    if body.submission_id:
        db.add(SubmissionReceipt(
            user_id=current_user.id, submission_id=str(body.submission_id),
            survey_id=survey_id, payload_hash=digest, response_id=response.id,
        ))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        receipt = db.get(SubmissionReceipt, receipt_key) if body.submission_id else None
        if receipt:
            return replay(receipt)
        raise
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
    require_survey(db, survey_id, admin)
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
    query = db.query(Response).filter(
        Response.id == response_id, Response.survey_id.in_(survey_ids(current_user)),
    )
    if current_user.role not in ("admin", "organization"):
        query = query.filter(Response.enumerator_id == current_user.id)
    response = query.first()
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
