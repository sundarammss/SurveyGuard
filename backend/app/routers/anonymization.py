"""
anonymization.py — FastAPI router for anonymization.

Contains two groups of endpoints:
1. Legacy synchronous endpoints (preserved for backward compat):
   - POST /surveys/{survey_id}/anonymize
   - GET  /surveys/{survey_id}/anonymized
   - GET  /surveys/{survey_id}/raw
   - GET  /surveys/{survey_id}/anonymize/diff

2. New Celery-based async pipeline endpoints:
   - POST /surveys/{survey_id}/anonymization-runs  → 202 Accepted
   - GET  /anonymization-runs/{run_id}             → run status (live Redis count)
   - GET  /anonymization-runs/{run_id}/results     → paginated anonymized rows
"""
from __future__ import annotations

import csv
import io
import json
import logging
from datetime import datetime, timezone
from typing import Literal, Optional

import redis
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, Response as FAResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth import require_role, get_current_user
from app.config import get_settings
from app.workspace_access import require_dataset, require_survey, scoped_runs
from app.database import get_db
from app.models import (
    AnonymizationRun,
    AnonymizationDownloadEvent,
    AnonymizationReleaseApproval,
    AnonymizedRecord,
    AnonymizedResponse,
    Response,
    Survey,
    User,
)
from app.schemas import AnonymizedRecordResponse
from app.services.anonymization_service import anonymize_responses
from app.services.anonymization.tasks import mark_run_failed, process_schema_run, start_anonymization_run
from app.services.anonymization.review import review_summary
from app.services.anonymization.release import release_candidate, validate_mapping_outputs
from app.services.anonymization.engine import validate_rows
from app.services.anonymization.policy import PrivacyPolicy

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Anonymization"])

settings = get_settings()


# ---------------------------------------------------------------------------
# Pydantic schemas for new endpoints
# ---------------------------------------------------------------------------

class AnonymizationRunRequest(BaseModel):
    k_threshold: int = 3
    l_diversity_threshold: Optional[int] = Field(default=None, ge=2)


class DatasetRunRequest(AnonymizationRunRequest):
    model_config = ConfigDict(extra="forbid")

    policy: PrivacyPolicy | None = None


class AnonymizationRunResponse(BaseModel):
    id: int
    survey_id: Optional[int] = None
    source_type: Optional[str] = "survey_response"
    dataset_id: Optional[int] = None
    status: str
    k_threshold: int
    l_diversity_threshold: Optional[int] = None
    progress_pct: float
    has_privacy_report: bool = False
    total_records: Optional[int] = None
    processed_records: int
    error_message: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class AnonymizedResponseItem(BaseModel):
    id: int
    run_id: int
    original_response_id: Optional[int] = None
    anonymized_payload: dict
    equivalence_class_key: str

    model_config = ConfigDict(from_attributes=True)


class AnonymizationResultsResponse(BaseModel):
    run_id: int
    total: int
    page: int
    page_size: int
    redaction_failed_count: int
    items: list[AnonymizedResponseItem]


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

_redis: redis.Redis | None = None

def _redis_client() -> redis.Redis:
    global _redis
    if _redis is None:
        _redis = redis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis


def _live_processed_count(run_id: int, db_fallback: int) -> int:
    """Read processed count from Redis; fall back to DB value if key missing."""
    try:
        r = _redis_client()
        val = r.get(f"anon_run:{run_id}:processed")
        return int(val) if val is not None else db_fallback
    except Exception:
        return db_fallback


# ---------------------------------------------------------------------------
# New Celery-based pipeline endpoints
# ---------------------------------------------------------------------------

