"""
tests/test_anonymization_pipeline.py

Integration test for the full anonymization pipeline.

Uses an in-memory SQLite database (via SQLAlchemy) with synthetic fixtures
(no faker dependency — data is hand-generated).

Presidio HTTP calls are mocked via respx so no live Presidio containers are needed.

Tested scenarios:
1. All 50 responses get an AnonymizedResponse row.
2. No equivalence group is below k_threshold after a completed run.
3. Run status ends as 'completed'.
4. Re-running anonymize_batch on the same batch doesn't create duplicate rows.
5. If Presidio calls fail, batch still completes and records have redaction_failed=True.
"""
from __future__ import annotations

import json
import uuid
from collections import Counter
from datetime import datetime, timezone, timedelta
from typing import Generator
from unittest.mock import patch

import pytest
import respx
import httpx
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, Session

from app.database import Base
# Import all models so Base.metadata includes them
from app.models import (
    User, Survey, Question, Response, Answer,
    AnonymizationRun, AnonymizedResponse,
)
from app.services.anonymization.tasks import (
    anonymize_batch,
    finalize_run,
    QUASI_IDENTIFIERS,
)

# ---------------------------------------------------------------------------
# Test database setup (SQLite in-memory, function-scoped to avoid cross-test
# pollution from the unique email constraint on the users table)
# ---------------------------------------------------------------------------

SQLITE_URL = "sqlite:///:memory:"


@pytest.fixture()
def engine():
    """Create a fresh in-memory SQLite database for each test function."""
    eng = create_engine(SQLITE_URL, connect_args={"check_same_thread": False})

    @event.listens_for(eng, "connect")
    def set_sqlite_pragma(dbapi_con, con_record):
        cursor = dbapi_con.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=eng)
    yield eng
    Base.metadata.drop_all(bind=eng)
    eng.dispose()


@pytest.fixture()
def SessionFactory(engine):
    return sessionmaker(bind=engine, autocommit=False, autoflush=False)


@pytest.fixture()
def db(SessionFactory) -> Generator[Session, None, None]:
    session = SessionFactory()
    yield session
    session.close()


# ---------------------------------------------------------------------------
# Synthetic fixtures (hand-written, no faker)
# ---------------------------------------------------------------------------

def _unique_email(prefix: str) -> str:
    """Generate a unique email to avoid UNIQUE constraint violations."""
    return f"{prefix}_{uuid.uuid4().hex[:8]}@test.com"


def _make_admin(db: Session) -> User:
    user = User(name="Test Admin", email=_unique_email("admin"), password_hash="x", role="admin")
    db.add(user)
    db.flush()
    return user


def _make_survey(db: Session, admin_id: int) -> Survey:
    survey = Survey(title="Test Survey", description="Integration test", created_by=admin_id)
    db.add(survey)
    db.flush()
    return survey


def _make_questions(db: Session, survey_id: int) -> list[Question]:
    q1 = Question(survey_id=survey_id, text="Where do you live?", type="single_select",
                  options_json='["Urban","Rural"]', order=1)
    q2 = Question(survey_id=survey_id, text="Describe your household", type="free_text", order=2)
    db.add_all([q1, q2])
    db.flush()
    return [q1, q2]


def _make_responses(
    db: Session,
    survey_id: int,
    enumerator_id: int,
    questions: list[Question],
    count: int = 50,
) -> list[Response]:
    """Generate `count` synthetic responses spread across 5 GPS clusters.

    Fixture design ensures groups of ≥10 after generalization:
    - 5 GPS clusters, each producing the same precision=1 bucket.
    - All durations fall in the same 5-minute bucket (0-5 min = 0–299 s).
    - 5 distinct submission dates → 10 responses per (gps, duration, date) class.
    So every equivalence class has exactly 2 members (5 clusters × 2 dates cycled),
    or up to 10 when grouped purely by GPS bucket (to safely satisfy k=3).

    We use count=50, 5 clusters, 2 dates → groups of 5 = comfortably above k=3.
    """
    responses = []
    base_time = datetime(2024, 3, 1, tzinfo=timezone.utc)

    # 5 GPS clusters — jitter < 0.05 so precision=1 bucket is the same per cluster
    clusters = [
        (12.9, 77.5),
        (13.0, 77.6),
        (12.8, 77.4),
        (13.1, 77.7),
        (12.7, 77.3),
    ]

    # Only 2 distinct dates so each (gps_bucket, duration_bucket, date) class
    # gets 50 / (5 clusters * 2 dates) = 5 members → satisfies k=3.
    dates = [base_time, base_time + timedelta(days=1)]

    for i in range(count):
        cluster = clusters[i % len(clusters)]
        lat = cluster[0] + (i % 3) * 0.003   # jitter < 0.03 → same bucket
        lng = cluster[1] + (i % 3) * 0.003
        # All durations in the same '5-10 min' bucket (300–599 s)
        duration = 300.0 + (i % 5) * 10      # 300, 310, 320, 330, 340
        submitted_at = dates[i % len(dates)]

        resp = Response(
            survey_id=survey_id,
            enumerator_id=enumerator_id,
            submitted_at=submitted_at,
            duration_seconds=duration,
            gps_lat=lat,
            gps_lng=lng,
        )
        db.add(resp)
        db.flush()

        for q in questions:
            if q.type == "free_text":
                val = f"TestUser{i} lives near the test area."
            else:
                val = "Urban" if i % 2 == 0 else "Rural"
            ans = Answer(
                response_id=resp.id,
                question_id=q.id,
                value=val,
                answer_duration_seconds=duration / len(questions),
            )
            db.add(ans)

        responses.append(resp)

    db.flush()
    return responses



