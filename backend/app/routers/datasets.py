"""
app/routers/datasets.py — FastAPI router for external dataset upload, column mapping, and purging.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import (
    APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status,
)
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.auth import require_role
from app.workspace_access import require_dataset
from app.database import get_db
from app.models import AnonymizationRun, User
from app.models.dataset import (
    DatasetColumnMapping, UploadedDataset, UploadedDatasetRow,
)
from app.services.dataset.upload import MAX_UPLOAD_BYTES, parse_and_validate_dataset
from app.services.anonymization.profiling import profile_columns

router = APIRouter(prefix="/api/datasets", tags=["Datasets"])
# Secondary router for non-prefixed route aliases (/datasets/...)
alias_router = APIRouter(prefix="/datasets", tags=["Datasets"])

ALLOWED_ROLES = {
    "direct_identifier",
    "quasi_identifier",
    "sensitive",
    "free_text",
    "gps_lat",
    "gps_lon",
    "date",
    "duration_seconds",
    "ignore",
}

# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------

class ColumnMappingItem(BaseModel):
    column_name: str
    role: str


class DatasetMappingRequest(BaseModel):
    mappings: list[ColumnMappingItem]


class UploadedDatasetResponse(BaseModel):
    id: int
    filename: str
    uploaded_by: int
    row_count: int
    column_names: list[str]
    status: str
    created_at: str
    purged_at: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Endpoint Implementations
# ---------------------------------------------------------------------------

@router.post("/upload", status_code=201)
@alias_router.post("/upload", status_code=201)
def upload_dataset(
    response: Response,
    file: UploadFile = File(...),
    include_preview: bool = Query(True),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Upload a CSV/Excel dataset file (max 10,000 rows).

    Parses the file, stores raw rows in UploadedDatasetRow, and returns
    dataset metadata with the first 20 preview rows for mapping UI.
    """
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="No filename provided"
        )

    try:
        contents = file.file.read(MAX_UPLOAD_BYTES + 1)
        cols, rows_data, row_count = parse_and_validate_dataset(contents, file.filename)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


    # Save UploadedDataset
    dataset = UploadedDataset(
        filename=file.filename,
        uploaded_by=admin.id,
        workspace_id=admin.workspace_id,
        row_count=row_count,
        column_names=cols,
        status="pending_mapping",
    )
    db.add(dataset)
    db.flush()

    # Bulk insert UploadedDatasetRow
    db_rows = [
        UploadedDatasetRow(
            dataset_id=dataset.id,
            row_index=idx,
            raw_data=row_dict,
        )
        for idx, row_dict in enumerate(rows_data)
    ]
    db.bulk_save_objects(db_rows)
    db.commit()

    response.headers["Cache-Control"] = "no-store"
    preview_rows = rows_data[:20] if include_preview else []

    return {
        "dataset_id": dataset.id,
        "filename": dataset.filename,
        "row_count": dataset.row_count,
        "column_names": dataset.column_names,
        "preview_rows": preview_rows,
        "status": dataset.status,
    }


