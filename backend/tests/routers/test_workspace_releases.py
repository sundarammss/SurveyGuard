import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.auth import create_access_token
from app.database import Base, get_db
from app.models import (
    AnonymizationDownloadEvent, AnonymizationRun, AnonymizedResponse, Response,
    Survey, User, Workspace,
)
from main import app


@pytest.fixture
def setup():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)

    def get_test_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = get_test_db
    try:
        with Session(engine, expire_on_commit=False) as db, TestClient(app) as client:
            yield db, client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _user(db, name, workspace_id=None, role="organization"):
    user = User(
        name=name, email=f"{name}@example.org", workspace_id=workspace_id,
        role=role, password_hash="unused",
    )
    db.add(user)
    db.flush()
    return user


def _sign_in(client, user):
    client.cookies.clear()
    client.cookies.set("access_token", create_access_token({"sub": str(user.id)}))


def test_workspace_invitations_are_one_time_and_isolate_records(setup):
    db, client = setup
    platform = _user(db, "platform", role="admin")
    db.commit()
    _sign_in(client, platform)
    result = client.post("/api/workspaces", json={"name": "Field Team", "owner_email": "owner@example.org"})
    assert result.status_code == 201, result.text
    organization = {"id": result.json()["workspace_id"], "name": "Field Team", "administrator_count": 0}
    assert result.json()["name"] == organization["name"]
    assert client.get("/api/workspaces").json() == [organization]
    invitation = {"name": "Owner", "token": result.json()["token"], "password": "example-pass-42"}
    assert client.post("/api/workspaces/invitations/accept", json=invitation).status_code == 201
    assert client.post("/api/workspaces/invitations/accept", json=invitation).status_code == 404
    login = client.post("/api/auth/login", json={"email": "owner@example.org", "password": invitation["password"]})
    assert login.status_code == 200, login.text
    assert login.json()["workspace_id"] == result.json()["workspace_id"]
    assert client.get("/api/workspaces").status_code == 403
    assert client.post("/api/workspaces", json={"name": "Denied", "owner_email": "other@example.org"}).status_code == 403
    survey = client.post("/api/surveys/", json={"title": "Field survey"})
    assert survey.status_code == 201, survey.text
    survey_id = survey.json()["id"]
    assert client.get(f"/api/surveys/{survey_id}").status_code == 200
    _sign_in(client, platform)
    assert client.get("/api/workspaces").json() == [{**organization, "administrator_count": 1}]
    assert client.get("/api/surveys/").json() == []
    assert client.get(f"/api/surveys/{survey_id}").status_code == 404
    assert client.get(f"/api/surveys/{survey_id}/collectors").status_code == 404
    assert client.get(f"/api/analytics/parquet/status/{survey_id}").status_code == 404
    assert client.get("/api/analytics/dashboard").json()["active_surveys"] == 0


