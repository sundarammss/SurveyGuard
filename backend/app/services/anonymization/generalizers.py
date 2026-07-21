"""
generalizers.py — Pure, unit-testable generalization functions.

No DB, Celery, or HTTP dependencies. Safe to import anywhere.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, date
from math import floor


def generalize_gps(lat: float | str | None, lon: float | str | None, precision: int = 1) -> tuple[float | None, float | None]:
    """Round GPS coordinates to `precision` decimal places.

    At precision=1, each cell is ~11 km × ~11 km (district level).
    At precision=0, each cell is ~111 km × ~111 km (regional level).

    Args:
        lat: Latitude value (may be None or string).
        lon: Longitude value (may be None or string).
        precision: Number of decimal places to retain.

    Returns:
        Tuple of (rounded_lat, rounded_lon). Returns (None, None) if inputs are None or invalid.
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


def bucket_duration(seconds: int | float | None, bucket_size_minutes: int = 5) -> str:
    """Bucket a duration in seconds into a human-readable range string.

    E.g., 330 seconds → '5-10 min' with bucket_size_minutes=5.

    Args:
        seconds: Duration in seconds (may be None or negative).
        bucket_size_minutes: Width of each bucket in minutes.

    Returns:
        String like '0-5 min', '5-10 min', '10-15 min', etc.
        Returns 'unknown' for None or negative values.
    """
    if seconds is None or seconds < 0:
        return "unknown"
    minutes = seconds / 60.0
    bucket = int(minutes // bucket_size_minutes)
    low = bucket * bucket_size_minutes
    high = low + bucket_size_minutes
    return f"{low}-{high} min"


def date_only(timestamp: datetime | date | None) -> date | None:
    """Extract just the date from a datetime, dropping time-of-day.

    Args:
        timestamp: A datetime or date object (may be None).

    Returns:
        A date object, or None if input is None.
    """
    if timestamp is None:
        return None
    if isinstance(timestamp, datetime):
        return timestamp.date()
    return timestamp  # already a date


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
