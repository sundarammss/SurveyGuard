"""
app/routers/datasets.py — FastAPI router for external dataset upload, column mapping, and purging.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional

import pandas as pd
from fastapi import (
    APIRouter, Depends, File, HTTPException, Query, UploadFile, status,
)
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth import require_role
from app.database import get_db
from app.models import AnonymizationRun, User
from app.models.dataset import (
    DatasetColumnMapping, UploadedDataset, UploadedDatasetRow,
)
from app.services.dataset.upload import parse_and_validate_dataset
from app.services.synthetic_demo.noise_mechanism import (
    generate_noised_dataset,
    compute_distribution_comparison,
    NUMERIC_NOISEABLE_ROLES,
    CATEGORICAL_NOISEABLE_ROLES,
    PASSTHROUGH_ROLES,
    DROP_ROLES,
)

logger = logging.getLogger(__name__)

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
async def upload_dataset(
    file: UploadFile = File(...),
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
        contents = await file.read()
        cols, rows_data, row_count = parse_and_validate_dataset(contents, file.filename)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.exception("Failed to parse uploaded dataset: %s", e)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=f"Failed to process dataset file: {str(e)}"
        )

    # Save UploadedDataset
    dataset = UploadedDataset(
        filename=file.filename,
        uploaded_by=admin.id,
        row_count=row_count,
        column_names=cols,
        status="pending_mapping",
    )
    db.add(dataset)
    db.commit()
    db.refresh(dataset)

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

    preview_rows = rows_data[:20]

    return {
        "dataset_id": dataset.id,
        "filename": dataset.filename,
        "row_count": dataset.row_count,
        "column_names": dataset.column_names,
        "preview_rows": preview_rows,
        "status": dataset.status,
    }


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
    dataset = db.query(UploadedDataset).filter(UploadedDataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="UploadedDataset not found")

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
    dataset = db.query(UploadedDataset).filter(UploadedDataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="UploadedDataset not found")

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
    total = db.query(UploadedDataset).count()
    offset = (page - 1) * page_size
    datasets = (
        db.query(UploadedDataset)
        .order_by(UploadedDataset.id.desc())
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
    dataset = db.query(UploadedDataset).filter(UploadedDataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="UploadedDataset not found")

    # Check for queued or running anonymization runs against this dataset
    active_runs = (
        db.query(AnonymizationRun)
        .filter(
            AnonymizationRun.dataset_id == dataset_id,
            AnonymizationRun.status.in_(["queued", "running"]),
        )
        .count()
    )
    if active_runs > 0:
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


# ---------------------------------------------------------------------------
# Synthetic Distribution Demo — DP-noised column comparison
# ---------------------------------------------------------------------------

class SyntheticDemoRequest(BaseModel):
    """Request body for the synthetic distribution demo endpoint."""
    epsilon: float = Field(
        default=1.0,
        gt=0.0,
        le=20.0,
        description=(
            "Privacy budget ε for diffprivlib mechanisms. "
            "Smaller ε = more noise / stronger privacy guarantee. "
            "Larger ε = less noise / closer to the real distribution."
        ),
    )


@router.post("/{dataset_id}/synthetic-demo")
@alias_router.post("/{dataset_id}/synthetic-demo")
def synthetic_demo(
    dataset_id: int,
    body: SyntheticDemoRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> dict[str, Any]:
    """Generate a privacy-noised synthetic distribution comparison for a dataset.

    For each eligible column (quasi_identifier / sensitive with numeric or
    categorical dtype) applies calibrated DP noise via diffprivlib and returns
    a side-by-side real vs. noised histogram payload suitable for charting.

    direct_identifier columns are dropped (never noised).
    free_text / gps / date / duration / ignore columns are passed through
    unchanged (no distribution chart generated for those).

    This is a synchronous endpoint — noise on ≤ 10,000 rows with pandas/numpy
    is fast enough to run inline without a Celery task.

    LIMITATION: each column is noised independently; cross-column correlations
    are NOT preserved. This is a distribution-shape preview only.
    """
    # --- Fetch dataset ---
    dataset = db.query(UploadedDataset).filter(UploadedDataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")
    if dataset.status == "purged":
        raise HTTPException(
            status_code=400,
            detail="Dataset has been purged. Cannot generate synthetic demo.",
        )

    # --- Load column mappings (must exist) ---
    mappings = (
        db.query(DatasetColumnMapping)
        .filter(DatasetColumnMapping.dataset_id == dataset_id)
        .all()
    )
    if not mappings:
        raise HTTPException(
            status_code=400,
            detail=(
                "No column mapping found for this dataset. "
                "Please complete the column role mapping step before running the demo."
            ),
        )
    column_roles: dict[str, str] = {m.column_name: m.role for m in mappings}

    # --- Identify which columns will produce a chart ---
    chartable_roles = NUMERIC_NOISEABLE_ROLES | CATEGORICAL_NOISEABLE_ROLES

    chartable_cols = [
        col for col, role in column_roles.items()
        if role in chartable_roles
    ]
    if not chartable_cols:
        raise HTTPException(
            status_code=400,
            detail=(
                "All columns are mapped as direct_identifier, free_text, gps, date, "
                "duration, or ignore. There are no quasi_identifier or sensitive columns "
                "eligible for distribution comparison. Re-map at least one column."
            ),
        )

    # --- Load raw rows into a DataFrame ---
    rows_q = (
        db.query(UploadedDatasetRow)
        .filter(UploadedDatasetRow.dataset_id == dataset_id)
        .order_by(UploadedDatasetRow.row_index)
        .all()
    )
    if not rows_q:
        raise HTTPException(
            status_code=400,
            detail="Dataset has no rows (it may have been purged or failed during upload).",
        )

    raw_data: list[dict[str, Any]] = [r.raw_data for r in rows_q]
    df = pd.DataFrame(raw_data)

    # --- Apply differential-privacy noise ---
    noised_df = generate_noised_dataset(df, column_roles, epsilon=body.epsilon)

    # --- Build per-column comparison payloads ---
    columns_output: list[dict[str, Any]] = []

    for col in chartable_cols:
        if col not in df.columns or col not in noised_df.columns:
            continue

        real_series = df[col]
        noised_series = noised_df[col]

        # Determine if this column is numeric in the real data.
        numeric_check = pd.to_numeric(real_series.dropna(), errors="coerce")
        is_numeric = numeric_check.notna().all() and len(numeric_check) > 0

        comparison = compute_distribution_comparison(
            real=real_series,
            noised=noised_series,
            column_name=col,
            is_numeric=is_numeric,
        )
        columns_output.append(comparison)

    if not columns_output:
        raise HTTPException(
            status_code=400,
            detail="No chartable output produced. Check column mappings and data types.",
        )

    return {
        "dataset_id": dataset_id,
        "epsilon": body.epsilon,
        "total_rows": len(df),
        "dropped_columns": [
            col for col, role in column_roles.items() if role in DROP_ROLES
        ],
        "passthrough_columns": [
            col for col, role in column_roles.items() if role in PASSTHROUGH_ROLES
        ],
        "columns": columns_output,
    }