def test_release_requires_independent_approval_and_audits_eligible_rows(setup):
    db, client = setup
    workspace = Workspace(name="Field Team")
    db.add(workspace)
    db.flush()
    creator = _user(db, "creator", workspace.id)
    reviewer = _user(db, "reviewer", workspace.id)
    outside = _user(db, "outside")
    survey = Survey(title="Research", created_by=creator.id, workspace_id=workspace.id)
    db.add(survey)
    db.flush()
    run = AnonymizationRun(
        survey_id=survey.id, created_by=creator.id, status="completed",
        k_threshold=2, l_diversity_threshold=2,
    )
    db.add(run)
    db.flush()
    for group, value, failed in [
        ("eligible", "first", False), ("eligible", "second", False),
        ("l-violation", "same", False), ("l-violation", "same", False),
        ("k-violation", "alone", False), ("SUPPRESSED", "suppressed", False),
        ("eligible", "redaction-failed", True),
    ]:
        source = Response(survey_id=survey.id)
        db.add(source)
        db.flush()
        db.add(AnonymizedResponse(
            run_id=run.id, original_response_id=source.id, equivalence_class_key=group,
            anonymized_payload=json.dumps({
                "original_response_id": source.id, "any_redaction_failed": failed,
                "answers": [{"question_id": 1, "value": value}],
            }),
        ))
    db.commit()

    endpoint = f"/api/anonymization-runs/{run.id}"
    _sign_in(client, outside)
    assert client.get(f"{endpoint}/release").status_code == 404
    assert client.get(f"{endpoint}/download").status_code == 404
    _sign_in(client, creator)
    review = client.get(f"{endpoint}/release").json()
    assert review["eligible_rows"] == 2
    assert not review["can_approve"]
    assert client.get(f"{endpoint}/download").status_code == 409
    assert client.post(f"{endpoint}/release/approve", json={"fingerprint": review["fingerprint"]}).status_code == 403
    _sign_in(client, reviewer)
    for row in client.get(f"{endpoint}/review").json()["items"]:
        assert client.post(f"{endpoint}/review/{row['id']}", json={
            "action": "review", "expected_hash": row["hash"], "reason": "Checked test row",
        }).status_code == 200
    assert client.post(f"{endpoint}/release/approve", json={"fingerprint": review["fingerprint"]}).status_code == 200
    downloaded = client.get(f"{endpoint}/download?format=json")
    assert downloaded.status_code == 200
    assert downloaded.headers["Cache-Control"] == "no-store"
    assert [item["answers"][0]["value"] for item in downloaded.json()] == ["first", "second"]
    assert all("original_response_id" not in item for item in downloaded.json())
    event = db.query(AnonymizationDownloadEvent).one()
    assert (event.downloaded_by, event.row_count, event.file_format) == (reviewer.id, 2, "json")

    row = db.query(AnonymizedResponse).filter_by(equivalence_class_key="eligible").first()
    row.anonymized_payload = json.dumps({"answers": [{"question_id": 1, "value": "changed"}]})
    db.commit()
    assert client.get(f"{endpoint}/download?format=json").status_code == 409


@pytest.mark.parametrize("mapping", [
    {"dataset_row_id": "quasi_identifier"},
    {"any_redaction_failed": "sensitive"},
    {"visit": "date", "visit_date": "sensitive"},
    {"lat": "gps_lat", "lon": "gps_lon", "gps_lat_gen": "quasi_identifier"},
])
def test_mapping_cannot_overwrite_release_fields(mapping):
    from app.services.anonymization.release import validate_mapping_outputs
    with pytest.raises(ValueError):
        validate_mapping_outputs(mapping)


def test_dataset_release_uses_snapshot_and_excludes_invalid_groups(setup):
    from app.models import UploadedDataset, DatasetColumnMapping
    from app.services.anonymization.release import release_candidate
    db, _ = setup
    owner = _user(db, "dataset-owner")
    dataset = UploadedDataset(filename="sample.csv", uploaded_by=owner.id, status="ready", row_count=6, column_names=["age", "diagnosis"])
    db.add(dataset)
    db.flush()
    db.add(DatasetColumnMapping(dataset_id=dataset.id, column_name="diagnosis", role="ignore"))
    run = AnonymizationRun(
        dataset_id=dataset.id, source_type="uploaded_dataset", created_by=owner.id,
        status="completed", k_threshold=2, l_diversity_threshold=2,
        dataset_mapping_json=json.dumps({"age": "quasi_identifier", "diagnosis": "sensitive"}),
    )
    db.add(run)
    db.flush()
    for group, diagnosis in [("eligible", "A"), ("eligible", "B"), ("invalid", "A"), ("invalid", "A")]:
        db.add(AnonymizedResponse(run_id=run.id, equivalence_class_key=group,
            anonymized_payload=json.dumps({"age": "20-30", "diagnosis": diagnosis, "dataset_row_id": 1, "row_index": 0})))
    db.commit()
    rows, fingerprint = release_candidate(db, run)
    assert len(rows) == 2
    assert len(fingerprint) == 64
    assert all("dataset_row_id" not in row and "row_index" not in row for row in rows)
    run.dataset_mapping_json = None
    assert release_candidate(db, run) == ([], "")


