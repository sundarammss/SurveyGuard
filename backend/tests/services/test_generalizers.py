"""
tests/services/test_generalizers.py

Pure unit tests for the generalization functions — no DB, Celery, or network.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, date, timezone

import pytest

from app.services.anonymization.generalizers import (
    generalize_gps,
    bucket_duration,
    date_only,
    compute_equivalence_key,
)


# ---------------------------------------------------------------------------
# generalize_gps
# ---------------------------------------------------------------------------

class TestGeneralizeGPS:
    def test_precision_1_rounds_down(self):
        lat, lon = generalize_gps(12.9716, 77.5946, precision=1)
        assert lat == 12.9
        assert lon == 77.5

    def test_precision_0_rounds_to_degree(self):
        lat, lon = generalize_gps(12.9716, 77.5946, precision=0)
        assert lat == 12.0
        assert lon == 77.0

    def test_precision_2(self):
        lat, lon = generalize_gps(12.9716, 77.5946, precision=2)
        assert lat == 12.97
        assert lon == 77.59

    def test_none_lat_returns_none_tuple(self):
        assert generalize_gps(None, 77.5) == (None, None)

    def test_none_lon_returns_none_tuple(self):
        assert generalize_gps(12.5, None) == (None, None)

    def test_both_none(self):
        assert generalize_gps(None, None) == (None, None)

    def test_negative_coordinates(self):
        lat, lon = generalize_gps(-12.95, -77.65, precision=1)
        # floor(-12.95 * 10) / 10 = floor(-129.5) / 10 = -130 / 10 = -13.0
        assert lat == -13.0
        assert lon == -77.7

    def test_zero_coordinates(self):
        lat, lon = generalize_gps(0.0, 0.0, precision=1)
        assert lat == 0.0
        assert lon == 0.0

    def test_exact_boundary(self):
        lat, lon = generalize_gps(12.0, 77.0, precision=1)
        assert lat == 12.0
        assert lon == 77.0


# ---------------------------------------------------------------------------
# bucket_duration
# ---------------------------------------------------------------------------

class TestBucketDuration:
    def test_zero_seconds(self):
        assert bucket_duration(0) == "0-5 min"

    def test_exactly_5_minutes(self):
        assert bucket_duration(300) == "5-10 min"

    def test_299_seconds(self):
        assert bucket_duration(299) == "0-5 min"

    def test_301_seconds(self):
        assert bucket_duration(301) == "5-10 min"

    def test_10_minutes(self):
        assert bucket_duration(600) == "10-15 min"

    def test_large_value(self):
        # 90 minutes
        result = bucket_duration(5400, bucket_size_minutes=5)
        assert result == "90-95 min"

    def test_custom_bucket_size(self):
        assert bucket_duration(600, bucket_size_minutes=10) == "10-20 min"

    def test_none_returns_unknown(self):
        assert bucket_duration(None) == "unknown"

    def test_negative_returns_unknown(self):
        assert bucket_duration(-5) == "unknown"

    def test_float_seconds(self):
        # 330.7 seconds → 5-10 min bucket
        assert bucket_duration(330.7) == "5-10 min"


# ---------------------------------------------------------------------------
# date_only
# ---------------------------------------------------------------------------

class TestDateOnly:
    def test_datetime_with_time(self):
        dt = datetime(2024, 3, 15, 14, 30, 0, tzinfo=timezone.utc)
        result = date_only(dt)
        assert result == date(2024, 3, 15)

    def test_date_passthrough(self):
        d = date(2024, 3, 15)
        result = date_only(d)
        assert result == d

    def test_none_returns_none(self):
        assert date_only(None) is None

    def test_midnight_datetime(self):
        dt = datetime(2024, 1, 1, 0, 0, 0)
        assert date_only(dt) == date(2024, 1, 1)


# ---------------------------------------------------------------------------
# compute_equivalence_key
# ---------------------------------------------------------------------------

class TestComputeEquivalenceKey:
    def test_same_record_produces_same_key(self):
        record = {"gps_lat_gen": "12.9", "gps_lng_gen": "77.5", "duration_bucket": "5-10 min", "date": "2024-03-15"}
        qi = ["gps_lat_gen", "gps_lng_gen", "duration_bucket", "date"]
        assert compute_equivalence_key(record, qi) == compute_equivalence_key(record, qi)

    def test_different_records_produce_different_keys(self):
        r1 = {"gps_lat_gen": "12.9", "gps_lng_gen": "77.5", "duration_bucket": "5-10 min", "date": "2024-03-15"}
        r2 = {"gps_lat_gen": "13.0", "gps_lng_gen": "77.5", "duration_bucket": "5-10 min", "date": "2024-03-15"}
        qi = ["gps_lat_gen", "gps_lng_gen", "duration_bucket", "date"]
        assert compute_equivalence_key(r1, qi) != compute_equivalence_key(r2, qi)

    def test_returns_64_char_hex(self):
        record = {"a": "1", "b": "2"}
        key = compute_equivalence_key(record, ["a", "b"])
        assert len(key) == 64
        int(key, 16)  # validates it's valid hex

    def test_missing_field_uses_none_string(self):
        record = {"a": "1"}
        qi = ["a", "b"]
        # 'b' is missing — should use 'None' string
        key = compute_equivalence_key(record, qi)
        expected_raw = "a|b".split("|")  # sorted keys
        expected_raw_str = "|".join([str(record.get(k)) for k in sorted(qi)])
        expected = hashlib.sha256(expected_raw_str.encode("utf-8")).hexdigest()
        assert key == expected

    def test_key_order_is_alphabetical(self):
        """Field ordering in the key should be alphabetical (sorted), not insertion order."""
        r1 = {"z": "1", "a": "2"}
        r2 = {"a": "2", "z": "1"}
        qi = ["z", "a"]
        assert compute_equivalence_key(r1, qi) == compute_equivalence_key(r2, qi)

    def test_empty_quasi_identifiers(self):
        record = {"a": "1"}
        key = compute_equivalence_key(record, [])
        # sha256 of empty string
        assert key == hashlib.sha256(b"").hexdigest()
