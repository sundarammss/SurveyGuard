"""
tests/routers/test_collectors.py — Collector CRUD endpoint tests.

Uses in-memory SQLite with FastAPI TestClient, overriding
get_db and get_current_user the same way as test_datasets_router.py.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker

from app.auth import get_current_user, require_role
from app.database import Base, get_db
from app.models import User, Survey, SurveyCollector, Response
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
def admin_user(db_session):
    user = User(name="Admin", email="admin@test.org", password_hash="x", role="admin")
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def survey(db_session, admin_user):
    s = Survey(title="Test Survey", created_by=admin_user.id, is_active=True)
    db_session.add(s)
    db_session.commit()
    db_session.refresh(s)
    return s


@pytest.fixture()
def client(db_session, admin_user):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    def override_current_user():
        return db_session.merge(admin_user)

    def override_require_admin():
        return db_session.merge(admin_user)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_current_user
    # Override the role-checking dependency factory result
    app.dependency_overrides[require_role("admin")] = override_require_admin

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()


# ─── Create ───────────────────────────────────────────────────────────────────

class TestCreateCollector:
    def test_create_public_link_collector(self, client, survey):
        resp = client.post(
            f"/api/surveys/{survey.id}/collectors",
            json={"collector_type": "public_link"},
        )
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["collector_type"] == "public_link"
        assert data["status"] == "active"
        assert data["public_token"] is not None
        assert len(data["public_token"]) >= 32
        assert data["shareable_url"] is not None
        assert data["public_token"] in data["shareable_url"]

    def test_create_enumerator_app_collector(self, client, survey):
        resp = client.post(
            f"/api/surveys/{survey.id}/collectors",
            json={"collector_type": "enumerator_app"},
        )
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["collector_type"] == "enumerator_app"
        assert data["public_token"] is None
        assert data["shareable_url"] is None

    def test_create_with_response_limit(self, client, survey):
        resp = client.post(
            f"/api/surveys/{survey.id}/collectors",
            json={"collector_type": "public_link", "response_limit": 100},
        )
        assert resp.status_code == 201
        assert resp.json()["response_limit"] == 100

    def test_create_invalid_type(self, client, survey):
        resp = client.post(
            f"/api/surveys/{survey.id}/collectors",
            json={"collector_type": "invalid_type"},
        )
        assert resp.status_code == 422

    def test_create_survey_not_found(self, client):
        resp = client.post(
            "/api/surveys/99999/collectors",
            json={"collector_type": "public_link"},
        )
        assert resp.status_code == 404


# ─── List ─────────────────────────────────────────────────────────────────────

class TestListCollectors:
    def test_list_returns_all_collectors(self, client, survey, db_session, admin_user):
        # Create two collectors directly in DB
        for ct in ("enumerator_app", "public_link"):
            import secrets
            db_session.add(SurveyCollector(
                survey_id=survey.id,
                collector_type=ct,
                status="active",
                public_token=secrets.token_urlsafe(16) if ct == "public_link" else None,
                created_by=admin_user.id,
            ))
        db_session.commit()

        resp = client.get(f"/api/surveys/{survey.id}/collectors")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        types = {c["collector_type"] for c in data}
        assert types == {"enumerator_app", "public_link"}

    def test_list_includes_response_count(self, client, survey, db_session, admin_user):
        import secrets as sec
        from datetime import datetime, timezone
        coll = SurveyCollector(
            survey_id=survey.id,
            collector_type="public_link",
            status="active",
            public_token=sec.token_urlsafe(16),
            created_at=datetime.now(timezone.utc),
            created_by=admin_user.id,
        )
        db_session.add(coll)
        db_session.flush()
        # Create 3 responses attached to this collector
        for _ in range(3):
            db_session.add(Response(
                survey_id=survey.id,
                enumerator_id=None,
                collector_id=coll.id,
                gps_available=False,
            ))
        db_session.commit()

        resp = client.get(f"/api/surveys/{survey.id}/collectors")
        assert resp.status_code == 200
        pl_collector = next(c for c in resp.json() if c["collector_type"] == "public_link")
        assert pl_collector["response_count"] == 3


# ─── Update ───────────────────────────────────────────────────────────────────

class TestUpdateCollector:
    def test_close_collector(self, client, survey, db_session, admin_user):
        import secrets as sec
        from datetime import datetime, timezone
        coll = SurveyCollector(
            survey_id=survey.id,
            collector_type="public_link",
            status="active",
            public_token=sec.token_urlsafe(16),
            created_at=datetime.now(timezone.utc),
            created_by=admin_user.id,
        )
        db_session.add(coll)
        db_session.commit()

        resp = client.patch(f"/api/collectors/{coll.id}", json={"status": "closed"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "closed"

    def test_update_response_limit(self, client, survey, db_session, admin_user):
        import secrets as sec
        from datetime import datetime, timezone
        coll = SurveyCollector(
            survey_id=survey.id,
            collector_type="public_link",
            status="active",
            public_token=sec.token_urlsafe(16),
            created_at=datetime.now(timezone.utc),
            created_by=admin_user.id,
        )
        db_session.add(coll)
        db_session.commit()

        resp = client.patch(f"/api/collectors/{coll.id}", json={"response_limit": 50})
        assert resp.status_code == 200
        assert resp.json()["response_limit"] == 50

    def test_invalid_status(self, client, survey, db_session, admin_user):
        import secrets as sec
        from datetime import datetime, timezone
        coll = SurveyCollector(
            survey_id=survey.id,
            collector_type="public_link",
            status="active",
            public_token=sec.token_urlsafe(16),
            created_at=datetime.now(timezone.utc),
            created_by=admin_user.id,
        )
        db_session.add(coll)
        db_session.commit()

        resp = client.patch(f"/api/collectors/{coll.id}", json={"status": "badstatus"})
        assert resp.status_code == 422


# ─── Delete ───────────────────────────────────────────────────────────────────

class TestDeleteCollector:
    def test_hard_delete_empty_collector(self, client, survey, db_session, admin_user):
        import secrets as sec
        from datetime import datetime, timezone
        coll = SurveyCollector(
            survey_id=survey.id,
            collector_type="public_link",
            status="active",
            public_token=sec.token_urlsafe(16),
            created_at=datetime.now(timezone.utc),
            created_by=admin_user.id,
        )
        db_session.add(coll)
        db_session.commit()
        coll_id = coll.id

        resp = client.delete(f"/api/collectors/{coll_id}")
        assert resp.status_code == 204

        still_exists = db_session.query(SurveyCollector).filter_by(id=coll_id).first()
        assert still_exists is None

    def test_soft_close_nonempty_collector(self, client, survey, db_session, admin_user):
        import secrets as sec
        from datetime import datetime, timezone
        coll = SurveyCollector(
            survey_id=survey.id,
            collector_type="public_link",
            status="active",
            public_token=sec.token_urlsafe(16),
            created_at=datetime.now(timezone.utc),
            created_by=admin_user.id,
        )
        db_session.add(coll)
        db_session.flush()
        db_session.add(Response(
            survey_id=survey.id,
            enumerator_id=None,
            collector_id=coll.id,
            gps_available=False,
        ))
        db_session.commit()

        resp = client.delete(f"/api/collectors/{coll.id}")
        assert resp.status_code == 204

        db_session.expire_all()
        updated = db_session.query(SurveyCollector).filter_by(id=coll.id).first()
        assert updated is not None
        assert updated.status == "closed"

    def test_delete_not_found(self, client):
        resp = client.delete("/api/collectors/99999")
        assert resp.status_code == 404


# ─── Enumerator Channel Enforcement ──────────────────────────────────────────

class TestEnumeratorChannelEnforcement:
    def test_enumerator_cannot_see_or_submit_when_channel_closed(self, db_session):
        enum_user = User(name="Enum", email="enum@test.org", password_hash="x", role="enumerator")
        admin_usr = User(name="Admin", email="adm@test.org", password_hash="x", role="admin")
        db_session.add_all([enum_user, admin_usr])
        db_session.commit()

        survey = Survey(title="Closed Channel Survey", created_by=admin_usr.id, is_active=True)
        db_session.add(survey)
        db_session.flush()

        coll = SurveyCollector(
            survey_id=survey.id,
            collector_type="enumerator_app",
            status="closed",
            created_by=admin_usr.id,
        )
        db_session.add(coll)
        db_session.commit()

        def override_get_db():
            yield db_session

        def override_current_user():
            return db_session.merge(enum_user)

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_current_user] = override_current_user

        try:
            with TestClient(app) as enum_client:
                # 1. List surveys — should exclude survey with closed enumerator channel
                res_list = enum_client.get("/api/surveys/")
                assert res_list.status_code == 200
                ids = [s["id"] for s in res_list.json()]
                assert survey.id not in ids

                # 2. Get survey detail — should return 410
                res_get = enum_client.get(f"/api/surveys/{survey.id}")
                assert res_get.status_code == 410

                # 3. Submit response — should return 410
                res_sub = enum_client.post(
                    f"/api/surveys/{survey.id}/responses",
                    json={"answers": [], "gps_available": False},
                )
                assert res_sub.status_code == 410
        finally:
            app.dependency_overrides.clear()

