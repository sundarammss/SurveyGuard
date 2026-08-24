"""
routers/collectors.py — Collector CRUD endpoints (admin-only).

A SurveyCollector represents a distribution channel for a survey:
  - 'enumerator_app': the existing authenticated enumerator flow (created by migration backfill)
  - 'public_link':    an unauthenticated shareable URL (created by admins via this API)
"""
from __future__ import annotations

import secrets
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import require_role
from app.database import get_db
from app.models import Survey, SurveyCollector, Response, User
from app.schemas import CollectorCreate, CollectorOut, CollectorUpdate

router = APIRouter(prefix="/api", tags=["Collectors"])

_BASE_PUBLIC_URL = "http://localhost:5173"  # overridden by FRONTEND_URL env var if set


def _public_url(request: Request, token: str) -> str:
    """Build the shareable public survey URL."""
    import os
    base = os.environ.get("FRONTEND_URL", _BASE_PUBLIC_URL)
    return f"{base}/public/survey/{token}"


def _collector_out(collector: SurveyCollector, db: Session, request: Request) -> CollectorOut:
    """Build a CollectorOut response including the live response count."""
    count = (
        db.query(func.count(Response.id))
        .filter(Response.collector_id == collector.id)
        .scalar()
        or 0
    )
    url = None
    if collector.collector_type == "public_link" and collector.public_token:
        url = _public_url(request, collector.public_token)

    return CollectorOut(
        id=collector.id,
        survey_id=collector.survey_id,
        collector_type=collector.collector_type,
        status=collector.status,
        public_token=collector.public_token,
        response_limit=collector.response_limit,
        expires_at=collector.expires_at,
        created_at=collector.created_at,
        created_by=collector.created_by,
        response_count=count,
        shareable_url=url,
    )


# ─── Create ───────────────────────────────────────────────────────────────────

@router.post(
    "/surveys/{survey_id}/collectors",
    response_model=CollectorOut,
    status_code=status.HTTP_201_CREATED,
)
def create_collector(
    survey_id: int,
    body: CollectorCreate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Create a new collector for a survey (admin-only).

    For 'public_link' collectors a cryptographically random token is generated
    and the shareable URL is returned in the response.
    """
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")

    if body.collector_type not in ("enumerator_app", "public_link"):
        raise HTTPException(
            status_code=422,
            detail="collector_type must be 'enumerator_app' or 'public_link'",
        )

    token: Optional[str] = None
    if body.collector_type == "public_link":
        token = secrets.token_urlsafe(32)

    collector = SurveyCollector(
        survey_id=survey_id,
        collector_type=body.collector_type,
        status="active",
        public_token=token,
        response_limit=body.response_limit,
        expires_at=body.expires_at,
        created_at=datetime.now(timezone.utc),
        created_by=admin.id,
    )
    db.add(collector)
    db.commit()
    db.refresh(collector)
    return _collector_out(collector, db, request)


# ─── List ─────────────────────────────────────────────────────────────────────

@router.get("/surveys/{survey_id}/collectors", response_model=list[CollectorOut])
def list_collectors(
    survey_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """List all collectors for a survey with their live response counts (admin-only)."""
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")

    collectors = (
        db.query(SurveyCollector)
        .filter(SurveyCollector.survey_id == survey_id)
        .order_by(SurveyCollector.created_at)
        .all()
    )
    return [_collector_out(c, db, request) for c in collectors]


# ─── Update ───────────────────────────────────────────────────────────────────

@router.patch("/collectors/{collector_id}", response_model=CollectorOut)
def update_collector(
    collector_id: int,
    body: CollectorUpdate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Update collector status, response_limit, or expires_at (admin-only)."""
    collector = db.query(SurveyCollector).filter(SurveyCollector.id == collector_id).first()
    if not collector:
        raise HTTPException(status_code=404, detail="Collector not found")

    if body.status is not None:
        if body.status not in ("active", "closed"):
            raise HTTPException(status_code=422, detail="status must be 'active' or 'closed'")
        collector.status = body.status

    if body.response_limit is not None:
        collector.response_limit = body.response_limit

    if body.expires_at is not None:
        collector.expires_at = body.expires_at

    db.commit()
    db.refresh(collector)
    return _collector_out(collector, db, request)


# ─── Delete ───────────────────────────────────────────────────────────────────

@router.delete("/collectors/{collector_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_collector(
    collector_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Delete collector.

    If the collector has 0 responses attached it is hard-deleted.
    If it has responses it is soft-closed (status → 'closed') to preserve data integrity.
    """
    collector = db.query(SurveyCollector).filter(SurveyCollector.id == collector_id).first()
    if not collector:
        raise HTTPException(status_code=404, detail="Collector not found")

    response_count = (
        db.query(func.count(Response.id))
        .filter(Response.collector_id == collector_id)
        .scalar()
        or 0
    )

    if response_count == 0:
        db.delete(collector)
    else:
        collector.status = "closed"

    db.commit()
