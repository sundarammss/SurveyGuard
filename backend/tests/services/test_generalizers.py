"""
tests/services/test_generalizers.py

Tests for the pure generalizer functions: GPS, duration buckets, date-only,
numeric bucketing, and equivalence key computation.
"""
from __future__ import annotations

import pytest
from datetime import datetime, date

from app.services.anonymization.generalizers import (
    generalize_gps,
    bucket_duration,
    date_only,
    bucket_numeric,
    compute_equivalence_key,
)


# ---------------------------------------------------------------------------
# generalize_gps
# ---------------------------------------------------------------------------

class TestGeneralizeGPS:
    def test_precision_1_rounds_down(self):
        lat, lon = generalize_gps(13.067, 80.237, precision=1)
        assert lat == 13.0
        assert lon == 80.2

    def test_precision_0_rounds_to_degree(self):
        lat, lon = generalize_gps(13.9, 80.9, precision=0)
        assert lat == 13.0
        assert lon == 80.0

    def test_precision_2(self):
        lat, lon = generalize_gps(13.067, 80.237, precision=2)
        assert lat == pytest.approx(13.06)
        assert lon == pytest.approx(80.23)

    def test_none_lat_returns_none_tuple(self):
        assert generalize_gps(None, 80.237) == (None, None)

    def test_none_lon_returns_none_tuple(self):
        assert generalize_gps(13.067, None) == (None, None)

    def test_both_none(self):
        assert generalize_gps(None, None) == (None, None)

    def test_negative_coordinates(self):
        # floor(-77.1 * 10) / 10 = floor(-771) / 10 = -771/10 = -77.1 (exactly)
        # floor(-12.5 * 10) / 10 = floor(-125.0) / 10 = -12.5
        lat, lon = generalize_gps(-12.5, -77.1, precision=1)
        assert lat == -12.5
        assert lon == pytest.approx(-77.1)

    def test_negative_fractional_coordinates(self):
        # floor(-12.56 * 10) / 10 = floor(-125.6) / 10 = -126/10 = -12.6
        lat, lon = generalize_gps(-12.56, -77.16, precision=1)
        assert lat == -12.6
        assert lon == pytest.approx(-77.2)


    def test_zero_coordinates(self):
        lat, lon = generalize_gps(0.0, 0.0, precision=1)
        assert lat == 0.0
        assert lon == 0.0

    def test_exact_boundary(self):
        lat, lon = generalize_gps(10.0, 20.0, precision=1)
        assert lat == 10.0
        assert lon == 20.0

    def test_string_inputs(self):
        lat, lon = generalize_gps("13.067", "80.237", precision=1)
        assert lat == 13.0
        assert lon == 80.2

    def test_invalid_string_inputs(self):
        assert generalize_gps("abc", "80.237") == (None, None)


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
        assert bucket_duration(7200) == "120-125 min"

    def test_custom_bucket_size(self):
        assert bucket_duration(660, bucket_size_minutes=15) == "0-15 min"

    def test_none_returns_unknown(self):
        assert bucket_duration(None) == "unknown"

    def test_negative_returns_unknown(self):
        assert bucket_duration(-1) == "unknown"

    def test_float_seconds(self):
        assert bucket_duration(299.9) == "0-5 min"

    # NEW: string-typed numeric values (from JSON-deserialized dataset rows)
    def test_string_integer(self):
        assert bucket_duration("300") == "5-10 min"

    def test_string_float(self):
        assert bucket_duration("299.5") == "0-5 min"

    def test_non_numeric_string(self):
        assert bucket_duration("fast") == "unknown"

    def test_empty_string(self):
        assert bucket_duration("") == "unknown"


# ---------------------------------------------------------------------------
# date_only
# ---------------------------------------------------------------------------

