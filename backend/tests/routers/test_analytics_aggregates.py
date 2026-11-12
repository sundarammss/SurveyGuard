"""
tests/routers/test_analytics_aggregates.py — Cross-tab and completion-overview
aggregates (DuckDB over published Parquet) behind /api/analytics/parquet.

Covers:
* completion_overview: fully/partial/untouched math, snapshot denominator
  (zero-answer submissions included), bucket labels
* cross_tabulation: pair counting, multi-select option explosion,
  missing/text/numeric exclusion, paired-response count
* router gating: 400 on same-question cross-tab, 404 without publication,
  404 for questions belonging to another survey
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
from app.services.analytics import queries as qy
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


def _seed_full(session):
    """Survey with 3 questions and 3 responses; returns ids."""
    survey = Survey(title="Ag survey", created_by=session.query(User).first().id)
    session.add(survey)
    session.flush()
    q_income = Question(survey_id=survey.id, text="Income?", type="single_select",
                        options_json='["low","high"]', order=1)
    q_irrig = Question(survey_id=survey.id, text="Irrigation?", type="single_select",
                       options_json='["yes","no"]', order=2)
    q_crops = Question(survey_id=survey.id, text="Crops?", type="multi_select",
                       options_json='["rice","corn"]', order=3)
    session.add_all([q_income, q_irrig, q_crops])
    session.flush()

    submissions = [
        {"income": "low", "irrigation": "yes", "crops": '["rice", "corn"]'},
        {"income": "high", "irrigation": "yes", "crops": '["rice"]'},
        {"income": "low", "irrigation": "", "crops": None},
    ]
    for data in submissions:
        r = Response(survey_id=survey.id)
        session.add(r)
        session.flush()
        session.add(Answer(response_id=r.id, question_id=q_income.id, value=data["income"]))
        session.add(Answer(response_id=r.id, question_id=q_irrig.id, value=data["irrigation"]))
        session.add(Answer(response_id=r.id, question_id=q_crops.id, value=data["crops"]))
        session.add(AnalyticsOutbox(response_id=r.id, survey_id=survey.id))
    session.commit()
    return {
        "survey_id": survey.id,
        "income": q_income.id,
        "irrigation": q_irrig.id,
        "crops": q_crops.id,
    }


def test_completion_overview_math(db_session, users):
    session, _ = db_session
    ids = _seed_full(session)
    ex.publish_survey_tables(session, ids["survey_id"])
    out = qy.completion_overview(ids["survey_id"])
    assert out["total_responses"] == 3
    assert out["questions"] == 3
    assert out["fully_completed"] == 2
    assert out["partial_completed"] == 1
    assert out["untouched"] == 0
    assert out["full_completion_rate"] == pytest.approx(66.7, abs=0.1)
    assert out["avg_answers_per_response"] == pytest.approx(7 / 3, abs=0.01)
    assert sum(b["count"] for b in out["buckets"]) == 3
    assert out["buckets"][0]["label"] == "No answers"
    assert out["buckets"][-1]["label"] == "100%"


def test_cross_tabulation_single_vs_single(db_session, users):
    session, _ = db_session
    ids = _seed_full(session)
    ex.publish_survey_tables(session, ids["survey_id"])
    out = qy.cross_tabulation(ids["survey_id"], ids["income"], ids["irrigation"])
    cells = {(c["row"], c["col"]): c["count"] for c in out["cells"]}
    assert cells == {("low", "yes"): 1, ("high", "yes"): 1}
    assert out["total_paired"] == 2      # blank irrigation answer excluded
    assert out["row_answered"] == 3
    assert out["col_answered"] == 2
    assert out["row_truncated"] is False and out["col_truncated"] is False


def test_cross_tabulation_multi_select_explodes_options(db_session, users):
    session, _ = db_session
    ids = _seed_full(session)
    ex.publish_survey_tables(session, ids["survey_id"])
    out = qy.cross_tabulation(ids["survey_id"], ids["crops"], ids["income"])
    cells = {(c["row"], c["col"]): c["count"] for c in out["cells"]}
    assert cells == {("rice", "low"): 1, ("corn", "low"): 1, ("rice", "high"): 1}
    assert out["total_paired"] == 2


def test_cross_tab_endpoint_roundtrip(client, db_session):
    session, _ = db_session
    ids = _seed_full(session)
    ex.publish_survey_tables(session, ids["survey_id"])
    resp = client.get(
        f"/api/analytics/parquet/cross-tab/{ids['survey_id']}"
        f"?row_question_id={ids['income']}&col_question_id={ids['irrigation']}"
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["row_question_text"] == "Income?"
    assert body["col_question_text"] == "Irrigation?"
    assert body["total_paired"] == 2


def test_cross_tab_endpoint_rejects_same_question(client, db_session):
    session, _ = db_session
    ids = _seed_full(session)
    ex.publish_survey_tables(session, ids["survey_id"])
    resp = client.get(
        f"/api/analytics/parquet/cross-tab/{ids['survey_id']}"
        f"?row_question_id={ids['income']}&col_question_id={ids['income']}"
    )
    assert resp.status_code == 400


def test_cross_tab_endpoint_rejects_foreign_question(client, db_session):
    session, _ = db_session
    ids = _seed_full(session)
    other = Survey(title="Other", created_by=session.query(User).first().id)
    session.add(other)
    session.flush()
    foreign = Question(survey_id=other.id, text="Foreign?", type="single_select", order=1)
    session.add(foreign)
    session.commit()
    ex.publish_survey_tables(session, ids["survey_id"])
    resp = client.get(
        f"/api/analytics/parquet/cross-tab/{ids['survey_id']}"
        f"?row_question_id={ids['income']}&col_question_id={foreign.id}"
    )
    assert resp.status_code == 404


def test_aggregate_endpoints_404_without_published_data(client, db_session):
    session, _ = db_session
    ids = _seed_full(session)
    assert client.get(f"/api/analytics/parquet/completion/{ids['survey_id']}").status_code == 404
    resp = client.get(
        f"/api/analytics/parquet/cross-tab/{ids['survey_id']}"
        f"?row_question_id={ids['income']}&col_question_id={ids['irrigation']}"
    )
    assert resp.status_code == 404


def test_completion_endpoint_roundtrip(client, db_session):
    session, _ = db_session
    ids = _seed_full(session)
    ex.publish_survey_tables(session, ids["survey_id"])
    resp = client.get(f"/api/analytics/parquet/completion/{ids['survey_id']}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_responses"] == 3
    assert len(body["buckets"]) == 6
