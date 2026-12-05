"""Bounded parsing of uploaded CSV and Excel files."""
import csv
import io
import math
import re
from datetime import date, datetime
from pathlib import PurePath
from zipfile import ZipFile

import numpy as np
import pandas as pd

MAX_ROWS = 10_000
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_EXPANDED_BYTES = 64 * 1024 * 1024
MAX_COLUMNS = 256
ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


def _clean_value(value):
    if pd.isna(value) or value == "":
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return float(value) if math.isfinite(value) else None
    return str(value)


def _csv_value(value):
    # Preserve postal codes, formatting-bearing IDs, and exact high precision text.
    if re.fullmatch(r"-?(?:0|[1-9]\d{0,14})", value):
        return int(value)
    if re.fullmatch(r"-?(?:0|[1-9]\d{0,11})\.\d{1,12}", value):
        parsed = float(value)
        if str(parsed) == value:
            return parsed
    return value or None


def _csv_records(file_contents):
    reader = csv.reader(io.StringIO(file_contents.decode("utf-8-sig"), newline=""), strict=True)
    header = next((row for row in reader if row), [])
    if len(header) > MAX_COLUMNS:
        raise ValueError(f"Dataset exceeds the maximum limit of {MAX_COLUMNS} columns.")
    rows = []
    for row in reader:
        if not row:
            continue
        if len(row) > len(header):
            raise ValueError("A CSV row has more fields than the header.")
        if len(rows) == MAX_ROWS:
            raise ValueError(f"Dataset exceeds the maximum limit of {MAX_ROWS:,} rows.")
        rows.append([_csv_value(value) for value in row])
    return header, rows


def _excel_records(file_contents, extension):
    if extension == ".xlsx":
        with ZipFile(io.BytesIO(file_contents)) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_EXPANDED_BYTES:
                raise ValueError("Expanded Excel workbook exceeds the size limit.")
    frame = pd.read_excel(
        io.BytesIO(file_contents), sheet_name=0, header=None, dtype=object,
        keep_default_na=False, nrows=MAX_ROWS + 2,
    )
    if frame.empty:
        return [], []
    return frame.iloc[0].tolist(), frame.iloc[1:].itertuples(index=False, name=None)


def parse_and_validate_dataset(file_contents: bytes, filename: str) -> tuple[list[str], list[dict], int]:
    extension = PurePath(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported file format. Use .csv, .xlsx, or .xls when an XLS reader is available.")
    if len(file_contents) > MAX_UPLOAD_BYTES:
        raise ValueError("Dataset exceeds the 10 MiB upload limit.")
    try:
        headers, records = (
            _csv_records(file_contents) if extension == ".csv" else _excel_records(file_contents, extension)
        )
    except ImportError:
        raise ValueError("The Excel reader is unavailable. Convert the workbook to CSV or use .xlsx.") from None
    except ValueError as exc:
        # Parser exceptions can contain cell contents. Preserve our own bounded errors.
        if str(exc).startswith(("A CSV row has more fields", "Dataset exceeds the maximum limit", "Expanded Excel workbook exceeds")):
            raise
        raise ValueError("Failed to parse the dataset. Check the file format and contents.") from None
    except Exception:
        raise ValueError("Failed to parse the dataset. Check the file format and contents.") from None

    if len(headers) > MAX_COLUMNS:
        raise ValueError(f"Dataset exceeds the maximum limit of {MAX_COLUMNS} columns.")
    seen = set()
    columns = []
    for header in headers:
        base = str(_clean_value(header) or "").strip() or "unnamed_column"
        if len(base) > 255:
            raise ValueError("Column names must be at most 255 characters.")
        name = base
        suffix = 2
        while name in seen:
            tag = f"_{suffix}"
            name = base[:255 - len(tag)] + tag
            suffix += 1
        seen.add(name)
        columns.append(name)

    rows = []
    for record in records:
        if len(rows) == MAX_ROWS:
            raise ValueError(f"Dataset exceeds the maximum limit of {MAX_ROWS:,} rows.")
        row = dict.fromkeys(columns)
        row.update((column, _clean_value(value)) for column, value in zip(columns, record))
        rows.append(row)
    if not columns or not rows:
        raise ValueError("Uploaded file contains 0 data rows.")
    return columns, rows, len(rows)