@router.post(
    "/surveys/{survey_id}/anonymization-runs",
    status_code=202,
    response_model=AnonymizationRunResponse,
)
def create_anonymization_run(
    survey_id: int,
    body: AnonymizationRunRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> JSONResponse:
    """Kick off a new asynchronous anonymization run for a survey (admin only).

    Returns 202 Accepted immediately; poll GET /anonymization-runs/{run_id}
    for progress.
    """
    survey = require_survey(db, survey_id, admin)

    response_count = db.query(Response).filter(Response.survey_id == survey_id).count()
    if response_count == 0:
        raise HTTPException(
            status_code=422,
            detail="Survey has no responses — nothing to anonymize",
        )

    if body.k_threshold < 2:
        raise HTTPException(
            status_code=422,
            detail="k_threshold must be at least 2",
        )

    run = AnonymizationRun(
        survey_id=survey_id,
        status="queued",
        k_threshold=body.k_threshold,
        l_diversity_threshold=body.l_diversity_threshold,
        created_by=admin.id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    # Set Redis status key & active run set for tracking
    try:
        r = _redis_client()
        r.set(f"anon_run:{run.id}:status", "queued")
        r.sadd("anon_runs:active", run.id)
    except Exception as e:
        logger.warning(f"Redis set status key failed: {e}")

    # Dispatch Celery task (non-blocking) with fallback to sync execution
    try:
        start_anonymization_run.apply_async(
            args=[run.id],
            link_error=mark_run_failed.s(run_id=run.id),
        )
    except Exception as e:
        logger.warning(f"Celery task dispatch failed: {e}. Running task synchronously as fallback.")
        try:
            start_anonymization_run(run.id)
            db.refresh(run)
        except Exception as sync_err:
            logger.error(f"Synchronous execution failed: {sync_err}")

    return JSONResponse(
        status_code=202,
        content={
            "id": run.id,
            "survey_id": run.survey_id,
            "status": run.status,
            "k_threshold": run.k_threshold,
            "l_diversity_threshold": run.l_diversity_threshold,
            "progress_pct": run.progress_pct,
            "total_records": run.total_records,
            "processed_records": run.processed_records,
            "error_message": run.error_message,
        },
    )


@router.post(
    "/datasets/{dataset_id}/anonymization-runs",
    status_code=202,
    response_model=AnonymizationRunResponse,
)
def create_dataset_anonymization_run(
    dataset_id: int,
    body: DatasetRunRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> JSONResponse:
    """Kick off a new asynchronous anonymization run for an uploaded dataset (admin only)."""
    from app.models.dataset import DatasetColumnMapping

    dataset = require_dataset(db, dataset_id, admin, lock=True)
    if body.policy is not None:
        return _create_schema_run(db, dataset, admin, body)
    if "policy" in body.model_fields_set:
        raise HTTPException(422, "Provide a privacy policy object or omit the policy field for legacy runs")

    if dataset.status != "ready":
        raise HTTPException(
            status_code=400,
            detail=f"Dataset is in status '{dataset.status}' — must be 'ready' (column mapping completed) to anonymize",
        )

    mapping = dict(db.query(DatasetColumnMapping.column_name, DatasetColumnMapping.role).filter(
        DatasetColumnMapping.dataset_id == dataset_id,
    ).all())
    try:
        validate_mapping_outputs(mapping)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if "quasi_identifier" not in mapping.values():
        raise HTTPException(
            status_code=422,
            detail="Dataset must have at least one column mapped as 'quasi_identifier' for k-anonymity grouping",
        )
    if body.l_diversity_threshold is not None and "sensitive" not in mapping.values():
        raise HTTPException(status_code=422, detail="Map a sensitive column before enabling l-diversity")

    if body.k_threshold < 2:
        raise HTTPException(
            status_code=422,
            detail="k_threshold must be at least 2",
        )

    run = AnonymizationRun(
        survey_id=None,
        source_type="uploaded_dataset",
        dataset_id=dataset_id,
        dataset_mapping_json=json.dumps(mapping, sort_keys=True),
        status="queued",
        k_threshold=body.k_threshold,
        l_diversity_threshold=body.l_diversity_threshold,
        created_by=admin.id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    # Set Redis status key
    try:
        r = _redis_client()
        r.set(f"anon_run:{run.id}:status", "queued")
        r.sadd("anon_runs:active", run.id)
    except Exception as e:
        logger.warning(f"Redis set status key failed: {e}")

    # Dispatch Celery task
    try:
        start_anonymization_run.apply_async(
            args=[run.id],
            link_error=mark_run_failed.s(run_id=run.id),
        )
    except Exception as e:
        logger.warning(f"Celery task dispatch failed: {e}. Running task synchronously as fallback.")
        try:
            start_anonymization_run(run.id)
            db.refresh(run)
        except Exception as sync_err:
            logger.error(f"Synchronous execution failed: {sync_err}")

    return JSONResponse(
        status_code=202,
        content={
            "id": run.id,
            "survey_id": run.survey_id,
            "status": run.status,
            "k_threshold": run.k_threshold,
            "l_diversity_threshold": run.l_diversity_threshold,
            "progress_pct": run.progress_pct,
            "total_records": run.total_records,
            "processed_records": run.processed_records,
            "error_message": run.error_message,
        },
    )


def _create_schema_run(db, dataset, admin, body: DatasetRunRequest) -> JSONResponse:
    if dataset.status == "purged":
        raise HTTPException(409, "Raw rows have been purged")
    if body.model_fields_set & {"k_threshold", "l_diversity_threshold"}:
        raise HTTPException(422, "Set k and l inside the privacy policy")
    policy = body.policy
    try:
        policy.validate_columns(dataset.column_names, dataset.row_count)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    run = AnonymizationRun(
        source_type="uploaded_dataset", dataset_id=dataset.id, status="queued",
        k_threshold=policy.k, l_diversity_threshold=policy.l, created_by=admin.id,
        total_records=dataset.row_count, privacy_policy=policy.model_dump(mode="json"),
    )
    db.add(run)
    db.commit()
    try:
        process_schema_run.apply_async(args=[run.id], link_error=mark_run_failed.s(run_id=run.id), retry=False)
    except Exception as exc:
        logger.error("Could not dispatch schema run %d (%s)", run.id, type(exc).__name__)
        failed = db.query(AnonymizationRun).filter_by(id=run.id).with_for_update().populate_existing().one()
        if failed.status == "queued":
            failed.status = "failed"
            failed.error_message = "Could not queue the privacy job. Check the background worker and broker."
            failed.privacy_report = {"valid": False, "failure_code": "dispatch_failed", "message": failed.error_message}
            failed.completed_at = datetime.now(timezone.utc)
        db.commit()
    return JSONResponse(status_code=202, content=AnonymizationRunResponse.model_validate(run).model_dump())


@router.get("/anonymization-runs/{run_id}/privacy-report")
def get_privacy_report(
    run_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    run = scoped_runs(db, admin).filter_by(id=run_id).first()
    if run is None:
        raise HTTPException(404, "Anonymization run not found")
    if run.privacy_report is None:
        raise HTTPException(409, "A schema privacy report is unavailable for this run")
    return JSONResponse(content=run.privacy_report, headers={"Cache-Control": "no-store"})


@router.get("/surveys/{survey_id}/anonymization-runs", response_model=list[AnonymizationRunResponse])
def get_survey_anonymization_runs(
    survey_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> list[dict]:
    """Get all anonymization runs for a survey, ordered by newest first."""
    runs = (
        scoped_runs(db, admin)
        .filter(AnonymizationRun.survey_id == survey_id)
        .order_by(AnonymizationRun.id.desc())
        .all()
    )
    result = []
    for run in runs:
        processed = (
            _live_processed_count(run.id, run.processed_records)
            if run.status == "running" and run.privacy_policy is None
            else run.processed_records
        )
        total = run.total_records or 1
        progress_pct = min(100.0, round(processed / total * 100, 1)) if run.total_records else run.progress_pct
        result.append({
            "id": run.id,
            "survey_id": run.survey_id,
            "source_type": getattr(run, "source_type", "survey_response"),
            "dataset_id": getattr(run, "dataset_id", None),
            "status": run.status,
            "k_threshold": run.k_threshold,
            "l_diversity_threshold": run.l_diversity_threshold,
            "progress_pct": progress_pct,
            "total_records": run.total_records,
            "processed_records": processed,
            "error_message": run.error_message,
        })
    return result


@router.get("/surveys/{survey_id}/anonymization-runs/latest", response_model=AnonymizationRunResponse)
def get_latest_survey_anonymization_run(
    survey_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> dict:
    """Get the latest anonymization run for a survey."""
    run = (
        scoped_runs(db, admin)
        .filter(AnonymizationRun.survey_id == survey_id)
        .order_by(AnonymizationRun.id.desc())
        .first()
    )
    if not run:
        raise HTTPException(status_code=404, detail="No anonymization runs found for this survey")

    processed = (
        _live_processed_count(run.id, run.processed_records)
        if run.status == "running" and run.privacy_policy is None
        else run.processed_records
    )
    total = run.total_records or 1
    progress_pct = min(100.0, round(processed / total * 100, 1)) if run.total_records else run.progress_pct

    return {
        "id": run.id,
        "survey_id": run.survey_id,
        "source_type": getattr(run, "source_type", "survey_response"),
        "dataset_id": getattr(run, "dataset_id", None),
        "status": run.status,
        "k_threshold": run.k_threshold,
        "l_diversity_threshold": run.l_diversity_threshold,
        "progress_pct": progress_pct,
        "total_records": run.total_records,
        "processed_records": processed,
        "error_message": run.error_message,
    }


@router.get("/anonymization-runs", response_model=list[AnonymizationRunResponse])
def get_all_anonymization_runs(
    status: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    dataset_id: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> list[dict]:
    """Get all anonymization runs across all surveys (admin only)."""
    query = scoped_runs(db, admin)
    if status:
        query = query.filter(AnonymizationRun.status == status)
    if dataset_id is not None:
        require_dataset(db, dataset_id, admin)
        query = query.filter(AnonymizationRun.dataset_id == dataset_id)
    runs = query.order_by(AnonymizationRun.id.desc()).limit(limit).all()

    result = []
    for run in runs:
        processed = (
            _live_processed_count(run.id, run.processed_records)
            if run.status == "running" and run.privacy_policy is None
            else run.processed_records
        )
        total = run.total_records or 1
        progress_pct = min(100.0, round(processed / total * 100, 1)) if run.total_records else run.progress_pct
        result.append({
            "id": run.id,
            "survey_id": run.survey_id,
            "source_type": getattr(run, "source_type", "survey_response"),
            "dataset_id": getattr(run, "dataset_id", None),
            "status": run.status,
            "k_threshold": run.k_threshold,
            "l_diversity_threshold": run.l_diversity_threshold,
            "progress_pct": progress_pct,
            "total_records": run.total_records,
            "processed_records": processed,
            "error_message": run.error_message,
        })
    return result


@router.get("/anonymization-runs/redis-queue")
def inspect_redis_queue(
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> dict:
    """Inspect Redis queue and active run keys directly."""
    try:
        r = _redis_client()
        run_ids = {str(run_id) for (run_id,) in scoped_runs(db, admin).with_entities(
            AnonymizationRun.id,
        ).filter(AnonymizationRun.status.in_(("running", "queued")))}
        active_set = sorted(run_ids & r.smembers("anon_runs:active"))
        keys = [
            f"anon_run:{run_id}:{field}" for run_id in sorted(run_ids)
            for field in ("status", "processed")
        ]
        celery_queue_length = len(active_set)

        redis_data = []
        for key in keys:
            val = r.get(key)
            if val is not None:
                redis_data.append({"key": key, "value": val})

        return {
            "status": "connected",
            "celery_queue_length": celery_queue_length,
            "active_run_ids": active_set,
            "redis_keys_count": len(redis_data),
            "keys": redis_data,
        }
    except Exception as e:
        return {
            "status": "error",
            "message": f"Could not connect to Redis: {str(e)}",
            "celery_queue_length": 0,
            "active_run_ids": [],
            "redis_keys_count": 0,
            "keys": [],
        }


@router.get("/anonymization-runs/{run_id}", response_model=AnonymizationRunResponse)
def get_anonymization_run(
    run_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> dict:
    """Get the current status of an anonymization run.

    While the run is in status 'running', the processed_records field is read
    live from Redis (falls back to DB value if the Redis key is missing).
    """
    run = scoped_runs(db, admin).filter(AnonymizationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="AnonymizationRun not found")

    processed = (
        _live_processed_count(run_id, run.processed_records)
        if run.status == "running" and run.privacy_policy is None
        else run.processed_records
    )

    total = run.total_records or 1  # avoid division by zero
    progress_pct = min(100.0, round(processed / total * 100, 1)) if run.total_records else run.progress_pct

    return {
        "id": run.id,
        "survey_id": run.survey_id,
        "source_type": getattr(run, "source_type", "survey_response"),
        "dataset_id": getattr(run, "dataset_id", None),
        "status": run.status,
        "k_threshold": run.k_threshold,
        "l_diversity_threshold": run.l_diversity_threshold,
        "progress_pct": progress_pct,
        "total_records": run.total_records,
        "processed_records": processed,
        "error_message": run.error_message,
        "has_privacy_report": run.privacy_report is not None,
    }


@router.get("/anonymization-runs/{run_id}/results", response_model=AnonymizationResultsResponse)
def get_anonymization_results(
    run_id: int,
    response: FAResponse,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> dict:
    """Paginated list of anonymized response rows for a completed run.

    Includes `redaction_failed_count` so admins can spot Presidio outages.
    """
    run = scoped_runs(db, admin).filter(AnonymizationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="AnonymizationRun not found")

    if run.status not in ("completed", "failed"):
        raise HTTPException(
            status_code=409,
            detail=f"Run is still {run.status} — results not yet available",
        )

    total = (
        db.query(AnonymizedResponse).filter(AnonymizedResponse.run_id == run_id).count()
    )
    offset = (page - 1) * page_size
    rows = (
        db.query(AnonymizedResponse)
        .filter(AnonymizedResponse.run_id == run_id)
        .offset(offset)
        .limit(page_size)
        .all()
    )

    # Count records where any answer had redaction_failed=True
    redaction_failed_count = sum(
        1
        for row in rows
        if json.loads(row.anonymized_payload).get("any_redaction_failed", False)
    )

    items = [
        {
            "id": row.id,
            "run_id": row.run_id,
            "original_response_id": row.original_response_id,
            "anonymized_payload": json.loads(row.anonymized_payload),
            "equivalence_class_key": row.equivalence_class_key,
        }
        for row in rows
    ]

    response.headers["Cache-Control"] = "no-store"
    return {
        "run_id": run_id,
        "total": total,
        "page": page,
        "page_size": page_size,
        "redaction_failed_count": redaction_failed_count,
        "items": items,
    }


@router.get("/anonymization-runs/{run_id}/download")
def download_anonymization_results(
    run_id: int,
    format: Literal["csv", "json"] = Query("csv"),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Download and audit the currently approved rows of a completed run."""
    if format not in ("csv", "json"):
        raise HTTPException(status_code=422, detail="Choose csv or json")
    run = _release_run(db, run_id, admin, lock=True)
    payloads, fingerprint = release_candidate(db, run)
    approval = db.get(AnonymizationReleaseApproval, run_id)
    if not review_summary(db, run.id)["complete"]:
        raise HTTPException(status_code=409, detail="Complete redaction review before downloading")
    if not payloads or not approval or approval.fingerprint != fingerprint:
        raise HTTPException(status_code=409, detail="Review and approve the eligible rows before downloading")

    if format == "json":
        content = json.dumps(payloads, indent=2)
        media_type = "application/json"
    else:
        output = io.StringIO()
        keys = list(dict.fromkeys(key for payload in payloads for key in payload))
        if not _schema_csv_eligible(run, payloads):
            raise HTTPException(409, "CSV serialization violates the privacy policy. Download JSON instead.")
        writer = csv.writer(output)
        writer.writerow([_csv_cell(key) for key in keys])
        for payload in payloads:
            writer.writerow([_csv_cell(payload.get(key, "")) for key in keys])
        content = output.getvalue()
        media_type = "text/csv"

    db.add(AnonymizationDownloadEvent(
        run_id=run_id, downloaded_by=admin.id, fingerprint=fingerprint,
        file_format=format, row_count=len(payloads),
    ))
    db.commit()
    return FAResponse(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="anonymized_run_{run_id}.{format}"',
            "Cache-Control": "no-store",
        },
    )


def _csv_cell(value):
    if isinstance(value, str) and (value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))):
        return "'" + value
    return value


def _schema_csv_eligible(run: AnonymizationRun, payloads: list[dict]) -> bool:
    if run.privacy_policy is None:
        return True
    headers = {key for row in payloads for key in row}
    if len({_csv_cell(key) for key in headers}) != len(headers):
        return False
    policy = PrivacyPolicy.model_validate(run.privacy_policy)
    csv_rows = [
        {key: str(_csv_cell(row[key])) if row.get(key) is not None else ""
         for key in policy.quasi_identifiers + policy.sensitive_attributes}
        for row in payloads
    ]
    validation, _ = validate_rows(
        csv_rows, policy.quasi_identifiers, policy.sensitive_attributes, policy.k, policy.l,
    )
    return validation["k_satisfied"] and validation["l_satisfied"] is not False


def _release_run(db: Session, run_id: int, user: User, *, lock: bool = False) -> AnonymizationRun:
    query = scoped_runs(db, user).filter(AnonymizationRun.id == run_id)
    run = (query.with_for_update() if lock else query).first()
    if not run:
        raise HTTPException(status_code=404, detail="Anonymization run not found")
    if run.status != "completed":
        raise HTTPException(status_code=409, detail="Only completed runs can be released")
    return run


class ReleaseReview(BaseModel):
    fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")


@router.get("/anonymization-runs/{run_id}/release")
def get_release_status(
    run_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> dict:
    run = _release_run(db, run_id, admin)
    payloads, fingerprint = release_candidate(db, run)
    approval = db.get(AnonymizationReleaseApproval, run_id)
    return {
        "review": review_summary(db, run.id),
        "eligible_rows": len(payloads),
        "csv_available": bool(payloads) and _schema_csv_eligible(run, payloads),
        "fingerprint": fingerprint,
        "approved": bool(payloads and approval and approval.fingerprint == fingerprint),
        "can_approve": admin.id != run.created_by,
    }


@router.post("/anonymization-runs/{run_id}/release/approve")
def approve_release(
    run_id: int,
    body: ReleaseReview,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> dict:
    run = _release_run(db, run_id, admin, lock=True)
    if admin.id == run.created_by:
        raise HTTPException(status_code=403, detail="A different administrator must review this release")
    if not review_summary(db, run.id)["complete"]:
        raise HTTPException(status_code=409, detail="Complete redaction review before export approval")
    payloads, fingerprint = release_candidate(db, run)
    if not payloads or body.fingerprint != fingerprint:
        raise HTTPException(status_code=409, detail="No eligible rows or the release changed. Refresh the review.")
    approval = db.get(AnonymizationReleaseApproval, run_id)
    if approval is None or approval.fingerprint != fingerprint:
        from datetime import datetime, timezone
        db.merge(AnonymizationReleaseApproval(
            run_id=run_id, approved_by=admin.id, fingerprint=fingerprint,
            approved_at=datetime.now(timezone.utc),
        ))
        db.commit()
    return {"approved": True}

@router.get("/surveys/{survey_id}/anonymized/download")
def download_survey_anonymized(
    survey_id: int,
    format: str = Query("csv"),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Download the latest completed anonymized release for a survey."""
    latest_run = (
        scoped_runs(db, admin)
        .filter(
            AnonymizationRun.survey_id == survey_id,
            AnonymizationRun.status == "completed",
        )
        .order_by(AnonymizationRun.id.desc())
        .first()
    )
    if not latest_run:
        raise HTTPException(
            status_code=404,
            detail="No completed anonymization run found for this survey",
        )

    return download_anonymization_results(
        run_id=latest_run.id, format=format, db=db, admin=admin
    )


# ---------------------------------------------------------------------------
# Legacy synchronous endpoints (preserved for backward compatibility)
# ---------------------------------------------------------------------------

@router.post("/surveys/{survey_id}/anonymize")
def anonymize_survey(
    survey_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Legacy: Generate anonymized release of survey responses synchronously (admin only)."""
    survey = require_survey(db, survey_id, admin)
    try:
        result = anonymize_responses(survey_id, db)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Anonymization failed: {str(e)}")


@router.get("/surveys/{survey_id}/anonymized", response_model=list[AnonymizedRecordResponse])
def get_anonymized_records(
    survey_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Legacy: Get legacy anonymized records for a survey."""
    require_survey(db, survey_id, admin)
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
    require_survey(db, survey_id, admin)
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
    """Read-only before/after comparison for anonymization."""
    survey = require_survey(db, survey_id, admin)

    responses = db.query(Response).filter(Response.survey_id == survey_id).all()
    if not responses:
        return {"message": "No responses found", "records": 0, "before": [], "after": []}

    anon_records = (
        db.query(AnonymizedRecord)
        .join(Response, AnonymizedRecord.response_id == Response.id)
        .filter(Response.survey_id == survey_id)
        .all()
    )
    anon_map = {ar.response_id: ar for ar in anon_records}

    before = []
    after = []
    for resp in responses:
        before.append(
            {
                "response_id": resp.id,
                "gps_lat": resp.gps_lat,
                "gps_lng": resp.gps_lng,
                "duration_seconds": resp.duration_seconds,
                "submitted_at": resp.submitted_at.isoformat() if resp.submitted_at else None,
            }
        )
        ar = anon_map.get(resp.id)
        if ar and ar.generalized_fields_json:
            try:
                after.append(json.loads(ar.generalized_fields_json))
            except Exception:
                after.append({"response_id": resp.id, "error": "Could not parse"})
        else:
            after.append({"response_id": resp.id, "status": "Not yet anonymized"})

    return {
        "survey_id": survey_id,
        "total_records": len(responses),
        "anonymized_records": len(anon_records),
        "before": before,
        "after": after,
    }