@pytest.mark.parametrize("value", ["=SUM(1,2)", "  +cmd", "@name", "-1+1", "\tvalue"])
def test_csv_formula_cells_are_escaped(value):
    from app.routers.anonymization import _csv_cell
    assert _csv_cell(value) == "'" + value


def test_schema_run_is_workspace_scoped_and_revalidates_after_review(setup, monkeypatch):
    from sqlalchemy.orm import sessionmaker
    from app.services.anonymization import tasks

    db, client = setup
    workspace = Workspace(name="Hospital")
    db.add(workspace)
    db.flush()
    creator = _user(db, "schema-creator", workspace.id)
    reviewer = _user(db, "schema-reviewer", workspace.id)
    outsider = _user(db, "schema-outsider")
    db.commit()
    dispatched = []
    monkeypatch.setattr(tasks.process_schema_run, "apply_async", lambda args, **kwargs: dispatched.extend(args))
    monkeypatch.setattr(tasks, "SessionLocal", sessionmaker(bind=db.get_bind()))
    _sign_in(client, creator)
    uploaded = client.post("/api/datasets/upload?include_preview=false", files={
        "file": ("hospital.csv", b"patient_id,age,diagnosis\nP01,21,A\nP02,22,B\nP03,22,B\nP04,21,A\n"),
    })
    assert uploaded.status_code == 201, uploaded.text
    assert uploaded.json()["preview_rows"] == []
    dataset = f"/api/datasets/{uploaded.json()['dataset_id']}"
    profile = client.get(f"{dataset}/profile")
    assert profile.status_code == 200
    assert "P01" not in profile.text
    assert profile.json()["columns"][0]["suggested_role"] == "direct_identifier"

    policy = {
        "identifiers": ["patient_id"], "quasi_identifiers": ["age"], "sensitive_attributes": ["diagnosis"],
        "generalization": {"age": {"method": "age", "interval": 10}}, "k": 2, "l": 2,
        "suppression": {"enabled": True, "max_suppression_ratio": 0.25},
    }
    _sign_in(client, outsider)
    assert client.get(f"{dataset}/profile").status_code == 404
    assert client.post(f"{dataset}/anonymization-runs", json={"policy": policy}).status_code == 404
    _sign_in(client, creator)
    for invalid_body in ({"policy": None}, {"polciy": policy}):
        assert client.post(f"{dataset}/anonymization-runs", json=invalid_body).status_code == 422
    unknown = client.post(f"{dataset}/anonymization-runs", json={"policy": {**policy, "quasi_identifiers": ["unknown"], "generalization": {}}})
    assert unknown.status_code == 422
    queued = client.post(f"{dataset}/anonymization-runs", json={"policy": policy})
    assert queued.status_code == 202, queued.text
    run_id = queued.json()["id"]
    assert dispatched == [run_id]
    tasks.process_schema_run(run_id)
    tasks.process_schema_run(run_id)  # Redelivered tasks cannot republish output.
    endpoint = f"/api/anonymization-runs/{run_id}"
    assert client.get(endpoint).json()["status"] == "completed"
    report = client.get(f"{endpoint}/privacy-report").json()
    assert report["valid"] and report["final_record_count"] == 4
    _sign_in(client, outsider)
    for suffix in ("", "/privacy-report", "/results", "/download", "/review"):
        assert client.get(f"{endpoint}{suffix}").status_code == 404

    _sign_in(client, reviewer)
    items = client.get(f"{endpoint}/review").json()["items"]
    for row in items:
        assert client.post(f"{endpoint}/review/{row['id']}", json={
            "action": "review", "expected_hash": row["hash"], "reason": "Synthetic test data",
        }).status_code == 200
    release = client.get(f"{endpoint}/release").json()
    assert release["eligible_rows"] == 4
    assert client.post(f"{endpoint}/release/approve", json={"fingerprint": release["fingerprint"]}).status_code == 200
    exports = client.get(f"{endpoint}/download?format=json")
    assert exports.status_code == 200
    assert {tuple(row) for row in exports.json()} == {("age", "diagnosis")}

    stored = db.query(AnonymizedResponse).filter_by(run_id=run_id).first()
    original = stored.anonymized_payload
    stored.anonymized_payload = json.dumps({**json.loads(original), "unexpected_column": "private"})
    db.commit()
    assert client.get(f"{endpoint}/release").json()["eligible_rows"] == 0
    stored.anonymized_payload = original
    db.commit()

    for row in client.get(f"{endpoint}/review").json()["items"][:2]:
        assert client.post(f"{endpoint}/review/{row['id']}", json={
            "action": "exclude", "expected_hash": row["hash"], "reason": "Suppress test rows",
        }).status_code == 200
    assert client.get(f"{endpoint}/release").json()["eligible_rows"] == 0
    assert client.get(f"{endpoint}/download").status_code == 409


