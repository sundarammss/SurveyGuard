"""Database scopes for authenticated workspace resources."""
from fastapi import HTTPException
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models import AnonymizationRun, Survey, UploadedDataset, User


def survey_ids(user: User):
    return select(Survey.id).where(Survey.workspace_id == user.workspace_id)


def dataset_ids(user: User):
    return select(UploadedDataset.id).where(UploadedDataset.workspace_id == user.workspace_id)


def require_survey(db: Session, survey_id: int, user: User) -> Survey:
    survey = db.query(Survey).filter(Survey.id == survey_id, Survey.workspace_id == user.workspace_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    return survey


def require_dataset(db: Session, dataset_id: int, user: User, *, lock: bool = False) -> UploadedDataset:
    query = db.query(UploadedDataset).filter(
        UploadedDataset.id == dataset_id, UploadedDataset.workspace_id == user.workspace_id,
    )
    dataset = (query.with_for_update() if lock else query).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return dataset


def scoped_runs(db: Session, user: User):
    return db.query(AnonymizationRun).filter(or_(
        and_(AnonymizationRun.source_type == "survey_response",
             AnonymizationRun.dataset_id.is_(None),
             AnonymizationRun.survey_id.in_(survey_ids(user))),
        and_(AnonymizationRun.source_type == "uploaded_dataset",
             AnonymizationRun.survey_id.is_(None),
             AnonymizationRun.dataset_id.in_(dataset_ids(user))),
    ))
