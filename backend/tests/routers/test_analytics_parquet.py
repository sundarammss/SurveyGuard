"""
tests/routers/test_analytics_parquet.py — Router tests for the Parquet/DuckDB
analytics endpoints (auth gating, serialization, isolation from other
users' data by construction of the published files).
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import get_current_user
from app.database import Base, get_db
from app.models import User, Survey, Question, Response, Answer, AnalyticsOutbox
from app.services.analytics import export as ex
from app.services.analytics import service as sv
from main import app


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session, TestingSessionLocal
    finally:
        session.close()


@pytest.fixture()
def users(db_session):
    session, _ = db_session
    admin = User(name="Admin", email="admin1@t.org", password_hash="x" * 20, role="admin")
    session.add(admin)
    session.commit()
    session.refresh(admin)
    return admin


@pytest.fixture()
def client(db_session, users, monkeypatch, tmp_path):
    session, _factory = db_session
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "ANALYTICS_DATA_DIR", str(tmp_path / "analytics"))

    def override_get_db():
        try:
            yield session
        finally:
            pass

    def override_get_current_user():
        return session.merge(users)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _seed(session):
    survey = Survey(title="Ag survey", created_by=session.query(User).first().id)
    session.add(survey)
    session.flush()
    q = Question(survey_id=survey.id, text="Village income?", type="single_select", order=1)
    session.add(q)
    session.commit()
    r = Response(survey_id=survey.id)
    session.add(r)
    session.flush()
    session.add(Answer(response_id=r.id, question_id=q.id, value="low"))
    session.add(AnalyticsOutbox(response_id=r.id, survey_id=survey.id))
    session.commit()
    return survey.id, q.id


def test_status_reports_not_available_until_export(client, db_session):
    session, _ = db_session
    survey_id, _qid = _seed(session)
    resp = client.get(f"/api/analytics/parquet/status/{survey_id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["analytics_available"] is False
    assert body["outbox"] == {"pending": 1}


def test_summary_after_direct_publication(client, db_session):
    session, _ = db_session
    survey_id, qid = _seed(session)
    result = ex.publish_survey_tables(session, survey_id)
    assert result["answers_published"] == 1

    resp = client.get(f"/api/analytics/parquet/summary/{survey_id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["responses"] == 1 and body["answers"] == 1

    resp = client.get(f"/api/analytics/parquet/answer-distribution/{survey_id}/{qid}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["question_text"] == "Village income?"
    assert body["categories"] == [{"value": "low", "value_type": "choice", "count": 1}]

    resp = client.get(f"/api/analytics/parquet/missing/{survey_id}")
    assert resp.status_code == 200
    missing = resp.json()
    assert missing["total_responses"] == 1
    entry = missing["questions"][0]
    assert entry["missing_responses"] == 0

    resp = client.get(f"/api/analytics/parquet/status/{survey_id}")
    assert resp.status_code == 200
    assert resp.json()["analytics_available"] is True


def test_query_endpoint_404_without_published_data(client, db_session):
    session, _ = db_session
    survey_id, _qid = _seed(session)
    resp = client.get(f"/api/analytics/parquet/summary/{survey_id}")
    assert resp.status_code == 404


def test_deleted_survey_analytics_are_not_exposed(client, db_session):
    session, _ = db_session
    survey_id, qid = _seed(session)
    ex.publish_survey_tables(session, survey_id)
    session.delete(session.get(Survey, survey_id))
    session.commit()

    for path in (
        f"/api/analytics/parquet/status/{survey_id}",
        f"/api/analytics/parquet/summary/{survey_id}",
        f"/api/analytics/parquet/answer-distribution/{survey_id}/{qid}",
        f"/api/analytics/parquet/numeric-summary/{survey_id}/{qid}",
        f"/api/analytics/parquet/trend/{survey_id}",
        f"/api/analytics/parquet/missing/{survey_id}",
    ):
        assert client.get(path).status_code == 404, path


def test_export_endpoint_runs_bounded_batch(client, db_session, monkeypatch):
    session, _ = db_session
    survey_id, _qid = _seed(session)

    called = {}

    def fake_process(db=None, **kwargs):
        called["ok"] = True
        return {"claimed": 1}

    monkeypatch.setattr(sv, "process_pending_outbox", fake_process)
    resp = client.post("/api/analytics/parquet/export")
    assert resp.status_code == 200
    assert resp.json() == {"claimed": 1}
    assert called["ok"]
