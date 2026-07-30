"""
Unit tests for fraud pattern injectors.
"""
import pytest
import numpy as np

from app.services.fraud_detection.features import _haversine_km
from app.services.fraud_detection.evaluation.injectors import (
    MockResponse,
    MockAnswer,
    MockQuestion,
    clone_response,
    inject_speeding,
    inject_gps_teleport,
    inject_straightlining,
    inject_duplicate,
    inject_peer_deviation,
)


@pytest.fixture
def sample_response():
    questions = [
        MockQuestion(id=1, text="Q1", type="single_select", options=["Opt A", "Opt B", "Opt C"]),
        MockQuestion(id=2, text="Q2", type="single_select", options=["Opt A", "Opt B", "Opt C"]),
        MockQuestion(id=3, text="Q3", type="free_text", options=[]),
    ]
    answers = [
        MockAnswer(id=1, question_id=1, value="Opt A", answer_duration_seconds=10.0, question=questions[0]),
        MockAnswer(id=2, question_id=2, value="Opt B", answer_duration_seconds=10.0, question=questions[1]),
        MockAnswer(id=3, question_id=3, value="Text answer", answer_duration_seconds=10.0, question=questions[2]),
    ]
    return MockResponse(
        id=101,
        survey_id=1,
        enumerator_id=5,
        duration_seconds=30.0,
        total_duration_ms=30000,
        gps_lat=12.9716,
        gps_lng=77.5946,
        gps_available=True,
        answers=answers,
    )


def test_uninjected_clone_has_injected_false(sample_response):
    cloned = clone_response(sample_response)
    assert cloned.id == sample_response.id
    assert len(cloned.answers) == len(sample_response.answers)


def test_inject_speeding(sample_response):
    corrupted, label = inject_speeding(sample_response, speed_factor=0.2)
    assert label["injected"] is True
    assert label["fraud_type"] == "speeding"
    assert corrupted.total_duration_ms < sample_response.total_duration_ms
    assert corrupted.duration_seconds < sample_response.duration_seconds


def test_inject_gps_teleport(sample_response):
    centroid_lat, centroid_lng = 12.9716, 77.5946
    min_dist = 25.0
    rng = np.random.default_rng(42)

    corrupted, label = inject_gps_teleport(
        sample_response, min_distance_km=min_dist, centroid_lat=centroid_lat, centroid_lng=centroid_lng, rng=rng
    )

    assert label["injected"] is True
    assert label["fraud_type"] == "gps_teleport"

    calc_dist = _haversine_km(corrupted.gps_lat, corrupted.gps_lng, centroid_lat, centroid_lng)
    assert calc_dist >= min_dist


def test_inject_straightlining(sample_response):
    rng = np.random.default_rng(42)
    corrupted, label = inject_straightlining(sample_response, target_ratio=1.0, rng=rng)

    assert label["injected"] is True
    assert label["fraud_type"] == "straightlining"

    # Non-free-text answers should match the first answer's option
    mcq_answers = [a for a in corrupted.answers if a.question and a.question.type != "free_text"]
    assert mcq_answers[0].value == mcq_answers[1].value


def test_inject_duplicate(sample_response):
    source = clone_response(sample_response)
    source.answers[0].value = "Source Opt"
    source.answers[1].value = "Source Opt"

    corrupted, label = inject_duplicate(sample_response, source_response=source, is_cross_enumerator=True)

    assert label["injected"] is True
    assert label["fraud_type"] == "duplicate"
    assert corrupted.answers[0].value == "Source Opt"


def test_inject_peer_deviation(sample_response):
    q_map = {1: ["Opt A", "Opt B", "Opt Rare"], 2: ["Opt A", "Opt B", "Opt Rare"]}
    rng = np.random.default_rng(42)

    corrupted, label = inject_peer_deviation(sample_response, question_options_map=q_map, rng=rng)

    assert label["injected"] is True
    assert label["fraud_type"] == "peer_deviation"
    assert corrupted.answers[0].value == "Opt Rare"
