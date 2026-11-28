"""
tests/routers/test_public_survey.py — Public survey endpoint tests (unauthenticated).

Full happy-path + rejection paths:
  - GET survey by token: success, closed, expired, limit_reached, not_found
  - POST response: success, re-validation at submit time
"""
from __future__ import annotations

from unittest.mock import patch

import secrets as sec
from datetime import datetime, timezone, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.models import User, Survey, Question, SurveyCollector, Response
from main import app

SQLITE_URL = "sqlite:///:memory:"


@pytest.fixture()
def db_session():
    engine = create_engine(
        SQLITE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db

    with patch("app.services.fraud_detection.tasks.score_new_response.delay"), \
         patch("app.services.analytics.tasks.export_analytics_batch.delay"), \
         TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()


# ─── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture()
def admin(db_session):
    u = User(name="Admin", email="admin@pub.test", password_hash="x", role="admin")
    db_session.add(u)
    db_session.commit()
    db_session.refresh(u)
    return u


@pytest.fixture()
def survey_with_questions(db_session, admin):
    survey = Survey(title="Public Survey", created_by=admin.id, is_active=True)
    db_session.add(survey)
    db_session.flush()

    q1 = Question(
        survey_id=survey.id,
        text="How satisfied are you?",
        type="single_select",
        options_json='["Very", "Somewhat", "Not at all"]',
        order=0,
    )
    q2 = Question(
        survey_id=survey.id,
        text="Any comments?",
        type="free_text",
        order=1,
    )
    db_session.add_all([q1, q2])
    db_session.commit()
    db_session.refresh(survey)
    return survey, q1, q2


def _make_collector(db_session, survey_id, admin_id, **kwargs) -> SurveyCollector:
    token = sec.token_urlsafe(32)
    coll = SurveyCollector(
        survey_id=survey_id,
        collector_type="public_link",
        status=kwargs.get("status", "active"),
        public_token=kwargs.get("public_token", token),
        response_limit=kwargs.get("response_limit", None),
        expires_at=kwargs.get("expires_at", None),
        created_at=datetime.now(timezone.utc),
        created_by=admin_id,
    )
    db_session.add(coll)
    db_session.commit()
    db_session.refresh(coll)
    return coll


# ─── GET survey ───────────────────────────────────────────────────────────────

class TestGetPublicSurvey:
    def test_returns_survey_with_questions(self, client, survey_with_questions, admin, db_session):
        survey, q1, q2 = survey_with_questions
        coll = _make_collector(db_session, survey.id, admin.id)

        resp = client.get(f"/api/public/surveys/{coll.public_token}")
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["id"] == survey.id
        assert data["title"] == "Public Survey"
        assert len(data["questions"]) == 2
        q_texts = [q["text"] for q in data["questions"]]
        assert "How satisfied are you?" in q_texts

    def test_returns_404_for_bad_token(self, client):
        resp = client.get("/api/public/surveys/definitely-not-a-real-token")
        assert resp.status_code == 404
        assert resp.json()["detail"]["code"] == "not_found"

    def test_returns_410_for_closed_collector(self, client, survey_with_questions, admin, db_session):
        survey, _, _ = survey_with_questions
        coll = _make_collector(db_session, survey.id, admin.id, status="closed")

        resp = client.get(f"/api/public/surveys/{coll.public_token}")
        assert resp.status_code == 410
        assert resp.json()["detail"]["code"] == "closed"

    def test_returns_410_for_expired_collector(self, client, survey_with_questions, admin, db_session):
        survey, _, _ = survey_with_questions
        past = datetime.now(timezone.utc) - timedelta(days=1)
        coll = _make_collector(db_session, survey.id, admin.id, expires_at=past)

        resp = client.get(f"/api/public/surveys/{coll.public_token}")
        assert resp.status_code == 410
        assert resp.json()["detail"]["code"] == "expired"

    def test_returns_410_when_limit_reached(self, client, survey_with_questions, admin, db_session):
        survey, q1, _ = survey_with_questions
        coll = _make_collector(db_session, survey.id, admin.id, response_limit=1)

        # Add one response to hit the limit
        db_session.add(Response(
            survey_id=survey.id,
            enumerator_id=None,
            collector_id=coll.id,
            gps_available=False,
        ))
        db_session.commit()

        resp = client.get(f"/api/public/surveys/{coll.public_token}")
        assert resp.status_code == 410
        assert resp.json()["detail"]["code"] == "limit_reached"


# ─── POST response ────────────────────────────────────────────────────────────

class TestSubmitPublicResponse:
    def test_successful_submission(self, client, survey_with_questions, admin, db_session):
        survey, q1, q2 = survey_with_questions
        coll = _make_collector(db_session, survey.id, admin.id)

        payload = {
            "answers": [
                {"question_id": q1.id, "value": "Very", "answer_duration_seconds": 3.0},
                {"question_id": q2.id, "value": "Great survey!", "answer_duration_seconds": 10.0},
            ],
            "total_duration_ms": 13000,
            "duration_seconds": 13.0,
            "respondent_session_id": "abc123-session-uuid",
            "gps_available": False,
        }
        resp = client.post(f"/api/public/surveys/{coll.public_token}/responses", json=payload)
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert "id" in data
        assert "submitted_at" in data

        # Verify DB row
        db_session.expire_all()
        stored = db_session.query(Response).filter_by(id=data["id"]).first()
        assert stored is not None
        assert stored.enumerator_id is None          # no enumerator for public responses
        assert stored.collector_id == coll.id
        assert stored.respondent_session_id == "abc123-session-uuid"
        assert len(stored.answers) == 2

    def test_submission_with_question_timings(self, client, survey_with_questions, admin, db_session):
        survey, q1, q2 = survey_with_questions
        coll = _make_collector(db_session, survey.id, admin.id)

        payload = {
            "answers": [{"question_id": q1.id, "value": "Somewhat", "answer_duration_seconds": 5.0}],
            "total_duration_ms": 5000,
            "question_timings": [{"question_id": q1.id, "duration_ms": 5000.0}],
        }
        resp = client.post(f"/api/public/surveys/{coll.public_token}/responses", json=payload)
        assert resp.status_code == 201

        db_session.expire_all()
        stored = db_session.query(Response).filter_by(id=resp.json()["id"]).first()
        assert stored.question_timings_json is not None

    def test_rejects_submission_to_closed_collector(self, client, survey_with_questions, admin, db_session):
        survey, q1, _ = survey_with_questions
        coll = _make_collector(db_session, survey.id, admin.id, status="closed")

        payload = {"answers": [{"question_id": q1.id, "value": "Very", "answer_duration_seconds": 2.0}]}
        resp = client.post(f"/api/public/surveys/{coll.public_token}/responses", json=payload)
        assert resp.status_code == 410
        assert resp.json()["detail"]["code"] == "closed"

    def test_rejects_submission_past_limit(self, client, survey_with_questions, admin, db_session):
        survey, q1, _ = survey_with_questions
        coll = _make_collector(db_session, survey.id, admin.id, response_limit=1)

        # Pre-fill the limit
        db_session.add(Response(
            survey_id=survey.id, enumerator_id=None, collector_id=coll.id, gps_available=False
        ))
        db_session.commit()

        payload = {"answers": [{"question_id": q1.id, "value": "Somewhat", "answer_duration_seconds": 2.0}]}
        resp = client.post(f"/api/public/surveys/{coll.public_token}/responses", json=payload)
        assert resp.status_code == 410
        assert resp.json()["detail"]["code"] == "limit_reached"

    def test_rejects_submission_to_bad_token(self, client):
        payload = {"answers": [{"question_id": 1, "value": "X", "answer_duration_seconds": 1.0}]}
        resp = client.post("/api/public/surveys/not-a-real-token/responses", json=payload)
        assert resp.status_code == 404
