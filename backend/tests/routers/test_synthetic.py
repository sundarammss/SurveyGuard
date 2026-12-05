import csv
import io
import json
from pathlib import Path

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth import create_access_token
from app.config import Settings
from app.database import Base, get_db
from app.models import BranchRule, Question, Survey, SyntheticResponse, User, Workspace
from app.services.synthetic import generation, tasks
from app.services.synthetic.generation import Ollama
from app.services.synthetic.personas import import_personas, select_personas
from main import app


def write_profiles(directory: Path):
    directory.mkdir()
    source = directory / "persona.jsonl"
    source.write_text(
        '{"persona":"A beekeeper with ten hives."}\n'
        '{"persona":"A beekeeper with two hives."}\n'
        '{"persona":" A beekeeper with ten hives. "}\n'
        '{"persona":"An architect who designs museums."}\n'
        'malformed\n',
        encoding="utf-8",
    )
    return source


def test_persona_import_and_refresh(tmp_path, capsys):
    source = write_profiles(tmp_path / "Personas")
    index = tmp_path / "profiles.sqlite3"
    assert import_personas(source.parent, index) == dict(files_read=1, files_skipped=0, malformed=1, indexed=3)
    assert f"{source}:5:" in capsys.readouterr().err
    expected = select_personas(index, "Beekeepers", 10, 7)
    assert len(expected) == 2
    assert import_personas(source.parent, index)["files_skipped"] == 1
    assert select_personas(index, "Beekeepers", 10, 7) == expected
    (source.parent / "additional.jsonl").write_text('{"persona":"A beekeeper with ten hives."}\n', encoding="utf-8")
    source.write_text('{"persona":"An architect who designs museums."}\n', encoding="utf-8")
    assert import_personas(source.parent, index)["indexed"] == 2
    assert set(p["id"] for p in select_personas(index, "Beekeepers", 10, 7)).issubset(p["id"] for p in expected)


