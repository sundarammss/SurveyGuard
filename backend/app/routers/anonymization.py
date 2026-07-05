from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, Survey, AnonymizedRecord, Response
from app.schemas import AnonymizedRecordResponse
from app.auth import require_role, get_current_user
from app.services.anonymization_service import anonymize_responses

router = APIRouter(prefix="/api", tags=["Anonymization"])


@router.post("/surveys/{survey_id}/anonymize")
def anonymize_survey(
    survey_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Generate anonymized release of survey responses (admin only)."""
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    try:
        result = anonymize_responses(survey_id, db)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Anonymization failed: {str(e)}")


@router.get("/surveys/{survey_id}/anonymized", response_model=list[AnonymizedRecordResponse])
def get_anonymized_records(
    survey_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get anonymized records for a survey."""
    records = (
        db.query(AnonymizedRecord)
        .join(Response, AnonymizedRecord.response_id == Response.id)
        .filter(Response.survey_id == survey_id)
        .all()
    )
    return records


@router.get("/surveys/{survey_id}/raw")
def get_raw_responses(
    survey_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Get raw response data (admin, labeled restricted)."""
    responses = db.query(Response).filter(Response.survey_id == survey_id).all()
    return {
        "access_level": "restricted",
        "data": [
            {
                "response_id": r.id,
                "enumerator_id": r.enumerator_id,
                "submitted_at": r.submitted_at.isoformat() if r.submitted_at else None,
                "duration_seconds": r.duration_seconds,
                "gps_lat": r.gps_lat,
                "gps_lng": r.gps_lng,
                "answers": [
                    {
                        "question_id": a.question_id,
                        "value": a.value,
                        "answer_duration_seconds": a.answer_duration_seconds,
                    }
                    for a in r.answers
                ],
            }
            for r in responses
        ],
    }


@router.get("/surveys/{survey_id}/anonymize/diff")
def anonymize_diff(
    survey_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Before/after comparison for anonymization."""
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    try:
        result = anonymize_responses(survey_id, db)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Anonymization diff failed: {str(e)}")