def _make_run(db: Session, survey_id: int, admin_id: int, k: int = 3) -> AnonymizationRun:
    run = AnonymizationRun(
        survey_id=survey_id,
        status="queued",
        k_threshold=k,
        created_by=admin_id,
    )
    db.add(run)
    db.flush()
    return run


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _mock_db_session(db: Session):
    """Patch SessionLocal() to return our test session."""
    return patch("app.services.anonymization.tasks.SessionLocal", return_value=db)


def _mock_redis():
    """Return (context_manager, store_dict) for a fake Redis."""
    store: dict[str, int] = {}

    class FakeRedis:
        def get(self, key):
            v = store.get(key)
            return str(v) if v is not None else None

        def incrby(self, key, amount):
            store[key] = store.get(key, 0) + amount

        def delete(self, key):
            store.pop(key, None)

    fake = FakeRedis()
    ctx = patch("app.services.anonymization.tasks._redis_client", return_value=fake)
    return ctx, store


def _setup_test_data(db: Session):
    """Create admin + survey + questions + responses + run, commit, and return IDs."""
    admin = _make_admin(db)
    survey = _make_survey(db, admin.id)
    questions = _make_questions(db, survey.id)
    responses = _make_responses(db, survey.id, admin.id, questions, count=50)
    run = _make_run(db, survey.id, admin.id, k=3)
    db.commit()
    # Collect plain IDs (avoid DetachedInstanceError when session is later mocked)
    response_ids = [r.id for r in responses]
    run_id = run.id
    has_free_text = any(q.type == "free_text" for q in questions)
    return run_id, response_ids, has_free_text


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

ANALYZER_URL = "http://localhost:5002/analyze"


class TestAnonymizationPipeline:

    @respx.mock
    def test_all_responses_get_anonymized_row(self, db: Session):
        """All 50 responses should produce exactly one AnonymizedResponse row."""
        run_id, response_ids, _ = _setup_test_data(db)

        respx.post(ANALYZER_URL).mock(return_value=httpx.Response(200, json=[]))
        redis_patch, _ = _mock_redis()
        with redis_patch, _mock_db_session(db):
            anonymize_batch(run_id, response_ids)

        db.expire_all()
        rows = (
            db.query(AnonymizedResponse)
            .filter(AnonymizedResponse.run_id == run_id)
            .all()
        )
        assert len(rows) == 50

    @respx.mock
    def test_k_anonymity_satisfied_after_run(self, db: Session):
        """After anonymization, no equivalence group should be below k=3."""
        run_id, response_ids, _ = _setup_test_data(db)

        respx.post(ANALYZER_URL).mock(return_value=httpx.Response(200, json=[]))
        redis_patch, _ = _mock_redis()
        with redis_patch, _mock_db_session(db):
            anonymize_batch(run_id, response_ids)

        db.expire_all()
        rows = (
            db.query(AnonymizedResponse)
            .filter(AnonymizedResponse.run_id == run_id)
            .all()
        )
        key_counts = Counter(r.equivalence_class_key for r in rows)
        for key, count in key_counts.items():
            if key != "SUPPRESSED":
                assert count >= 3, (
                    f"Equivalence class {key!r} has only {count} member(s) (k=3 required)"
                )

    def test_finalize_run_marks_completed(self, db: Session):
        """finalize_run should mark the run status as 'completed'."""
        run_id, _, _ = _setup_test_data(db)

        redis_patch, _ = _mock_redis()
        with redis_patch, _mock_db_session(db):
            finalize_run(run_id)

        db.expire_all()
        run = db.query(AnonymizationRun).filter(AnonymizationRun.id == run_id).first()
        assert run.status == "completed"
        assert run.progress_pct == 100.0
        assert run.completed_at is not None

    @respx.mock
    def test_idempotency_no_duplicate_rows(self, db: Session):
        """Running anonymize_batch twice on the same batch should NOT create duplicates."""
        run_id, response_ids, _ = _setup_test_data(db)

        respx.post(ANALYZER_URL).mock(return_value=httpx.Response(200, json=[]))
        redis_patch, _ = _mock_redis()
        with redis_patch, _mock_db_session(db):
            anonymize_batch(run_id, response_ids)

        db.expire_all()
        count_first = (
            db.query(AnonymizedResponse).filter(AnonymizedResponse.run_id == run_id).count()
        )

        # Second run — should skip all existing rows
        respx.post(ANALYZER_URL).mock(return_value=httpx.Response(200, json=[]))
        redis_patch2, _ = _mock_redis()
        with redis_patch2, _mock_db_session(db):
            anonymize_batch(run_id, response_ids)

        db.expire_all()
        count_second = (
            db.query(AnonymizedResponse).filter(AnonymizedResponse.run_id == run_id).count()
        )

        assert count_first == count_second == 50

    @respx.mock
    def test_presidio_failure_batch_still_completes_with_failed_flag(self, db: Session):
        """If Presidio returns 503, batch completes and free-text rows have redaction_failed=True."""
        run_id, response_ids, has_free_text = _setup_test_data(db)

        # Presidio analyzer unavailable
        respx.post(ANALYZER_URL).mock(return_value=httpx.Response(503, text="Service Unavailable"))

        redis_patch, _ = _mock_redis()
        with redis_patch, _mock_db_session(db):
            anonymize_batch(run_id, response_ids)

        db.expire_all()
        rows = (
            db.query(AnonymizedResponse)
            .filter(AnonymizedResponse.run_id == run_id)
            .all()
        )
        assert len(rows) == 50

        if has_free_text:
            failed_count = sum(
                1
                for row in rows
                if json.loads(row.anonymized_payload).get("any_redaction_failed", False)
            )
            assert failed_count > 0, "Expected some rows with any_redaction_failed=True"