@pytest.fixture
def scenario(tmp_path, monkeypatch):
    source = write_profiles(tmp_path / "Personas")
    index = tmp_path / "profiles.sqlite3"
    import_personas(source.parent, index)
    engine = create_engine(f"sqlite:///{tmp_path / 'survey.sqlite'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)
    queued = []
    settings = Settings(SYNTHETIC_PERSONA_INDEX=str(index))
    monkeypatch.setattr(tasks, "SessionLocal", session)
    monkeypatch.setattr(tasks.generate_synthetic, "apply_async", lambda *, args, **kwargs: queued.append(args))
    monkeypatch.setattr(generation.time, "sleep", lambda _: None)

    with session.begin() as db:
        db.add_all([Workspace(id=1, name="One"), Workspace(id=2, name="Two")])
        db.add_all([
            User(id=1, name="Admin", role="admin", email="admin@example.org", password_hash="test", workspace_id=1),
            User(id=2, name="Field", role="enumerator", email="field@example.org", password_hash="test", workspace_id=1),
            User(id=3, name="Other", role="admin", email="other@example.org", password_hash="test", workspace_id=2),
        ])
        db.add(Survey(id=1, created_by=1, workspace_id=1, title="Beekeeping"))
        db.add_all([
            Question(id=1, survey_id=1, order=1, type="single_select", text="Do you keep bees?", options_json='["Yes","No"]'),
            Question(id=2, survey_id=1, order=2, type="free_text", text="Why not?"),
            Question(id=3, survey_id=1, order=3, type="multi_select", text="Hive products?", options_json='["Honey","Wax"]'),
        ])
        db.add(BranchRule(
            survey_id=1, from_question_id=1, to_question_id=3,
            condition_json='{"question_id":1,"operator":"equals","value":"Yes"}',
        ))

    def override():
        with session() as db:
            yield db

    app.dependency_overrides[get_db] = override
    try:
        yield session, queued, settings
    finally:
        app.dependency_overrides.pop(get_db)
        engine.dispose()


def client_for(user_id=1):
    return TestClient(app, cookies={"access_token": create_access_token({"sub": str(user_id)})})


def ollama_mock(settings, *, invalid_first=False, always_invalid=False, available=True):
    calls = []

    def mock(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": settings.SYNTHETIC_MODEL}] if available else []})
        data = json.loads(request.content)
        assert data["model"] == settings.SYNTHETIC_MODEL
        assert data["format"]["required"] == ["answer"]
        question = json.loads(data["messages"][1]["content"])["question"]
        calls.append(question["id"])
        value = 99 if always_invalid or (invalid_first and len(calls) == 1) else {1: 1, 3: [1, 2]}[question["id"]]
        return httpx.Response(200, json={"message": {"content": json.dumps({"answer": value})}})

    return Ollama(httpx.Client(base_url="http://ollama", transport=httpx.MockTransport(mock)), settings.SYNTHETIC_MODEL), calls


ROOT = "/api/surveys/1/synthetic-runs"


def test_run_progress_replay_skip_logic_export_and_isolation(scenario):
    session, queued, settings = scenario
    ollama, calls = ollama_mock(settings, invalid_first=True)
    with client_for() as client:
        invalid = client.post(ROOT, json={"audience": "  ", "requested_count": 1})
        assert invalid.status_code == 422
        assert client.post(ROOT, json={"audience": "Beekeepers", "requested_count": 101}).status_code == 422
        response = client.post(ROOT, json={"audience": " Beekeepers ", "requested_count": 2})
        assert response.status_code == 202
        assert response.json()["phase"] == "queued"
        run_id = response.json()["id"]
        path = f"{ROOT}/{run_id}"
        assert queued == [[run_id]]
        assert tasks.process_step(run_id, None, settings, ollama) == 0
        assert tasks.process_step(run_id, 0, settings, ollama) == 1
        assert tasks.process_step(run_id, 0, settings, ollama) == 1
        assert calls == [1, 1, 3]
        assert client.get(path).json()["percentage"] == 50
        assert client.get(path).json()["failed_count"] == 0
    # A fresh session/client can restore progress, including after a redelivery.
    with client_for() as client:
        assert client.get(ROOT).json()["runs"][0]["completed_count"] == 1
        with session.begin() as db:
            db.get(Question, 3).text = "Changed after the run started"
        assert tasks.process_step(run_id, 1, settings, ollama) is None
        assert tasks.process_step(run_id, 1, settings, ollama) is None
        assert client.get(path).json()["percentage"] == 100
        assert client.get(path).json()["phase"] == "completed"
        preview = client.get(f"{path}/responses").json()
        assert preview["response_type"] == "synthetic"
        assert len({row["persona_id"] for row in preview["responses"]}) == 2
        assert preview["responses"][0]["answers"] == [
            {"question_id": 1, "question_text": "Do you keep bees?", "value": "Yes"},
            {"question_id": 3, "question_text": "Hive products?", "value": "Honey,Wax"},
        ]
        rows = list(csv.DictReader(io.StringIO(client.get(f"{path}/export").text)))
        assert [row["response_type"] for row in rows] == ["synthetic", "synthetic"]
        assert rows[0]["Q2 Why not?"] == ""
        assert client.get("/api/surveys/1/responses").json() == []
        assert client.get("/api/analytics/dashboard").json()["total_responses"] == 0
        assert client.get("/api/fraud/scores").json() == []
    with session() as db:
        assert db.query(SyntheticResponse).count() == 2
    for user_id, expected in [(2, 403), (3, 404)]:
        with client_for(user_id) as client:
            for suffix in ("", "/responses", "/export"):
                assert client.get(f"{path}{suffix}").status_code == expected
            assert client.post(ROOT, json={"audience": "Beekeepers", "requested_count": 2}).status_code == expected


@pytest.mark.parametrize(("audience", "invalid", "available", "phase", "completed", "failed", "reason"), [
    ("Beekeepers", False, True, "shortfall", 2, 0, "Only 2 eligible personas"),
    ("Volcanologists", False, True, "shortfall", 0, 0, "No eligible personas"),
    ("Beekeepers", True, True, "shortfall", 0, 2, "invalid answer after retries"),
    ("Beekeepers", False, False, "failed", 0, 0, "Configured Ollama model"),
])
def test_shortfalls_and_errors(scenario, monkeypatch, audience, invalid, available, phase, completed, failed, reason):
    _, queued, settings = scenario
    ollama, calls = ollama_mock(settings, always_invalid=invalid, available=available)
    monkeypatch.setattr(tasks, "get_settings", lambda: settings)
    monkeypatch.setattr(tasks, "Ollama", lambda *_: ollama)
    with client_for() as client:
        run_id = client.post(ROOT, json={"audience": audience, "requested_count": 3}).json()["id"]
        while queued:
            tasks.generate_synthetic.run(*queued.pop(0))
        result = client.get(f"{ROOT}/{run_id}").json()
    assert result["phase"] == phase
    assert result["percentage"] == completed * 100 // 3
    assert result["completed_count"] == completed
    assert result["failed_count"] == failed
    assert reason in result["reason"]
    if invalid:
        assert calls == [1] * 6
