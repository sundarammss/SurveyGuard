"""Workspace-scoped, audited review of original and anonymized rows."""
import json
from hashlib import sha256
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Response as HTTPResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.auth import require_role
from app.database import get_db
from app.models import (User, Response, UploadedDatasetRow, AnonymizedResponse,
    AnonymizationRun, AnonymizationReleaseApproval, RedactionReview, RedactionReviewEvent)
from app.workspace_access import scoped_runs
from app.services.anonymization.review import payload_hash, review_summary
from app.services.anonymization.policy import PrivacyPolicy

router = APIRouter(prefix='/api/anonymization-runs', tags=['Redaction review'])


def review_run(db, user, run_id):
    run = scoped_runs(db, user).filter(AnonymizationRun.id == run_id).with_for_update().first()
    if not run:
        raise HTTPException(404, 'Anonymization run not found')
    if run.status != 'completed':
        raise HTTPException(409, 'Review requires a completed run')
    return run


def review_revision(db, row):
    latest = db.query(RedactionReviewEvent.id).filter_by(row_id=row.id).order_by(RedactionReviewEvent.id.desc()).first()
    return sha256(f"{payload_hash(row)}:{latest[0] if latest else 0}".encode()).hexdigest()


def fields_for(payload, run):
    # Row-level masking must preserve the fields used for equivalence groups.
    # Reviewers can exclude a row when a grouping field is unsafe to release.
    if run.source_type == 'survey_response':
        return [f"answer:{answer['question_id']}" for answer in payload.get('answers', [])]
    if run.privacy_policy is not None:
        mapping = PrivacyPolicy.model_validate(run.privacy_policy).review_roles()
    else:
        mapping = json.loads(run.dataset_mapping_json or '{}')
    return [name for name in payload if mapping.get(name) in ('free_text', 'sensitive', 'ignore')]


@router.get('/{run_id}/review')
def list_review(run_id: int, response: HTTPResponse, page: int = Query(1, ge=1),
                db: Session = Depends(get_db), user: User = Depends(require_role('admin'))):
    run = review_run(db, user, run_id)
    response.headers['Cache-Control'] = 'no-store'
    query = db.query(AnonymizedResponse).filter_by(run_id=run_id)
    items = []
    for row in query.order_by(AnonymizedResponse.id).offset((page - 1) * 20).limit(20):
        original = None
        if run.source_type == 'uploaded_dataset':
            source = db.query(UploadedDatasetRow).filter_by(id=row.dataset_row_id, dataset_id=run.dataset_id).first()
            if source:
                original = source.raw_data
        else:
            source = db.query(Response).filter_by(id=row.original_response_id, survey_id=run.survey_id).first()
            if source:
                original = {'answers': [{'question_id': a.question_id, 'value': a.value} for a in source.answers],
                            'gps_lat': source.gps_lat, 'gps_lng': source.gps_lng}
        payload = json.loads(row.anonymized_payload)
        review = db.get(RedactionReview, row.id)
        digest = payload_hash(row)
        items.append({'id': row.id, 'original': original, 'processed': payload, 'hash': review_revision(db, row),
            'fields': fields_for(payload, run),
            'status': review.status if review and review.payload_hash == digest else 'unreviewed'})
    return {'items': items, 'total': query.count(), **review_summary(db, run_id)}


class ReviewAction(BaseModel):
    action: Literal['review', 'flag', 'mask', 'exclude']
    expected_hash: str = Field(pattern=r'^[0-9a-f]{64}$')
    reason: str = Field(min_length=1, max_length=1000)
    field: str | None = None


@router.post('/{run_id}/review/{row_id}')
def review_row(run_id: int, row_id: int, body: ReviewAction,
               db: Session = Depends(get_db), user: User = Depends(require_role('admin'))):
    run = review_run(db, user, run_id)
    row = db.query(AnonymizedResponse).filter_by(id=row_id, run_id=run.id).first()
    if not row:
        raise HTTPException(404, 'Row not found')
    before = payload_hash(row)
    if review_revision(db, row) != body.expected_hash:
        raise HTTPException(409, 'Row changed. Refresh before reviewing.')
    reason = body.reason.strip()
    if not reason:
        raise HTTPException(422, 'Provide a review note')
    status = {'review': 'reviewed', 'flag': 'flagged', 'exclude': 'excluded', 'mask': 'unreviewed'}[body.action]
    if body.action == 'mask':
        payload = json.loads(row.anonymized_payload)
        if body.field not in fields_for(payload, run):
            raise HTTPException(422, 'Choose a field from this row')
        if run.source_type == 'survey_response' and body.field.startswith('answer:'):
            question_id = int(body.field.split(':')[1])
            for answer in payload['answers']:
                if answer['question_id'] == question_id:
                    answer['value'] = '<REDACTED_BY_REVIEW>'
        else:
            payload[body.field] = '<REDACTED_BY_REVIEW>'
        row.anonymized_payload = json.dumps(payload, sort_keys=True)
    after = payload_hash(row)
    db.merge(RedactionReview(row_id=row.id, status=status, payload_hash=after, reviewed_by=user.id))
    db.add(RedactionReviewEvent(run_id=run.id, row_id=row.id, actor_id=user.id, action=body.action,
                               reason=reason, before_hash=before, after_hash=after))
    db.query(AnonymizationReleaseApproval).filter_by(run_id=run.id).delete()
    db.flush()
    revision = review_revision(db, row)
    db.commit()
    return {'status': status, 'hash': revision}
