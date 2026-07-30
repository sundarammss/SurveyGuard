"""
Unit tests for fraud detection feature engineering functions.
"""
import pytest
import numpy as np
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import User, Survey, Question, Response, Answer
from app.services.fraud_detection.features import (
    duration_zscore,
    gps_deviation,
    straightlining_score,
    jaccard_duplicate_similarity,
    peer_deviation,
)


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


def test_duration_zscore_cold_start_fallback(db):
    # Setup global population responses
    user1 = User(name="User 1", email="u1@test.com", password_hash="hash", role="enumerator")
    db.add(user1)
    db.flush()

    survey = Survey(title="Test Survey", created_by=user1.id)
    db.add(survey)
    db.flush()

    # Add 5 global responses (fewer than 10 for enumerator)
    for i in range(5):
        r = Response(
            survey_id=survey.id,
            enumerator_id=user1.id,
            total_duration_ms=10000 + i * 2000,
        )
        db.add(r)
    db.commit()

    # Cold-start fallback should be triggered (fewer than 10 for user1)
    z, used_fallback = duration_zscore(14000, user1.id, db)
    assert used_fallback is True
    assert isinstance(z, float)


def test_duration_zscore_enumerator_history(db):
    user = User(name="User Enum", email="enum@test.com", password_hash="hash", role="enumerator")
    db.add(user)
    db.flush()

    survey = Survey(title="Test Survey", created_by=user.id)
    db.add(survey)
    db.flush()

    # Add 12 responses for this enumerator
    for i in range(12):
        r = Response(
            survey_id=survey.id,
            enumerator_id=user.id,
            total_duration_ms=10000 + (i * 1000),
        )
        db.add(r)
    db.commit()

    z, used_fallback = duration_zscore(15500, user.id, db)
    assert used_fallback is False
    assert isinstance(z, float)


def test_gps_deviation_available_and_unavailable(db):
    user = User(name="User GPS", email="gps@test.com", password_hash="hash", role="enumerator")
    db.add(user)
    db.flush()

    survey = Survey(title="GPS Survey", created_by=user.id)
    db.add(survey)
    db.flush()

    # Add prior submissions around Bangalore (12.9716, 77.5946)
    r1 = Response(survey_id=survey.id, enumerator_id=user.id, gps_lat=12.9716, gps_lng=77.5946, gps_available=True)
    r2 = Response(survey_id=survey.id, enumerator_id=user.id, gps_lat=12.9720, gps_lng=77.5950, gps_available=True)
    db.add_all([r1, r2])
    db.commit()

    # Test gps_available=False -> None
    dev_none = gps_deviation(12.9716, 77.5946, user.id, db, gps_available=False)
    assert dev_none is None

    # Test missing coordinates -> None
    dev_missing = gps_deviation(None, 77.5946, user.id, db, gps_available=True)
    assert dev_missing is None

    # Test normal GPS deviation
    dev = gps_deviation(13.0000, 77.6000, user.id, db, gps_available=True)
    assert dev is not None
    assert dev > 0.0


def test_straightlining_score():
    # 4 MCQ answers, all same -> straightlining score = 1.0
    mcq_answers = [
        {"question_type": "single_select", "value": "Option A"},
        {"question_type": "single_select", "value": "Option A"},
        {"question_type": "single_select", "value": "Option A"},
        {"question_type": "single_select", "value": "Option A"},
    ]
    assert straightlining_score(mcq_answers) == 1.0

    # Free text excluded
    with_free_text = [
        {"question_type": "single_select", "value": "Option A"},
        {"question_type": "free_text", "value": "Detailed essay response here..."},
        {"question_type": "single_select", "value": "Option B"},
    ]
    # 2 MCQ answers (Option A and Option B), different -> 0.0
    assert straightlining_score(with_free_text) == 0.0

    # Edge case: only 1 MCQ answer -> 0.0
    single_mcq = [{"question_type": "single_select", "value": "Option A"}]
    assert straightlining_score(single_mcq) == 0.0


def test_jaccard_duplicate_similarity():
    this_ans = [{"question_id": 1, "value": "A"}, {"question_id": 2, "value": "B"}]
    other_ans_list = [
        [{"question_id": 1, "value": "A"}, {"question_id": 2, "value": "B"}],  # Exact match
        [{"question_id": 1, "value": "A"}, {"question_id": 2, "value": "C"}],  # Partial match
    ]
    sim = jaccard_duplicate_similarity(this_ans, other_ans_list)
    assert sim == 1.0


def test_peer_deviation(db):
    user1 = User(name="P1", email="p1@test.com", password_hash="h", role="enumerator")
    db.add(user1)
    db.flush()

    survey = Survey(title="Peer Survey", created_by=user1.id)
    db.add(survey)
    db.flush()

    q1 = Question(survey_id=survey.id, text="Q1", type="single_select", order=1)
    db.add(q1)
    db.flush()

    # Most peers choose "Option A"
    for _ in range(5):
        r = Response(survey_id=survey.id, enumerator_id=user1.id)
        db.add(r)
        db.flush()
        a = Answer(response_id=r.id, question_id=q1.id, value="Option A")
        db.add(a)
    db.commit()

    # Response choosing rare "Option B" should have higher peer deviation
    rare_resp = [{"question_id": q1.id, "value": "Option B"}]
    dev_rare = peer_deviation(rare_resp, survey.id, db)

    common_resp = [{"question_id": q1.id, "value": "Option A"}]
    dev_common = peer_deviation(common_resp, survey.id, db)

    assert dev_rare > dev_common
