"""
Integration test for IsolationForest training and scoring on synthetic responses.
"""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import User, Survey, Question, Response, Answer, FraudScore
from app.services.fraud_detection.model import (
    build_feature_matrix,
    train_isolation_forest,
    score_responses,
)
from app.services.fraud_detection.tasks import retrain_fraud_model, score_new_response


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


def test_isolation_forest_flags_anomalous_responses(db):
    # Setup 2 enumerators and 1 survey with 5 questions
    enum1 = User(name="Enum Normal", email="norm@test.com", password_hash="h", role="enumerator")
    enum2 = User(name="Enum Suspect", email="sus@test.com", password_hash="h", role="enumerator")
    db.add_all([enum1, enum2])
    db.flush()

    survey = Survey(title="Fraud Test Survey", created_by=enum1.id)
    db.add(survey)
    db.flush()

    questions = []
    for i in range(5):
        q = Question(survey_id=survey.id, text=f"Question {i+1}", type="single_select", order=i)
        questions.append(q)
        db.add(q)
    db.flush()

    # Create 18 normal responses for enum1 (normal speed: 45s, normal GPS: 12.97, 77.59, varied answers)
    normal_responses = []
    for k in range(18):
        r = Response(
            survey_id=survey.id,
            enumerator_id=enum1.id,
            duration_seconds=45.0 + (k % 5),
            total_duration_ms=45000 + (k % 5) * 1000,
            gps_lat=12.9716 + (k * 0.0001),
            gps_lng=77.5946 + (k * 0.0001),
            gps_available=True,
        )
        db.add(r)
        db.flush()
        normal_responses.append(r)

        # Varied answers
        for q in questions:
            ans_val = f"Option {(q.id + k) % 3 + 1}"
            a = Answer(response_id=r.id, question_id=q.id, value=ans_val)
            db.add(a)

    # Create 2 deliberately anomalous responses for enum2:
    # Anomaly 1: Super fast (2 seconds), 100% straightlining (Option A for all)
    anom1 = Response(
        survey_id=survey.id,
        enumerator_id=enum2.id,
        duration_seconds=2.0,
        total_duration_ms=2000,
        gps_lat=12.9716,
        gps_lng=77.5946,
        gps_available=True,
    )
    db.add(anom1)
    db.flush()

    for q in questions:
        a = Answer(response_id=anom1.id, question_id=q.id, value="Option A")
        db.add(a)

    # Anomaly 2: GPS teleports 500km away (25.0000, 85.0000)
    anom2 = Response(
        survey_id=survey.id,
        enumerator_id=enum2.id,
        duration_seconds=40.0,
        total_duration_ms=40000,
        gps_lat=25.0000,
        gps_lng=85.0000,
        gps_available=True,
    )
    db.add(anom2)
    db.flush()

    for q in questions:
        a = Answer(response_id=anom2.id, question_id=q.id, value="Option A")
        db.add(a)

    db.commit()

    # Build matrix and fit IsolationForest
    all_responses = normal_responses + [anom1, anom2]
    df = build_feature_matrix(all_responses, db)
    assert len(df) == 20

    model = train_isolation_forest(df)
    scores = score_responses(model, df)

    # Verify score results
    normal_avg_score = scores.loc[[r.id for r in normal_responses]].mean()
    anom1_score = scores.loc[anom1.id]
    anom2_score = scores.loc[anom2.id]

    # Anomalous responses must receive lower score_samples output (more anomalous) than normal average
    assert anom1_score < normal_avg_score
    assert anom2_score < normal_avg_score
