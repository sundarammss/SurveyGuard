from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, Survey, Response, Answer, Question, FraudScore, AnonymizedRecord
from app.schemas import DashboardStats
from app.auth import get_current_user, require_role

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/dashboard", response_model=DashboardStats)
def dashboard(db: Session = Depends(get_db), admin: User = Depends(require_role("admin"))):
    """Summary statistics for the dashboard."""
    active_surveys = db.query(func.count(Survey.id)).filter(Survey.is_active == True).scalar() or 0
    total_responses = db.query(func.count(Response.id)).scalar() or 0
    pending_fraud = (
        db.query(func.count(FraudScore.id))
        .filter(FraudScore.status == "pending")
        .scalar() or 0
    )
    last_anon = db.query(func.max(AnonymizedRecord.id)).scalar()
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


@router.get("/responses-over-time")
def responses_over_time(
    survey_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Time series of response counts per date."""
    query = db.query(
        func.date(Response.submitted_at).label("date"),
        func.count(Response.id).label("count"),
    )
    if survey_id:
        query = query.filter(Response.survey_id == survey_id)
    rows = query.group_by(func.date(Response.submitted_at)).order_by(func.date(Response.submitted_at)).all()
    return [{"date": str(row.date), "count": row.count} for row in rows]


@router.get("/answer-distribution")
def answer_distribution(
    survey_id: int = Query(...),
    question_id: int = Query(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Distribution of answer values for a question."""
    rows = (
        db.query(Answer.value, func.count(Answer.id).label("count"))
        .join(Response, Answer.response_id == Response.id)
        .filter(Response.survey_id == survey_id, Answer.question_id == question_id)
        .group_by(Answer.value)
        .all()
    )
    return [{"value": row.value, "count": row.count} for row in rows]


@router.get("/fraud-distribution")
def fraud_distribution(
    survey_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Per-enumerator fraud score distribution."""
    query = (
        db.query(User.name, FraudScore.score)
        .join(Response, FraudScore.response_id == Response.id)
        .join(User, Response.enumerator_id == User.id)
    )
    if survey_id:
        query = query.filter(Response.survey_id == survey_id)
    rows = query.all()
    distribution: dict[str, list[float]] = {}
    for name, score in rows:
        distribution.setdefault(name, []).append(score)
    return [
        {"enumerator_name": name, "scores": scores}
        for name, scores in distribution.items()
    ]
