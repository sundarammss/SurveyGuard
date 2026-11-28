from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, FraudScore, Response, Survey
from app.schemas import FraudScoreResponse, FraudUpdateRequest
from app.auth import require_role
from app.workspace_access import require_survey, survey_ids

router = APIRouter(prefix="/api/fraud", tags=["Fraud Detection"])


from app.services.fraud_detection.tasks import retrain_fraud_model


@router.post("/score/{survey_id}")
def trigger_fraud_scoring(
    survey_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Trigger fraud scoring for all responses in a survey (admin only)."""
    require_survey(db, survey_id, admin)
    try:
        retrain_fraud_model.delay(survey_id)
        return {"message": f"Fraud model retraining task queued for survey {survey_id}"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Fraud scoring failed: {str(e)}")


@router.post("/retrain")
def retrain_model_endpoint(
    survey_id: int = Query(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Manually trigger Celery retraining for a survey in the workspace."""
    require_survey(db, survey_id, admin)
    try:
        task = retrain_fraud_model.delay(survey_id)
        return {"message": "Retraining task queued", "task_id": task.id, "survey_id": survey_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to queue retrain task: {str(e)}")


@router.get("/scores", response_model=list[FraudScoreResponse])
def list_fraud_scores(
    survey_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    min_score: Optional[float] = Query(None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """List fraud scores with optional filters."""
    query = (
        db.query(FraudScore, User.name, Survey.title)
        .join(Response, FraudScore.response_id == Response.id)
        .outerjoin(User, Response.enumerator_id == User.id)
        .join(Survey, Response.survey_id == Survey.id)
        .filter(Survey.workspace_id == admin.workspace_id)
    )
    if survey_id:
        query = query.filter(Response.survey_id == survey_id)
    if status_filter:
        query = query.filter(FraudScore.status == status_filter)
    if min_score is not None:
        query = query.filter(FraudScore.score >= min_score)

    rows = query.all()
    result = []
    for fs, enumerator_name, survey_title in rows:
        item = FraudScoreResponse.model_validate(fs)
        item.enumerator_name = enumerator_name
        item.survey_title = survey_title
        result.append(item)
    return result


@router.get("/scores/{score_id}", response_model=FraudScoreResponse)
def get_fraud_score(
    score_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Get a single fraud score detail."""
    row = (
        db.query(FraudScore, User.name, Survey.title)
        .join(Response, FraudScore.response_id == Response.id)
        .outerjoin(User, Response.enumerator_id == User.id)
        .join(Survey, Response.survey_id == Survey.id)
        .filter(Survey.workspace_id == admin.workspace_id)
        .filter(FraudScore.id == score_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Fraud score not found")
    fs, enumerator_name, survey_title = row
    result = FraudScoreResponse.model_validate(fs)
    result.enumerator_name = enumerator_name
    result.survey_title = survey_title
    return result


@router.patch("/scores/{score_id}", response_model=FraudScoreResponse)
def update_fraud_status(
    score_id: int,
    body: FraudUpdateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Update fraud score status (admin only)."""
    valid_statuses = ["pending", "reviewed", "confirmed_fraud", "dismissed"]
    if body.status not in valid_statuses:
        raise HTTPException(status_code=400, detail=f"Invalid status. Must be one of: {valid_statuses}")
    fs = db.query(FraudScore).join(Response, Response.id == FraudScore.response_id).filter(
        FraudScore.id == score_id, Response.survey_id.in_(survey_ids(admin)),
    ).first()
    if not fs:
        raise HTTPException(status_code=404, detail="Fraud score not found")
    fs.status = body.status
    db.commit()
    db.refresh(fs)
    # Re-query with joins for full response
    row = (
        db.query(FraudScore, User.name, Survey.title)
        .join(Response, FraudScore.response_id == Response.id)
        .outerjoin(User, Response.enumerator_id == User.id)
        .join(Survey, Response.survey_id == Survey.id)
        .filter(Survey.workspace_id == admin.workspace_id)
        .filter(FraudScore.id == score_id)
        .first()
    )
    fs, enumerator_name, survey_title = row
    result = FraudScoreResponse.model_validate(fs)
    result.enumerator_name = enumerator_name
    result.survey_title = survey_title
    return result


@router.get("/summary")
def fraud_summary(
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Aggregated fraud data for charts — per-enumerator score distribution."""
    rows = (
        db.query(User.name, FraudScore.score)
        .join(Response, FraudScore.response_id == Response.id)
        .join(User, Response.enumerator_id == User.id)
        .filter(Response.survey_id.in_(survey_ids(admin)))
        .all()
    )
    distribution: dict[str, list[float]] = {}
    for name, score in rows:
        distribution.setdefault(name, []).append(score)
    return [
        {"enumerator_name": name, "scores": scores}
        for name, scores in distribution.items()
    ]