def test_schema_dispatch_and_worker_failures_are_reported(setup, monkeypatch):
    from sqlalchemy.orm import sessionmaker
    from app.services.anonymization import tasks

    db, client = setup
    owner = _user(db, "financial-owner")
    db.commit()
    _sign_in(client, owner)
    uploaded = client.post("/api/datasets/upload?include_preview=false", files={
        "file": ("finance.csv", b"account_id,age,income\n1,21,200\n2,22,300\n"),
    })
    dataset = f"/api/datasets/{uploaded.json()['dataset_id']}"
    policy = {"identifiers": ["account_id"], "quasi_identifiers": ["age"],
              "sensitive_attributes": ["income"], "k": 2}

    def fail(*args, **kwargs):
        raise RuntimeError("private exception contents")

    monkeypatch.setattr(tasks.process_schema_run, "apply_async", fail)
    failed = client.post(f"{dataset}/anonymization-runs", json={"policy": policy}).json()
    assert failed["status"] == "failed"
    assert client.get(f"/api/anonymization-runs/{failed['id']}/privacy-report").json()["failure_code"] == "dispatch_failed"

    monkeypatch.setattr(tasks.process_schema_run, "apply_async", lambda **kwargs: None)
    monkeypatch.setattr(tasks, "SessionLocal", sessionmaker(bind=db.get_bind()))
    monkeypatch.setattr(tasks, "enforce", fail)
    queued = client.post(f"{dataset}/anonymization-runs", json={"policy": policy}).json()
    tasks.process_schema_run(queued["id"])
    endpoint = f"/api/anonymization-runs/{queued['id']}"
    report = client.get(f"{endpoint}/privacy-report")
    assert report.json()["failure_code"] == "job_failed"
    assert "private exception contents" not in report.text
    assert client.get(f"{endpoint}/download").status_code == 409


def test_csv_diversity_is_validated_after_type_coercion():
    from app.routers.anonymization import _schema_csv_eligible

    run = AnonymizationRun(privacy_policy={
        "quasi_identifiers": ["age"], "sensitive_attributes": ["code"], "k": 2, "l": 2,
    })
    assert not _schema_csv_eligible(run, [{"age": 20, "code": 1}, {"age": 20, "code": "1"}])
    assert _schema_csv_eligible(run, [{"age": 20, "code": 1}, {"age": 20, "code": "2"}])


def test_celery_errback_records_unexpected_schema_worker_failure(setup, monkeypatch):
    from celery.app.task import Context
    from sqlalchemy.orm import sessionmaker
    from app.services.anonymization import tasks

    db, _ = setup
    owner = _user(db, "errback-owner")
    run = AnonymizationRun(
        source_type="uploaded_dataset", created_by=owner.id, status="running",
        privacy_policy={"quasi_identifiers": ["age"], "k": 2},
    )
    db.add(run)
    db.commit()
    monkeypatch.setattr(tasks, "SessionLocal", sessionmaker(bind=db.get_bind()))
    request = Context(id="failed-job", errbacks=[tasks.mark_run_failed.s(run_id=run.id)])
    tasks.celery_app.backend._call_task_errbacks(request, RuntimeError("private diagnostic"), None)
    db.refresh(run)
    assert run.status == "failed"
    assert run.privacy_report["failure_code"] == "job_failed"
    assert "private diagnostic" not in run.error_message
