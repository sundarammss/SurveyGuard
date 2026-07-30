"""
Unit tests for synthetic clean data generator.
"""
import pytest
from app.services.fraud_detection.evaluation.synthetic_clean_data import (
    generate_clean_responses,
)
from app.services.fraud_detection.evaluation.injectors import MockQuestion


def test_generate_clean_responses_structure():
    mock_survey = type("MockSurvey", (), {
        "id": 1,
        "questions": [
            MockQuestion(id=1, text="Q1", type="single_select", options=["A", "B", "C"]),
            MockQuestion(id=2, text="Q2", type="single_select", options=["X", "Y", "Z"]),
        ]
    })()

    resps = generate_clean_responses(mock_survey, n_enumerators=3, n_responses_per_enumerator=5, seed=123)

    assert len(resps) == 15  # 3 * 5
    for r in resps:
        assert r.id is not None
        assert r.duration_seconds > 0
        assert r.gps_available is True
        assert len(r.answers) == 2


def test_generate_clean_responses_determinism():
    mock_survey = type("MockSurvey", (), {"id": 1, "questions": []})()

    resps1 = generate_clean_responses(mock_survey, n_enumerators=2, n_responses_per_enumerator=3, seed=99)
    resps2 = generate_clean_responses(mock_survey, n_enumerators=2, n_responses_per_enumerator=3, seed=99)

    assert len(resps1) == len(resps2)
    for r1, r2 in zip(resps1, resps2):
        assert r1.duration_seconds == r2.duration_seconds
        assert r1.gps_lat == r2.gps_lat
        assert r1.gps_lng == r2.gps_lng
        assert [a.value for a in r1.answers] == [a.value for a in r2.answers]
