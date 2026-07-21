"""
tests/routers/test_datasets_router.py — Tests for dataset upload, column mapping, and purge endpoints.
"""
import io
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker

from app.auth import get_current_user
from app.database import Base, get_db
from app.models import User, AnonymizationRun, UploadedDataset, UploadedDatasetRow, DatasetColumnMapping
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
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def admin_user(db_session):
    admin = User(name="Admin User", email="admin@test.org", password_hash="secret", role="admin")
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

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()


def test_upload_dataset_csv_success(client, admin_user):
    csv_content = "name,age,city,comment\nAlice,30,New York,Hello\nBob,25,LA,World\n"
    response = client.post(
        "/api/datasets/upload",
        files={"file": ("test.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["filename"] == "test.csv"
    assert data["row_count"] == 2
    assert data["column_names"] == ["name", "age", "city", "comment"]
    assert data["status"] == "pending_mapping"
    assert len(data["preview_rows"]) == 2


def test_upload_dataset_over_10k_rows_rejected(client):
    csv_lines = ["id,value"] + [f"{i},{i}" for i in range(10001)]
    csv_content = "\n".join(csv_lines).encode("utf-8")
    response = client.post(
        "/api/datasets/upload",
        files={"file": ("big.csv", io.BytesIO(csv_content), "text/csv")},
    )
    assert response.status_code == 400
    assert "exceeds the maximum limit" in response.json()["detail"]


def test_mapping_validation_unmapped_column(client):
    csv_content = "name,age,city\nAlice,30,NY\n"
    res_up = client.post(
        "/api/datasets/upload",
        files={"file": ("test.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")},
    )
    dataset_id = res_up.json()["dataset_id"]

    # Only map 2 of 3 columns
    mapping_payload = {
        "mappings": [
            {"column_name": "name", "role": "direct_identifier"},
            {"column_name": "age", "role": "quasi_identifier"},
        ]
    }
    response = client.post(f"/api/datasets/{dataset_id}/mapping", json=mapping_payload)
    assert response.status_code == 422
    assert "Every column must be mapped" in response.json()["detail"]


def test_mapping_validation_invalid_role(client):
    csv_content = "name,age\nAlice,30\n"
    res_up = client.post(
        "/api/datasets/upload",
        files={"file": ("test.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")},
    )
    dataset_id = res_up.json()["dataset_id"]

    mapping_payload = {
        "mappings": [
            {"column_name": "name", "role": "direct_identifier"},
            {"column_name": "age", "role": "super_secret_role"},
        ]
    }
    response = client.post(f"/api/datasets/{dataset_id}/mapping", json=mapping_payload)
    assert response.status_code == 422
    assert "Invalid role" in response.json()["detail"]


def test_mapping_validation_multiple_gps_lat(client):
    csv_content = "lat1,lat2,city\n10,20,NY\n"
    res_up = client.post(
        "/api/datasets/upload",
        files={"file": ("test.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")},
    )
    dataset_id = res_up.json()["dataset_id"]

    mapping_payload = {
        "mappings": [
            {"column_name": "lat1", "role": "gps_lat"},
            {"column_name": "lat2", "role": "gps_lat"},
            {"column_name": "city", "role": "quasi_identifier"},
        ]
    }
    response = client.post(f"/api/datasets/{dataset_id}/mapping", json=mapping_payload)
    assert response.status_code == 422
    assert "At most one column can be mapped as 'gps_lat'" in response.json()["detail"]


def test_successful_complete_mapping(client):
    csv_content = "name,age,lat,lon,comment\nAlice,30,12.97,77.59,Great\n"
    res_up = client.post(
        "/api/datasets/upload",
        files={"file": ("test.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")},
    )
    dataset_id = res_up.json()["dataset_id"]

    mapping_payload = {
        "mappings": [
            {"column_name": "name", "role": "direct_identifier"},
            {"column_name": "age", "role": "quasi_identifier"},
            {"column_name": "lat", "role": "gps_lat"},
            {"column_name": "lon", "role": "gps_lon"},
            {"column_name": "comment", "role": "free_text"},
        ]
    }
    response = client.post(f"/api/datasets/{dataset_id}/mapping", json=mapping_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert len(data["mappings"]) == 5


def test_purge_dataset_success(client, db_session):
    csv_content = "name,age\nAlice,30\n"
    res_up = client.post(
        "/api/datasets/upload",
        files={"file": ("test.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")},
    )
    dataset_id = res_up.json()["dataset_id"]

    response = client.delete(f"/api/datasets/{dataset_id}")
    assert response.status_code == 200
    assert response.json()["status"] == "purged"

    # Verify rows and mappings were deleted from DB, but UploadedDataset record remains
    rows_cnt = db_session.query(UploadedDatasetRow).filter_by(dataset_id=dataset_id).count()
    assert rows_cnt == 0
    ds = db_session.query(UploadedDataset).filter_by(id=dataset_id).first()
    assert ds is not None
    assert ds.status == "purged"
    assert ds.purged_at is not None


def test_purge_dataset_conflict_if_run_queued_or_running(client, db_session, admin_user):
    csv_content = "name,age\nAlice,30\n"
    res_up = client.post(
        "/api/datasets/upload",
        files={"file": ("test.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")},
    )
    dataset_id = res_up.json()["dataset_id"]

    # Create an active AnonymizationRun against this dataset
    run = AnonymizationRun(
        source_type="uploaded_dataset",
        dataset_id=dataset_id,
        status="running",
        k_threshold=3,
        created_by=admin_user.id,
    )
    db_session.add(run)
    db_session.commit()

    response = client.delete(f"/api/datasets/{dataset_id}")
    assert response.status_code == 409
    assert "Cannot purge dataset while an anonymization run is queued or running" in response.json()["detail"]
