"""
tests/test_dataset_anonymization_pipeline.py — Integration test for dataset anonymization pipeline.
"""
from __future__ import annotations

import io
import json
from unittest.mock import patch
import pytest
import respx
import httpx
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.models import (
    User, AnonymizationRun, AnonymizedResponse,
    UploadedDataset, UploadedDatasetRow, DatasetColumnMapping,
)
from app.services.anonymization.tasks import (
    start_anonymization_run,
    anonymize_batch,
    compute_k_anonymity,
    finalize_run,
)
from app.auth import get_current_user
from main import app
from fastapi.testclient import TestClient

SQLITE_URL = "sqlite:///:memory:"


@pytest.fixture()
def db_session():
    engine = create_engine(
        SQLITE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def admin_user(db_session):
    admin = User(name="Admin Sarah", email="sarah@test.org", password_hash="secret", role="admin")
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    _ = admin.role
    _ = admin.id
    return admin


@pytest.fixture()
def client(db_session, admin_user):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    def override_get_current_user():
        return db_session.merge(admin_user)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    with patch("celery.app.task.Task.apply_async"), \
         patch("app.routers.anonymization._redis_client"), \
         TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()


@respx.mock
def test_full_dataset_anonymization_pipeline(client, db_session, admin_user):
    # Mock Presidio HTTP endpoints
    respx.post("http://localhost:5002/analyze").mock(
        return_value=httpx.Response(
            200,
            json=[{"start": 10, "end": 20, "entity_type": "PERSON", "score": 0.95}],
        )
    )
    respx.post("http://localhost:5001/anonymize").mock(
        return_value=httpx.Response(
            200,
            json={"text": "Patient has [REDACTED] symptoms"},
        )
    )

    # 1. Create a 30-row synthetic CSV
    csv_lines = ["full_name,user_age,lat,lon,feedback"]
    for i in range(30):
        # 3 groups of 10 rows sharing age and lat/lon
        age = 30 + (i % 3)
        lat = 12.9712 + (i % 3) * 0.05
        lon = 77.5945 + (i % 3) * 0.05
        csv_lines.append(f"Person_{i},{age},{lat},{lon},Patient John Doe has fever {i}")

    csv_data = "\n".join(csv_lines).encode("utf-8")

    # 2. Upload dataset
    up_res = client.post(
        "/api/datasets/upload",
        files={"file": ("survey_data.csv", io.BytesIO(csv_data), "text/csv")},
    )
    assert up_res.status_code == 201
    dataset_id = up_res.json()["dataset_id"]
    assert up_res.json()["row_count"] == 30

    # 3. Save column mappings
    map_res = client.post(
        f"/api/datasets/{dataset_id}/mapping",
        json={
            "mappings": [
                {"column_name": "full_name", "role": "direct_identifier"},
                {"column_name": "user_age", "role": "quasi_identifier"},
                {"column_name": "lat", "role": "gps_lat"},
                {"column_name": "lon", "role": "gps_lon"},
                {"column_name": "feedback", "role": "free_text"},
            ]
        },
    )
    assert map_res.status_code == 200
    assert map_res.json()["status"] == "ready"

    # 4. Kick off anonymization run
    run_res = client.post(
        f"/api/datasets/{dataset_id}/anonymization-runs",
        json={"k_threshold": 3},
    )
    assert run_res.status_code == 202
    run_id = run_res.json()["id"]

    # 5. Run Celery pipeline synchronously for test
    with patch("app.services.anonymization.tasks.SessionLocal", return_value=db_session), \
         patch("app.services.anonymization.tasks._redis_client") as mock_redis:
        mock_r = mock_redis.return_value
        mock_r.get.return_value = "30"

        # Fetch dataset row IDs
        row_ids = [
            r[0]
            for r in db_session.query(UploadedDatasetRow.id)
            .filter(UploadedDatasetRow.dataset_id == dataset_id)
            .order_by(UploadedDatasetRow.row_index)
            .all()
        ]
        assert len(row_ids) == 30

        # Execute tasks in order
        start_anonymization_run(run_id)
        anonymize_batch(run_id, row_ids)
        compute_k_anonymity(run_id)
        finalize_run(run_id)

    # 6. Assertions
    run = db_session.query(AnonymizationRun).filter_by(id=run_id).first()
    assert run.status == "completed"
    assert run.total_records == 30

    anon_rows = (
        db_session.query(AnonymizedResponse)
        .filter(AnonymizedResponse.run_id == run_id)
        .all()
    )
    assert len(anon_rows) == 30

    for anon in anon_rows:
        payload = json.loads(anon.anonymized_payload)
        # Direct identifier 'full_name' must be dropped from output
        assert "full_name" not in payload
        # Free text must be redacted
        assert "feedback" in payload
        assert "[REDACTED]" in payload["feedback"]
        # GPS must be generalized
        assert "lat_gen" in payload or "gps_lat_gen" in payload
        # Quasi-identifier user_age present
        assert "user_age" in payload

    # 7. Check results endpoint
    results_res = client.get(f"/api/anonymization-runs/{run_id}/results?page=1&page_size=50")
    assert results_res.status_code == 200
    res_data = results_res.json()
    assert res_data["total"] == 30
    assert len(res_data["items"]) == 30