class TestDateOnly:
    def test_datetime_with_time(self):
        dt = datetime(2024, 6, 15, 14, 30, 0)
        assert date_only(dt) == date(2024, 6, 15)

    def test_date_passthrough(self):
        d = date(2024, 6, 15)
        assert date_only(d) == d

    def test_none_returns_none(self):
        assert date_only(None) is None

    def test_midnight_datetime(self):
        dt = datetime(2024, 1, 1, 0, 0, 0)
        assert date_only(dt) == date(2024, 1, 1)

    # NEW: ISO string inputs (from JSON-serialized dataset rows)
    def test_iso_date_string(self):
        assert date_only("2024-06-15") == date(2024, 6, 15)

    def test_iso_datetime_string(self):
        assert date_only("2024-06-15T14:30:00") == date(2024, 6, 15)

    def test_iso_datetime_with_microseconds(self):
        assert date_only("2024-06-15T14:30:00.123456") == date(2024, 6, 15)

    def test_iso_datetime_with_timezone(self):
        result = date_only("2024-06-15T14:30:00+05:30")
        assert result == date(2024, 6, 15)

    def test_invalid_string_returns_none(self):
        assert date_only("not-a-date") is None

    def test_empty_string_returns_none(self):
        assert date_only("") is None


# ---------------------------------------------------------------------------
# bucket_numeric  (NEW)
# ---------------------------------------------------------------------------

class TestBucketNumeric:
    def test_age_20s(self):
        assert bucket_numeric(25, bucket_size=10) == "20-30"

    def test_age_0(self):
        assert bucket_numeric(0, bucket_size=10) == "0-10"

    def test_age_exactly_on_boundary(self):
        assert bucket_numeric(30, bucket_size=10) == "30-40"

    def test_large_value(self):
        assert bucket_numeric(150, bucket_size=10) == "150-160"

    def test_negative_value(self):
        assert bucket_numeric(-5, bucket_size=10) == "-10-0"

    def test_float_value(self):
        assert bucket_numeric(25.9, bucket_size=10) == "20-30"

    def test_string_value(self):
        assert bucket_numeric("25", bucket_size=10) == "20-30"

    def test_none_returns_unknown(self):
        assert bucket_numeric(None) == "unknown"

    def test_non_numeric_string(self):
        assert bucket_numeric("old") == "unknown"

    def test_custom_bucket_size(self):
        assert bucket_numeric(25, bucket_size=5) == "25-30"

    def test_income_range(self):
        assert bucket_numeric(75000, bucket_size=10000) == "70000-80000"


# ---------------------------------------------------------------------------
# compute_equivalence_key
# ---------------------------------------------------------------------------

class TestComputeEquivalenceKey:
    def test_same_record_produces_same_key(self):
        record = {"gps_lat_gen": "13.0", "duration_bucket": "0-5 min", "date": "2024-01-01"}
        qi = ["gps_lat_gen", "duration_bucket", "date"]
        assert compute_equivalence_key(record, qi) == compute_equivalence_key(record, qi)

    def test_different_records_produce_different_keys(self):
        record1 = {"gps_lat_gen": "13.0", "duration_bucket": "0-5 min"}
        record2 = {"gps_lat_gen": "14.0", "duration_bucket": "0-5 min"}
        qi = ["gps_lat_gen", "duration_bucket"]
        assert compute_equivalence_key(record1, qi) != compute_equivalence_key(record2, qi)

    def test_returns_64_char_hex(self):
        result = compute_equivalence_key({"a": "1"}, ["a"])
        assert len(result) == 64
        assert all(c in "0123456789abcdef" for c in result)

    def test_missing_field_uses_none_string(self):
        record = {"a": "1"}
        k1 = compute_equivalence_key(record, ["a", "b"])
        k2 = compute_equivalence_key({**record, "b": "None"}, ["a", "b"])
        assert k1 == k2

    def test_key_order_is_alphabetical(self):
        record = {"z": "1", "a": "2"}
        k1 = compute_equivalence_key(record, ["z", "a"])
        k2 = compute_equivalence_key(record, ["a", "z"])
        assert k1 == k2

    def test_empty_quasi_identifiers(self):
        result = compute_equivalence_key({}, [])
        assert len(result) == 64
