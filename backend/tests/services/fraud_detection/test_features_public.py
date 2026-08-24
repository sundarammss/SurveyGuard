"""
tests/services/fraud_detection/test_features_public.py

Tests that all fraud-detection features correctly handle public responses
where enumerator_id=None.
"""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch
from typing import Optional

from app.services.fraud_detection.features import (
    duration_zscore,
    gps_deviation,
    straightlining_score,
    jaccard_duplicate_similarity,
    peer_deviation,
)


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _make_answer(question_id: int, value: str, q_type: str = "single_select"):
    """Build a minimal Answer-like object."""
    ans = MagicMock()
    ans.question_id = question_id
    ans.value = value
    q = MagicMock()
    q.type = q_type
    ans.question = q
    return ans


def _make_response(
    rid: int,
    enumerator_id: Optional[int],
    total_duration_ms: Optional[int] = 30_000,
    gps_lat: Optional[float] = None,
    gps_lng: Optional[float] = None,
    answers=None,
):
    r = MagicMock()
    r.id = rid
    r.enumerator_id = enumerator_id
    r.total_duration_ms = total_duration_ms
    r.duration_seconds = None
    r.gps_lat = gps_lat
    r.gps_lng = gps_lng
    r.gps_available = gps_lat is not None
    r.answers = answers or []
    return r


# ─── duration_zscore with None enumerator_id ──────────────────────────────────

class TestDurationZscorePublicResponse:
    def test_returns_global_fallback_when_enumerator_id_none(self):
        """A public response (enumerator_id=None) should get the global z-score."""
        population = [
            _make_response(i, enumerator_id=1, total_duration_ms=30_000)
            for i in range(1, 12)  # 10 enumerator-1 responses
        ]
        # Public response: 30s, same as population mean → should be ~0
        zscore, used_fallback = duration_zscore(
            response_duration_ms=30_000,
            enumerator_id=None,
            population_responses=population,
            response_id=99,
        )
        assert used_fallback is True, "Should use global fallback for public responses"
        assert zscore is not None
        assert abs(zscore) < 1.0, "On-mean response should have low z-score"

    def test_returns_zero_when_no_population_data(self):
        zscore, used_fallback = duration_zscore(
            response_duration_ms=10_000,
            enumerator_id=None,
            population_responses=[],
        )
        # Less than 2 global durations → returns 0.0, True
        assert used_fallback is True
        assert zscore == 0.0

    def test_does_not_query_enumerator_history_when_none(self):
        """When enumerator_id=None, no enumerator-history path should execute.

        Verified by calling with session=None and population_responses=[] — if the
        enumerator path ran, it would crash on a SQL query.  The global fallback
        (which needs < 2 points) returns (0.0, True) safely.
        """
        zscore, used_fallback = duration_zscore(
            response_duration_ms=5_000,
            enumerator_id=None,
            session=None,
            population_responses=[],
        )
        assert zscore == 0.0

    def test_very_fast_public_response_has_negative_zscore(self):
        """A very fast public response should score below the population mean."""
        # Population needs VARIATION so std != 0, otherwise z-score is 0 by definition.
        # Mix of 9 responses at 60s and 1 at 30s gives mean ~57s, std ~9s.
        population = [
            _make_response(i, enumerator_id=1, total_duration_ms=60_000)
            for i in range(1, 10)  # 9 at 60s
        ] + [
            _make_response(10, enumerator_id=2, total_duration_ms=30_000),  # 1 at 30s
        ]
        zscore, _ = duration_zscore(
            response_duration_ms=1_000,  # much faster than ~57s mean
            enumerator_id=None,
            population_responses=population,
            response_id=99,
        )
        assert zscore is not None
        assert zscore < 0, "Fast completion should be below-mean (negative z-score)"


# ─── gps_deviation with None enumerator_id ────────────────────────────────────

class TestGPSDeviationPublicResponse:
    def test_returns_none_when_enumerator_id_is_none(self):
        """Public responses with GPS data: return None because no enumerator centroid exists."""
        result = gps_deviation(
            gps_lat=12.9716,
            gps_lon=77.5946,
            enumerator_id=None,
            gps_available=True,
            population_responses=[
                _make_response(1, enumerator_id=1, gps_lat=12.9700, gps_lng=77.5900),
            ],
        )
        assert result is None, "GPS deviation should be None for public (enumerator_id=None) responses"

    def test_returns_none_when_gps_unavailable(self):
        result = gps_deviation(
            gps_lat=None,
            gps_lon=None,
            enumerator_id=None,
            gps_available=False,
        )
        assert result is None

    def test_normal_enumerator_response_still_works(self):
        """Sanity check: enumerator responses still get centroid distance."""
        population = [
            _make_response(1, enumerator_id=1, gps_lat=12.97, gps_lng=77.59),
            _make_response(2, enumerator_id=1, gps_lat=12.97, gps_lng=77.59),
        ]
        result = gps_deviation(
            gps_lat=13.00,
            gps_lon=77.60,
            enumerator_id=1,
            gps_available=True,
            population_responses=population,
            response_id=99,
        )
        assert result is not None
        assert result >= 0


# ─── Feature matrix handles all-None GPS column ───────────────────────────────

class TestFeatureMatrixPublicBatch:
    def test_build_feature_matrix_with_public_responses(self):
        """build_feature_matrix should not raise when a batch contains public responses."""
        from app.services.fraud_detection.model import build_feature_matrix, FEATURE_COLUMNS

        ans1 = _make_answer(1, "A")
        ans2 = _make_answer(2, "B")

        public_response = _make_response(
            rid=101,
            enumerator_id=None,
            total_duration_ms=15_000,
            answers=[ans1, ans2],
        )
        public_response.survey_id = 1

        enum_response = _make_response(
            rid=102,
            enumerator_id=5,
            total_duration_ms=20_000,
            answers=[ans1, ans2],
        )
        enum_response.survey_id = 1

        responses = [public_response, enum_response]

        df = build_feature_matrix(responses, session=None)

        assert not df.empty
        assert list(df.columns) == FEATURE_COLUMNS
        # No NaN remaining after imputation
        assert not df.isnull().any().any()
        # gps_deviation is None for public → imputed to 0.0 (all-None column)
        assert df.loc[101, "gps_deviation"] == 0.0


# ─── jaccard_duplicate_similarity covers public responses ─────────────────────

class TestJaccardPublicResponse:
    def test_jaccard_compares_against_all_survey_responses(self):
        """Jaccard works correctly when comparing answer sets."""
        this_answers = [{"question_id": 1, "value": "X"}, {"question_id": 2, "value": "Y"}]
        other_answers_list = [{"question_id": 1, "value": "X"}, {"question_id": 2, "value": "Y"}]  # identical answers

        sim = jaccard_duplicate_similarity(this_answers, [other_answers_list])
        assert sim == 1.0, "Identical answer sets should yield Jaccard=1.0"


    def test_jaccard_zero_when_no_other_responses(self):
        this_answers = [_make_answer(1, "A")]
        sim = jaccard_duplicate_similarity(this_answers, [])
        assert sim == 0.0
