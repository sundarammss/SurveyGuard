from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, Survey, Response, Question, FraudScore, AnonymizedRecord, AnalyticsOutbox
from app.schemas import DashboardStats
from app.auth import require_role
from app.workspace_access import require_survey, survey_ids
from app.services.analytics import queries as pq_queries
from app.services.analytics.queries import AnalyticsDataUnavailable

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/dashboard", response_model=DashboardStats)
def dashboard(db: Session = Depends(get_db), admin: User = Depends(require_role("admin"))):
    """Summary statistics for the dashboard."""
    visible_surveys = survey_ids(admin)
    active_surveys = db.query(func.count(Survey.id)).filter(
        Survey.id.in_(visible_surveys), Survey.is_active.is_(True),
    ).scalar() or 0
    total_responses = db.query(func.count(Response.id)).filter(
        Response.survey_id.in_(visible_surveys),
    ).scalar() or 0
    pending_fraud = (
        db.query(func.count(FraudScore.id))
        .join(Response, Response.id == FraudScore.response_id)
        .filter(FraudScore.status == "pending", Response.survey_id.in_(visible_surveys))
        .scalar() or 0
    )
    last_anon = db.query(func.max(AnonymizedRecord.id)).join(
        Response, Response.id == AnonymizedRecord.response_id,
    ).filter(Response.survey_id.in_(visible_surveys)).scalar()
    last_anonymized_run = None
    if last_anon:
        record = db.query(AnonymizedRecord).filter(AnonymizedRecord.id == last_anon).first()
        if record and record.response:
            last_anonymized_run = record.response.submitted_at.isoformat() if record.response.submitted_at else None

    return DashboardStats(
        active_surveys=active_surveys,
        total_responses=total_responses,
        pending_fraud_reviews=pending_fraud,
        last_anonymized_run=last_anonymized_run,
    )


# ---------------------------------------------------------------------------
# Parquet/DuckDB analytical endpoints (aggregates only, admin-only)
# ---------------------------------------------------------------------------

PARQUET_PREFIX = "/parquet"


def _question_text(db: Session, survey_id: int, question_id: int) -> str:
    q = (
        db.query(Question)
        .filter(Question.id == question_id, Question.survey_id == survey_id)
        .first()
    )
    return q.text if q else ""


def _outbox_status(db: Session, survey_id: int) -> dict:
    rows = (
        db.query(AnalyticsOutbox.status, func.count(AnalyticsOutbox.id))
        .filter(AnalyticsOutbox.survey_id == survey_id)
        .group_by(AnalyticsOutbox.status)
        .all()
    )
    return {status: count for status, count in rows}


@router.post(f"{PARQUET_PREFIX}/export")
def parquet_export(
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Run one bounded outbox-export batch now (no Celery round-trip needed).

    Also usable as an admin fallback when Redis/Celery workers are down:
    rows stay pending and are processed here synchronously.
    """
    from app.services.analytics.service import process_pending_outbox

    try:
        summary = process_pending_outbox(db=None, survey_scope=survey_ids(admin))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Export failed: {exc}")
    return summary


@router.get(f"{PARQUET_PREFIX}/status/{{survey_id}}")
def parquet_status(
    survey_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Export ingestion status for a survey + data availability."""
    require_survey(db, survey_id, admin)
    status_counts = _outbox_status(db, survey_id)
    has_data = pq_queries.has_published_data(survey_id)
    return {
        "survey_id": survey_id,
        "outbox": status_counts,
        "analytics_available": bool(has_data),
        "available_surveys": pq_queries.survey_ids_with_data(),
    }


@router.get(f"{PARQUET_PREFIX}/summary/{{survey_id}}")
def parquet_summary(
    survey_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Submission counts and answer-row totals from the published data."""
    require_survey(db, survey_id, admin)
    try:
        return pq_queries.submission_summary(survey_id)
    except AnalyticsDataUnavailable as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get(f"{PARQUET_PREFIX}/answer-distribution/{{survey_id}}/{{question_id}}")
def parquet_answer_distribution(
    survey_id: int,
    question_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Response counts grouped by answer category for one question."""
    require_survey(db, survey_id, admin)
    try:
        result = pq_queries.answer_distribution(survey_id, question_id)
    except AnalyticsDataUnavailable as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    result["question_text"] = _question_text(db, survey_id, question_id)
    return result


@router.get(f"{PARQUET_PREFIX}/numeric-summary/{{survey_id}}/{{question_id}}")
def parquet_numeric_summary(
    survey_id: int,
    question_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Numerical summaries (mean/percentiles/…) for a numeric question."""
    require_survey(db, survey_id, admin)
    try:
        result = pq_queries.numeric_summary(survey_id, question_id)
    except AnalyticsDataUnavailable as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    result["question_text"] = _question_text(db, survey_id, question_id)
    return result


@router.get(f"{PARQUET_PREFIX}/trend/{{survey_id}}")
def parquet_trend(
    survey_id: int,
    days: int = Query(30, ge=1, le=pq_queries.MAX_TREND_POINTS),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Per-day submission-count trend from the published data."""
    require_survey(db, survey_id, admin)
    try:
        return pq_queries.response_trend(survey_id, limit_days=days)
    except AnalyticsDataUnavailable as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get(f"{PARQUET_PREFIX}/missing/{{survey_id}}")
def parquet_missing(
    survey_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Non-response analysis: respondents who did not answer each question.

    Note: counts branch-skipped questions as missing (documented policy).
    """
    require_survey(db, survey_id, admin)
    try:
        result = pq_queries.missing_response_analysis(survey_id)
    except AnalyticsDataUnavailable as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    total = result.get("total_responses", 0)
    for q in result["questions"]:
        q["missing_responses"] = max(0, total - q["answered_responses"])
        q["question_text"] = _question_text(db, survey_id, q["question_id"])
    return result


@router.get(f"{PARQUET_PREFIX}/completion/{{survey_id}}")
def parquet_completion(
    survey_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Submission-level completion stats (fully completed / partial / none)."""
    require_survey(db, survey_id, admin)
    try:
        return pq_queries.completion_overview(survey_id)
    except AnalyticsDataUnavailable as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get(f"{PARQUET_PREFIX}/cross-tab/{{survey_id}}")
def parquet_cross_tab(
    survey_id: int,
    row_question_id: int = Query(...),
    col_question_id: int = Query(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Cross-tabulation of two categorical questions for one survey.

    Multi-select questions are exploded per ticked option; numeric, date and
    free-text answers are excluded from both axes.
    """
    if row_question_id == col_question_id:
        raise HTTPException(status_code=400, detail="Choose two different questions")
    require_survey(db, survey_id, admin)
    found = (
        db.query(Question.id)
        .filter(
            Question.id.in_({row_question_id, col_question_id}),
            Question.survey_id == survey_id,
        )
        .all()
    )
    if len(found) != 2:
        raise HTTPException(
            status_code=404,
            detail="One or both questions do not belong to this survey",
        )
    try:
        result = pq_queries.cross_tabulation(survey_id, row_question_id, col_question_id)
    except AnalyticsDataUnavailable as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    result["row_question_text"] = _question_text(db, survey_id, row_question_id)
    result["col_question_text"] = _question_text(db, survey_id, col_question_id)
    return result
