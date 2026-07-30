"""
generalizers.py — Pure, unit-testable generalization functions.

No DB, Celery, or HTTP dependencies. Safe to import anywhere.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, date
from math import floor
from typing import Union


def generalize_gps(
    lat: Union[float, str, None],
    lon: Union[float, str, None],
    precision: int = 1,
) -> tuple[float | None, float | None]:
    """Round GPS coordinates to `precision` decimal places.

    At precision=1, each cell is ~11 km × ~11 km (district level).
    At precision=0, each cell is ~111 km × ~111 km (regional level).

    Args:
        lat: Latitude value (may be None or string).
        lon: Longitude value (may be None or string).
        precision: Number of decimal places to retain.

    Returns:
        Tuple of (rounded_lat, rounded_lon). Returns (None, None) if either
        input is None or cannot be converted to float.
    """
    if lat is None or lon is None:
        return (None, None)
    try:
        lat_float = float(lat)
        lon_float = float(lon)
    except (ValueError, TypeError):
        return (None, None)
    factor = 10 ** precision
    return (floor(lat_float * factor) / factor, floor(lon_float * factor) / factor)


def bucket_duration(
    seconds: Union[int, float, str, None],
    bucket_size_minutes: int = 5,
) -> str:
    """Bucket a duration in seconds into a human-readable range string.

    E.g., 330 seconds → '5-10 min' with bucket_size_minutes=5.

    Accepts int, float, and numeric string values so that JSON-serialised
    dataset rows (where numbers may have been stringified) are handled without
    data loss.

    Args:
        seconds: Duration in seconds (may be None, negative, or a numeric string).
        bucket_size_minutes: Width of each bucket in minutes.

    Returns:
        String like '0-5 min', '5-10 min', '10-15 min', etc.
        Returns 'unknown' for None, negative, or non-numeric values.
    """
    if seconds is None:
        return "unknown"
    try:
        seconds_float = float(seconds)
    except (ValueError, TypeError):
        return "unknown"
    if seconds_float < 0:
        return "unknown"
    minutes = seconds_float / 60.0
    bucket = int(minutes // bucket_size_minutes)
    low = bucket * bucket_size_minutes
    high = low + bucket_size_minutes
    return f"{low}-{high} min"


def date_only(
    timestamp: Union[datetime, date, str, None],
) -> date | None:
    """Extract just the date from a datetime, dropping time-of-day.

    Accepts datetime objects, date objects, and ISO-8601 date/datetime strings
    so that JSON-serialised dataset rows are handled correctly.

    Supported string formats:
    - "YYYY-MM-DD"
    - "YYYY-MM-DDTHH:MM:SS"
    - "YYYY-MM-DDTHH:MM:SS.ffffff"
    - "YYYY-MM-DDTHH:MM:SS+HH:MM" (with timezone offset)

    Args:
        timestamp: A datetime, date, ISO string, or None.

    Returns:
        A date object, or None if input is None or unparseable.
    """
    if timestamp is None:
        return None
    if isinstance(timestamp, datetime):
        return timestamp.date()
    if isinstance(timestamp, date):
        return timestamp
    if isinstance(timestamp, str):
        # Try common ISO formats before invoking the heavier dateutil parser
        clean = timestamp.strip()
        # Plain date: YYYY-MM-DD
        _DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
        m = _DATE_RE.match(clean)
        if m:
            try:
                return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                pass
        # Fall back to dateutil for exotic formats
        try:
            from dateutil import parser as dateutil_parser
            return dateutil_parser.parse(clean).date()
        except Exception:
            pass
    return None


def bucket_numeric(
    value: Union[int, float, str, None],
    bucket_size: int = 10,
) -> str:
    """Bucket a numeric value into a human-readable range string.

    Used to generalise numeric quasi-identifier columns (e.g. age) for
    k-anonymity grouping so that records with similar but not identical values
    are placed in the same equivalence class.

    E.g., value=25, bucket_size=10 → '20-30'
          value=0,  bucket_size=10 → '0-10'
          value=-5, bucket_size=10 → '-10-0'

    Args:
        value: Numeric value (int, float, or numeric string).
        bucket_size: Width of each bucket.

    Returns:
        String like '20-30', or 'unknown' for None / non-numeric inputs.
    """
    if value is None:
        return "unknown"
    try:
        val_float = float(value)
    except (ValueError, TypeError):
        return "unknown"
    bucket = int(floor(val_float / bucket_size))
    low = bucket * bucket_size
    high = low + bucket_size
    return f"{low}-{high}"


def compute_equivalence_key(record: dict, quasi_identifiers: list[str]) -> str:
    """Compute a SHA-256 hex digest over the quasi-identifier values in a record.

    Missing keys contribute the literal string 'None' so that absent values
    still participate in grouping consistently.

    Args:
        record: Dictionary of field → value.
        quasi_identifiers: List of field names to include in the key.

    Returns:
        64-character lowercase hex string (SHA-256 digest).
    """
    parts = [str(record.get(k)) for k in sorted(quasi_identifiers)]
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