@router.get("/{dataset_id}/profile")
@alias_router.get("/{dataset_id}/profile")
def get_dataset_profile(
    dataset_id: int,
    response: Response,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    dataset = require_dataset(db, dataset_id, admin)
    if dataset.status == "purged":
        raise HTTPException(409, "Raw rows have been purged")
    rows = [data for (data,) in db.query(UploadedDatasetRow.raw_data).filter_by(dataset_id=dataset.id)]
    response.headers["Cache-Control"] = "no-store"
    return {"row_count": len(rows), "columns": profile_columns(dataset.column_names, rows)}


@router.post("/{dataset_id}/mapping")
@alias_router.post("/{dataset_id}/mapping")
def save_column_mapping(
    dataset_id: int,
    body: DatasetMappingRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Save column role mappings for an uploaded dataset.

    Validates:
    - Every column in dataset.column_names has exactly one mapping
    - Role is one of allowed enum values
    - At most one gps_lat and at most one gps_lon mapping
    Sets dataset status to 'ready'.
    """
    dataset = require_dataset(db, dataset_id, admin)

    if dataset.status == "purged":
        raise HTTPException(status_code=400, detail="Cannot configure mapping for a purged dataset")

    expected_cols = set(dataset.column_names)
    provided_cols = [m.column_name for m in body.mappings]
    provided_set = set(provided_cols)

    # Ensure no duplicate columns in body
    if len(provided_cols) != len(provided_set):
        raise HTTPException(
            status_code=422, detail="Duplicate column entries found in mapping request"
        )

    # Ensure every expected column is mapped
    missing_cols = expected_cols - provided_set
    if missing_cols:
        raise HTTPException(
            status_code=422,
            detail=f"Every column must be mapped. Unmapped columns: {sorted(list(missing_cols))}",
        )

    extra_cols = provided_set - expected_cols
    if extra_cols:
        raise HTTPException(
            status_code=422,
            detail=f"Mapping contains columns not present in dataset: {sorted(list(extra_cols))}",
        )

    # Validate roles & count GPS columns
    gps_lat_count = 0
    gps_lon_count = 0
    mapping_objects = []

    for item in body.mappings:
        if item.role not in ALLOWED_ROLES:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid role '{item.role}' for column '{item.column_name}'. Allowed roles: {sorted(list(ALLOWED_ROLES))}",
            )
        if item.role == "gps_lat":
            gps_lat_count += 1
        elif item.role == "gps_lon":
            gps_lon_count += 1

        mapping_objects.append(
            DatasetColumnMapping(
                dataset_id=dataset_id,
                column_name=item.column_name,
                role=item.role,
            )
        )

    if gps_lat_count > 1:
        raise HTTPException(
            status_code=422, detail="At most one column can be mapped as 'gps_lat'"
        )
    if gps_lon_count > 1:
        raise HTTPException(
            status_code=422, detail="At most one column can be mapped as 'gps_lon'"
        )

    active_run = db.query(AnonymizationRun.id).filter(
        AnonymizationRun.dataset_id == dataset_id,
        AnonymizationRun.status.in_(("queued", "running")),
    ).first()
    if active_run:
        raise HTTPException(status_code=409, detail="Wait for the active anonymization run before remapping")

    # Replace existing mappings
    db.query(DatasetColumnMapping).filter(DatasetColumnMapping.dataset_id == dataset_id).delete()
    db.add_all(mapping_objects)

    dataset.status = "ready"
    db.commit()

    return {
        "dataset_id": dataset.id,
        "status": dataset.status,
        "mappings": [
            {"column_name": m.column_name, "role": m.role} for m in mapping_objects
        ],
    }


@router.get("/{dataset_id}")
@alias_router.get("/{dataset_id}")
def get_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Get dataset metadata, mappings, and status."""
    dataset = require_dataset(db, dataset_id, admin)

    mappings = (
        db.query(DatasetColumnMapping)
        .filter(DatasetColumnMapping.dataset_id == dataset_id)
        .all()
    )

    return {
        "id": dataset.id,
        "filename": dataset.filename,
        "uploaded_by": dataset.uploaded_by,
        "row_count": dataset.row_count,
        "column_names": dataset.column_names,
        "status": dataset.status,
        "created_at": dataset.created_at.isoformat() if dataset.created_at else None,
        "purged_at": dataset.purged_at.isoformat() if dataset.purged_at else None,
        "mappings": [
            {"column_name": m.column_name, "role": m.role} for m in mappings
        ],
    }


@router.get("")
@router.get("/")
@alias_router.get("")
@alias_router.get("/")
def list_datasets(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Paginated list of uploaded datasets."""
    query = db.query(UploadedDataset).filter(UploadedDataset.workspace_id == admin.workspace_id)
    total = query.count()
    offset = (page - 1) * page_size
    datasets = (
        query.order_by(UploadedDataset.id.desc())
        .offset(offset)
        .limit(page_size)
        .all()
    )

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": d.id,
                "filename": d.filename,
                "uploaded_by": d.uploaded_by,
                "row_count": d.row_count,
                "column_names": d.column_names or [],
                "status": d.status,
                "created_at": d.created_at.isoformat() if d.created_at else None,
                "purged_at": d.purged_at.isoformat() if d.purged_at else None,
            }
            for d in datasets
        ],
    }


@router.delete("/{dataset_id}")
@alias_router.delete("/{dataset_id}")
def purge_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Purge raw dataset rows and mappings for privacy compliance.

    Deletes UploadedDatasetRow and DatasetColumnMapping rows.
    Updates UploadedDataset.status = 'purged' and purged_at = now().
    Rejects with 409 if any AnonymizationRun is queued or running against it.
    """
    dataset = require_dataset(db, dataset_id, admin, lock=True)

    # Check for queued or running anonymization runs against this dataset
    active_run = (
        db.query(AnonymizationRun.id)
        .filter(
            AnonymizationRun.dataset_id == dataset_id,
            AnonymizationRun.status.in_(["queued", "running"]),
        )
        .with_for_update()
        .first()
    )
    if active_run:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot purge dataset while an anonymization run is queued or running",
        )

    # Delete raw rows and mappings
    db.query(UploadedDatasetRow).filter(UploadedDatasetRow.dataset_id == dataset_id).delete()
    db.query(DatasetColumnMapping).filter(DatasetColumnMapping.dataset_id == dataset_id).delete()

    dataset.status = "purged"
    dataset.purged_at = datetime.now(timezone.utc)
    db.commit()

    return {
        "dataset_id": dataset.id,
        "status": dataset.status,
        "message": "Dataset raw pre-anonymization rows and mappings purged successfully",
    }


@router.get("/{dataset_id}/anonymized/download")
@alias_router.get("/{dataset_id}/anonymized/download")
def download_dataset_anonymized(
    dataset_id: int,
    format: str = Query("csv"),
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Download the latest completed anonymized release for an external dataset."""
    require_dataset(db, dataset_id, admin)
    latest_run = (
        db.query(AnonymizationRun)
        .filter(
            AnonymizationRun.dataset_id == dataset_id,
            AnonymizationRun.status == "completed",
        )
        .order_by(AnonymizationRun.id.desc())
        .first()
    )
    if not latest_run:
        raise HTTPException(
            status_code=404,
            detail="No completed anonymization run found for this dataset",
        )

    from app.routers.anonymization import download_anonymization_results
    return download_anonymization_results(
        run_id=latest_run.id, format=format, db=db, admin=admin
    )
