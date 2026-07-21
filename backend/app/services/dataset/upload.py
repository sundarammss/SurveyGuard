"""
app/services/dataset/upload.py — Parsing and validation for uploaded datasets.
"""
from __future__ import annotations

import io
from datetime import datetime, date
from typing import Any

import numpy as np
import pandas as pd

MAX_ROWS = 10000
ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


def _clean_value(val: Any) -> Any:
    """Convert a single pandas/numpy cell value to a JSON-safe Python object."""
    if pd.isna(val):
        return None
    if isinstance(val, (pd.Timestamp, datetime, date)):
        return val.isoformat()
    if isinstance(val, (np.integer, int)):
        return int(val)
    if isinstance(val, (np.floating, float)):
        return float(val)
    if isinstance(val, bool):
        return bool(val)
    return str(val) if not isinstance(val, str) else val


def parse_and_validate_dataset(
    file_contents: bytes, filename: str
) -> tuple[list[str], list[dict[str, Any]], int]:
    """Parses a CSV or Excel dataset file into sanitized columns and JSON-safe row dicts.

    Args:
        file_contents: Raw byte content of the file.
        filename: Original filename (used for extension checking).

    Returns:
        tuple of (column_names, rows_data, row_count)

    Raises:
        ValueError: If file type is unsupported, malformed, empty, has 0 columns,
                    or exceeds the 10,000 row hard cap.
    """
    lower_filename = filename.lower()
    ext = None
    for allowed in ALLOWED_EXTENSIONS:
        if lower_filename.endswith(allowed):
            ext = allowed
            break

    if not ext:
        raise ValueError(
            f"Unsupported file format for '{filename}'. Allowed formats: .csv, .xlsx, .xls"
        )

    try:
        if ext == ".csv":
            df = pd.read_csv(io.BytesIO(file_contents))
        else:
            # First sheet only
            df = pd.read_excel(io.BytesIO(file_contents), sheet_name=0)
    except Exception as e:
        raise ValueError(f"Failed to parse dataset file: {str(e)}") from e

    if df.empty and len(df.columns) == 0:
        raise ValueError("Uploaded file is empty and contains no data or columns.")

    row_count = len(df)
    if row_count == 0:
        raise ValueError("Uploaded file contains 0 data rows.")

    if row_count > MAX_ROWS:
        raise ValueError(
            f"Dataset exceeds the maximum limit of {MAX_ROWS:,} rows (found {row_count:,} rows)."
        )

    if len(df.columns) == 0:
        raise ValueError("Uploaded file contains no columns.")

    # Sanitize column names: strip whitespace & resolve duplicates
    raw_cols = [str(c).strip() if c is not None else "" for c in df.columns]
    sanitized_cols: list[str] = []
    seen_counts: dict[str, int] = {}

    for c in raw_cols:
        col_name = c if c != "" else "unnamed_column"
        if col_name not in seen_counts:
            seen_counts[col_name] = 1
            sanitized_cols.append(col_name)
        else:
            seen_counts[col_name] += 1
            sanitized_cols.append(f"{col_name}_{seen_counts[col_name]}")

    df.columns = sanitized_cols

    # Convert rows to clean JSON-safe dicts
    rows_data: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        row_dict = {col: _clean_value(row[col]) for col in sanitized_cols}
        rows_data.append(row_dict)

    return sanitized_cols, rows_data, row_count
