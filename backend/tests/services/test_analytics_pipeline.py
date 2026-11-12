"""
tests/services/test_analytics_pipeline.py — SurveyGuard Parquet analytics pipeline.

Covers, using only existing dependencies (SQLAlchemy/SQLite, pandas, PyArrow,
duckdb, pytest):
* typed mapping of DB records → analytical rows (no blind string cast)
* schema versioning (question_set_hash + Parquet schema metadata)
* atomic publication + idempotent re-publish reflecting updates/deletions
* privacy: identifier/paradata fields never present, free-text fail-closed
* outbox claim/retry/checkpoint semantics: empty batch, bounded batch,
  duplicate delivery, stale-claim recovery, attempt cap → failed, retention
* DuckDB analytical aggregation correctness + bounds
"""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone

import pyarrow.parquet as pq
import pytest
from sqlalchemy import create_engine, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.database import Base
from app.models import User, Survey, Question, Response, Answer, AnalyticsOutbox
from app.services.analytics import export as ex
from app.services.analytics import queries as qy
from app.services.analytics import service as sv


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def tmp_analytics_dir(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "ANALYTICS_DATA_DIR", str(tmp_path / "analytics"))
    return str(tmp_path / "analytics")


@pytest.fixture()
def dbsession_factory():
    """SQLite sessionmaker (mirrors tests/routers/test_datasets_router.py)."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture()
def env(dbsession_factory, tmp_analytics_dir):
    """Fresh DB sessionmaker bound to the temp analytics dir."""
    return {"factory": dbsession_factory, "dir": tmp_analytics_dir}


def _seed_survey(factory) -> tuple[int, dict[str, int]]:
    """Create admin + survey with 5 questions; return (survey_id, qmap)."""
    session = factory()
    try:
        count = session.query(User).count()
        admin = User(name="Analyst", email=f"analyst{count}@t.org",
                     password_hash="x" * 20, role="admin")
        session.add(admin)
        session.flush()
        survey = Survey(title="Water access", created_by=admin.id)
        session.add(survey)
        session.flush()
        q_income = Question(survey_id=survey.id, text="Monthly income? $\u20b9?",
                            type="single_select", options_json='["low","high"]', order=1)
        q_children = Question(survey_id=survey.id, text="Number of children?",
                              type="single_select", order=2)
        q_owns = Question(survey_id=survey.id, text="Owns a water filter?",
                          type="single_select", order=3)
        q_joined = Question(survey_id=survey.id, text="Date of joining? ISO yy-mm",
                            type="single_select", order=4)
        q_notes = Question(survey_id=survey.id, text="Additional comments?",
                           type="free_text", order=5)
        session.add_all([q_income, q_children, q_owns, q_joined, q_notes])
        session.commit()
        qmap = {
            "income": q_income.id, "children": q_children.id, "owns": q_owns.id,
            "joined": q_joined.id, "notes": q_notes.id,
        }
        return survey.id, qmap
    finally:
        session.close()


def _submit(factory, survey_id: int, qmap: dict[str, int], responses: list[dict]):
    """responses: [{question_key: raw_value}] — creates Answers + outbox rows."""
    session = factory()
    try:
        for data in responses:
            r = Response(survey_id=survey_id,
                         submitted_at=datetime.now(timezone.utc))
            session.add(r)
            session.flush()
            session.add_all([
                Answer(response_id=r.id, question_id=qmap[k], value=v)
                for k, v in data.items()
            ])
            session.add(AnalyticsOutbox(response_id=r.id, survey_id=survey_id))
        session.commit()
    finally:
        session.close()


def _make_data(env) -> tuple[int, dict[str, int]]:
    survey_id, qmap = _seed_survey(env["factory"])
    _submit(env["factory"], survey_id, qmap, [
        {"income": "low", "children": "2", "owns": "true",
         "joined": "2026-01-15", "notes": "Reachable by bus; call 98765-43210"},
        {"income": "high", "children": "0", "owns": "false", "joined": "2026-02-20"},
    ])
    return survey_id, qmap


# ---------------------------------------------------------------------------
# Typed-value mapping (pure functions)
# ---------------------------------------------------------------------------

def test_naive_utc_normalizes_offsets():
    value = datetime(
        2026, 1, 1, 5, 30,
        tzinfo=timezone(timedelta(hours=5, minutes=30)),
    )
    assert ex._naive_utc(value) == datetime(2026, 1, 1, 0, 0)
    naive = datetime(2026, 1, 1, 0, 0)
    assert ex._naive_utc(naive) is naive


def test_parse_typed_value_full_classification():
    # boolean literals
    assert ex.parse_typed_value("true", "single_select")["value_bool"] is True
    assert ex.parse_typed_value("False", "single_select")["value_bool"] is False
    # numeric (including "1"/"0" as numeric, never bool)
    assert ex.parse_typed_value("42", "single_select")["value_num"] == 42.0
    assert ex.parse_typed_value("0", "single_select")["value_type"] == "numeric"
    assert ex.parse_typed_value("3.25", "single_select")["value_num"] == 3.25
    # NaN/inf stay text — not silently numeric-mapped
    assert ex.parse_typed_value("nan", "single_select")["value_type"] == "choice"
    assert ex.parse_typed_value("inf", "single_select")["value_type"] == "choice"
    # ISO date
    d = ex.parse_typed_value("2026-05-04", "single_select")
    assert d["value_type"] == "date" and d["value_date"] == date(2026, 5, 4)
    # choice
    assert ex.parse_typed_value("low", "single_select")["value_type"] == "choice"
    # multi_choice normalizations
    assert ex.parse_typed_value('["a","b"]', "multi_select")["value_json"] == '["a", "b"]'
    assert ex.parse_typed_value("a, b", "multi_select")["value_json"] == '["a", "b"]'
    # missing semantics
    assert ex.parse_typed_value(None, "single_select")["value_type"] == "missing"
    assert ex.parse_typed_value("", "single_select")["value_type"] == "missing"


# ---------------------------------------------------------------------------
# Analytical table building: schema, types, privacy, versioning
# ---------------------------------------------------------------------------

def test_build_survey_tables_maps_typed_columns(env):
    survey_id, qmap = _make_data(env)
    factory = env["factory"]
    session = factory()
    try:
        data, questions, responses = ex.build_survey_tables(session, survey_id)
        df = data.to_pandas()
        # 5 answers in r1 + 4 in r2 → one row per answer
        assert df.shape[0] == 9
        assert set(df["question_type"]) == {"single_select", "free_text"}
        assert list(df[df["question_id"] == qmap["children"]]["value_num"]) == [2.0, 0.0]
        assert list(df[df["question_id"] == qmap["owns"]]["value_bool"]) == [True, False]
        assert list(df[df["question_id"] == qmap["joined"]]["value_date"]) == \
            [date(2026, 1, 15), date(2026, 2, 20)]
        assert set(df["value_type"]) <= set(ex.VALUE_TYPES)
        # questionnaire fingerprint stamped on all rows
        assert df["question_set_hash"].nunique() == 1
        qs = session.query(Question).filter(Question.survey_id == survey_id).all()
        expected_hash = ex.question_set_hash(qs)
        assert df["question_set_hash"].iloc[0] == expected_hash
        assert len(expected_hash) == 16
        # questions metadata file content
        qdf = questions.to_pandas()
        assert qdf.shape[0] == 5
        assert list(qdf["order"]) == [1, 2, 3, 4, 5]
        # one submission snapshot row per response (not per answer)
        rdf = responses.to_pandas()
        assert rdf.shape[0] == 2
        assert set(rdf.columns) == {"response_id", "submitted_at"}
    finally:
        session.close()


def test_analytical_schema_excludes_identifiers_and_paradata():
    names = [f[0] for f in ex.ROW_FIELDS]
    for forbidden in ("gps_lat", "gps_lng", "gps_start_lat", "gps_end_lng",
                      "enumerator_id", "respondent_session_id", "collector_id",
                      "duration_seconds", "question_timings_json", "email",
                      "password_hash"):
        assert forbidden not in names


def test_free_text_fail_closed_redaction_when_presidio_down(env, monkeypatch):
    """Fail-closed is deterministic regardless of live Presidio availability."""
    monkeypatch.setattr(
        ex, "redact_free_text",
        lambda text, _cache=None: ("<REDACTION_UNAVAILABLE>", True),
    )
    survey_id, qmap = _make_data(env)
    session = env["factory"]()
    try:
        data, _, _ = ex.build_survey_tables(session, survey_id)
        df = data.to_pandas()
        notes = df[df["question_id"] == qmap["notes"]]
        assert len(notes) == 1
        # fail-closed: original value withheld, failure flagged on the row
        assert notes["value_text"].iloc[0] == "<REDACTION_UNAVAILABLE>"
        assert bool(notes["redaction_failed"].iloc[0]) is True
    finally:
        session.close()


def test_free_text_is_redacted_before_publication(env, monkeypatch):
    seen: list[str] = []

    def fake_redact(text, _cache=None):
        seen.append(text)
        return ("<REDACTED>", False)

    monkeypatch.setattr(ex, "redact_free_text", fake_redact)
    survey_id, qmap = _make_data(env)
    session = env["factory"]()
    try:
        data, _, _ = ex.build_survey_tables(session, survey_id)
    finally:
        session.close()
    notes = data.to_pandas()
    notes = notes[notes["question_id"] == qmap["notes"]]
    assert notes["value_text"].iloc[0] == "<REDACTED>"
    assert bool(notes["redaction_failed"].iloc[0]) is False
    # the raw free-text answer was only ever passed to the redactor
    assert seen and "98765" in seen[0]


def test_published_parquet_schema_metadata_and_layout(env):
    survey_id, _qmap = _make_data(env)
    session = env["factory"]()
    try:
        result = ex.publish_survey_tables(session, survey_id)
    finally:
        session.close()
    data_path, questions_path = ex.survey_files(survey_id)
    responses_path = ex.responses_file(survey_id)
    assert result["answers_published"] == 9
    assert result["responses_published"] == 2
    assert os.path.exists(data_path) and os.path.exists(questions_path)
    assert os.path.exists(responses_path)
    md = pq.read_metadata(data_path).metadata
    assert md[b"surveyguard.schema_version"] == str(ex.PARQUET_SCHEMA_VERSION).encode()
    assert md[b"surveyguard.question_set_hash"].decode() == result["question_set_hash"]
    assert pq.read_metadata(questions_path).num_rows == 5
    assert pq.read_metadata(responses_path).num_rows == 2

    # every published file resolves through one atomic `current` symlink
    survey_dir = os.path.dirname(os.path.dirname(data_path))
    current = os.path.join(survey_dir, "current")
    assert os.path.islink(current)
    gen_name = os.readlink(current)
    assert gen_name.startswith("gen-")
    assert os.path.isdir(os.path.join(survey_dir, gen_name))
    assert os.path.dirname(os.path.realpath(data_path)) == \
        os.path.realpath(os.path.join(survey_dir, gen_name))
    # no temp/symlink debris in the survey directory
    assert not [n for n in os.listdir(survey_dir) if n.startswith(".current")]


def test_republish_prunes_old_generations(env):
    survey_id, _qmap = _make_data(env)
    factory = env["factory"]
    _publish(factory, survey_id)
    _publish(factory, survey_id)
    _publish(factory, survey_id)

    data_path, _ = ex.survey_files(survey_id)
    survey_dir = os.path.dirname(os.path.dirname(data_path))
    gens = sorted(
        n for n in os.listdir(survey_dir)
        if n.startswith("gen-") and os.path.isdir(os.path.join(survey_dir, n))
    )
    # current + one previous generation are retained (reader grace window)
    assert len(gens) == 2
    assert os.readlink(os.path.join(survey_dir, "current")) in gens
    for name in gens:
        for fname in ("data.parquet", "questions.parquet", "responses.parquet"):
            assert os.path.getsize(os.path.join(survey_dir, name, fname)) > 0


def test_republish_reflects_source_data_deletions(env):
    survey_id, qmap = _make_data(env)
    factory = env["factory"]
    first = _publish(factory, survey_id)
    assert first["answers_published"] == 9

    session = factory()
    try:
        # source-of-truth deletion: all 'children' answers removed
        session.execute(
            update(Answer).where(Answer.question_id == qmap["children"]).values(value=None)
        )
        session.commit()
    finally:
        session.close()
    second = _publish(factory, survey_id)
    assert second["answers_published"] == 9  # rows retained, marked missing
    df = pq.read_table(second["data_path"]).to_pandas()
    assert set(df[df["question_id"] == qmap["children"]]["value_type"]) == {"missing"}


def _publish(factory, survey_id):
    session = factory()
    try:
        return ex.publish_survey_tables(session, survey_id)
    finally:
        session.close()


def test_delete_survey_files_retention(env):
    survey_id, _qmap = _make_data(env)
    _publish(env["factory"], survey_id)
    data_path, _ = ex.survey_files(survey_id)
    assert os.path.exists(data_path)
    assert ex.delete_survey_files(survey_id) is True
    assert not os.path.exists(os.path.dirname(data_path))
    assert ex.delete_survey_files(survey_id + 999) is False


# ---------------------------------------------------------------------------
# Outbox claim / checkpoint semantics
# ---------------------------------------------------------------------------

def test_empty_batch_claims_nothing(env):
    factory = env["factory"]
    summary = sv.process_pending_outbox(
        db=factory(), session_factory=factory)
    assert summary["claimed"] == 0


def test_outbox_ingestion_is_idempotent_per_response(env):
    survey_id, qmap = _seed_survey(env["factory"])
    _submit(env["factory"], survey_id, qmap, [{"income": "low"}])
    session = env["factory"]()
    try:
        count_before = session.query(AnalyticsOutbox).count()
        sv.add_outbox_row(session, response_id=1, survey_id=survey_id)
        try:
            session.commit()
        except Exception:
            session.rollback()
        count_after = session.query(AnalyticsOutbox).count()
        assert count_before == count_after == 1
    finally:
        session.close()


def test_bounded_batch_and_full_drain(env):
    survey_id, qmap = _seed_survey(env["factory"])
    _submit(env["factory"], survey_id, qmap, [
        {"income": "low"}, {"income": "high"}, {"owns": "true"},
        {"children": "3"}, {"joined": "2026-03-01"},
    ])
    factory = env["factory"]

    # bounded: only a limited slice claimed per run
    own_db = factory()
    try:
        summary = sv.process_pending_outbox(
            db=own_db, claim_limit=3, session_factory=factory)
        assert summary["claimed"] == 3
    finally:
        own_db.close()

    session = factory()
    try:
        assert session.query(AnalyticsOutbox).filter(
            AnalyticsOutbox.status == "processed").count() == 3
        assert session.query(AnalyticsOutbox).filter(
            AnalyticsOutbox.status == "pending").count() == 2
        assert not session.query(AnalyticsOutbox).filter(
            AnalyticsOutbox.status.in_(["failed", "deleted"])).count()
    finally:
        session.close()

    # drain: remaining rows processed on the next run
    own_db = factory()
    try:
        summary = sv.process_pending_outbox(
            db=own_db, session_factory=factory)
        assert summary["claimed"] == 2
        assert summary["succeeded"] == 2
    finally:
        own_db.close()

    # idempotence/duplicate delivery: nothing pending remains
    own_db = factory()
    try:
        summary = sv.process_pending_outbox(
            db=own_db, session_factory=factory)
        assert summary["claimed"] == 0
    finally:
        own_db.close()

    # published files exist and contain all 5 rows (5 answered questions
    # across the 5 single-answer responses)
    data_path, _q = ex.survey_files(survey_id)
    assert pq.read_metadata(data_path).num_rows == 5


def test_stale_processing_claim_recovered(env):
    survey_id, qmap = _seed_survey(env["factory"])
    _submit(env["factory"], survey_id, qmap, [{"income": "low"}])
    factory = env["factory"]

    # simulate a worker crash right after claiming (stale heartbeat)
    session = factory()
    try:
        session.query(AnalyticsOutbox).update({
            "status": "processing",
            "attempts": 1,
            "last_attempted_at": datetime(2026, 1, 1),
        })
        session.commit()
    finally:
        session.close()

    own_db = factory()
    try:
        summary = sv.process_pending_outbox(db=own_db, session_factory=factory)
        # the stale 'processing' row was reclaimed and completed
        assert summary["claimed"] == 1
        assert summary["succeeded"] == 1
        assert summary["surveys_processed"][0]["answers"] == 1
    finally:
        own_db.close()


def test_rows_stay_pending_on_failure_until_attempts_cap(env, monkeypatch):
    survey_id, qmap = _seed_survey(env["factory"])
    _submit(env["factory"], survey_id, qmap, [{"income": "low"}])
    factory = env["factory"]

    def boom(db, survey_id, base_dir=None):
        raise RuntimeError("disk full")

    monkeypatch.setattr(sv, "publish_survey_tables", boom)
    own_db = factory()
    try:
        summary = sv.process_pending_outbox(
            db=own_db, session_factory=factory, max_attempts=2)
        assert summary["failed"] == 1
    finally:
        own_db.close()

    session = factory()
    try:
        row = session.query(AnalyticsOutbox).one()
        # attempt 1 failed, back to pending as a persistent retry checkpoint
        assert row.status == "pending"
        assert row.attempts == 1
    finally:
        session.close()

    own_db = factory()
    try:
        sv.process_pending_outbox(db=own_db, session_factory=factory,
                                  max_attempts=2)
    finally:
        own_db.close()

    session = factory()
    try:
        row = session.query(AnalyticsOutbox).one()
        assert row.status == "failed"  # attempts exhausted, error recorded
        assert "RuntimeError" in (row.error_message or "")
    finally:
        session.close()


def test_questionnaire_change_resets_retry_budget(env):
    """A questionnaire edit must be able to revive a permanently failed row."""
    survey_id, qmap = _seed_survey(env["factory"])
    _submit(env["factory"], survey_id, qmap, [{"income": "low"}])
    factory = env["factory"]

    session = factory()
    try:
        session.query(AnalyticsOutbox).update({
            "status": "failed",
            "attempts": 5,
            "error_message": "disk full",
            "last_attempted_at": datetime(2026, 1, 1),
        })
        session.commit()
        assert sv.mark_survey_pending(session, survey_id) == 1
        session.commit()
    finally:
        session.close()

    session = factory()
    try:
        row = session.query(AnalyticsOutbox).one()
        assert row.status == "pending"
        assert row.attempts == 0
        assert row.error_message is None
        assert row.last_attempted_at is None
    finally:
        session.close()

    # and the revived row is processed on the next export
    own_db = factory()
    try:
        summary = sv.process_pending_outbox(db=own_db, session_factory=factory)
        assert summary["succeeded"] == 1
    finally:
        own_db.close()


def test_retention_sweep_for_deleted_survey(env):
    survey_id, qmap = _make_data(env)
    factory = env["factory"]
    _publish(factory, survey_id)
    data_path, _ = ex.survey_files(survey_id)
    assert os.path.exists(data_path)

    session = factory()
    try:
        survey = session.get(Survey, survey_id)
        session.delete(survey)
        session.commit()
    finally:
        session.close()

    own_db = factory()
    try:
        summary = sv.process_pending_outbox(db=own_db, session_factory=factory)
        assert summary["retention_deleted"] == 2  # one outbox row per response
        assert summary["surveys_removed"] == 1
        assert summary["surveys_processed"] == []
    finally:
        own_db.close()
    assert not os.path.exists(data_path)


def test_retention_sweep_removes_files_after_rows_were_processed(env):
    """Deleting an already-exported survey must not leave files readable."""
    survey_id, _qmap = _make_data(env)
    factory = env["factory"]
    own_db = factory()
    try:
        sv.process_pending_outbox(db=own_db, session_factory=factory)
    finally:
        own_db.close()
    data_path, _ = ex.survey_files(survey_id)
    assert os.path.exists(data_path)

    session = factory()
    try:
        assert not session.query(AnalyticsOutbox).filter(
            AnalyticsOutbox.status == "pending").count()
        session.delete(session.get(Survey, survey_id))
        session.commit()
    finally:
        session.close()

    own_db = factory()
    try:
        summary = sv.process_pending_outbox(db=own_db, session_factory=factory)
        assert summary["claimed"] == 0
        assert summary["surveys_removed"] == 1
    finally:
        own_db.close()
    assert not os.path.exists(data_path)


# ---------------------------------------------------------------------------
# DuckDB analytical queries
# ---------------------------------------------------------------------------

def test_duckdb_summary_and_distribution(env):
    survey_id, qmap = _make_data(env)
    _publish(env["factory"], survey_id)
    base = env["dir"]

    summary = qy.submission_summary(survey_id, base=base)
    assert summary["responses"] == 2
    assert summary["answers"] == 9
    assert summary["questions"] == 5
    assert summary["first_submitted"] and summary["last_submitted"]

    dist = qy.answer_distribution(survey_id, qmap["income"], base=base)
    assert dist["answered_responses"] == 2
    assert {"value": "low", "value_type": "choice", "count": 1} in dist["categories"]
    assert {"value": "high", "value_type": "choice", "count": 1} in dist["categories"]

    multi = _seed_and_submit_multi(env)
    dist_multi = qy.answer_distribution(multi[0], multi[1], base=base)
    assert dist_multi["options"] == [
        {"option": "rice", "count": 2}, {"option": "wheat", "count": 1},
    ]


def _seed_and_submit_multi(env):
    factory = env["factory"]
    session = factory()
    try:
        admin = session.query(User).filter_by(role="admin").first()
        survey = Survey(title="Crops", created_by=admin.id)
        session.add(survey)
        session.flush()
        q_crops = Question(survey_id=survey.id, text="Crops grown?",
                           type="multi_select", order=1)
        session.add(q_crops)
        session.commit()
        sid, qid = survey.id, q_crops.id
    finally:
        session.close()
    _submit(factory, sid, {"crops": qid}, [
        {"crops": '["rice","wheat"]'},
        {"crops": "rice"},
    ])
    _publish(factory, sid)
    return sid, qid


def test_duckdb_numeric_summary(env):
    survey_id, qmap = _make_data(env)
    _env_int = env["factory"]
    extra = {"income": "low", "children": "8", "owns": "true", "joined": "2026-03-02"}
    _submit(_env_int, survey_id, qmap, [extra])
    _publish(_env_int, survey_id)

    s = qy.numeric_summary(survey_id, qmap["children"], base=env["dir"])
    assert s["numeric_answers"] == 3
    assert s["min"] == 0.0 and s["max"] == 8.0
    assert s["mean"] == pytest.approx((0 + 2 + 8) / 3)
    assert s["percentiles"]["p50"] == pytest.approx(2.0)


def test_numeric_summary_is_not_silently_truncated(env):
    """Aggregates must cover every row, not a fixed-size prefix."""
    survey_id, qmap = _seed_survey(env["factory"])
    factory = env["factory"]
    session = factory()
    try:
        r = Response(survey_id=survey_id,
                     submitted_at=datetime.now(timezone.utc))
        session.add(r)
        session.flush()
        session.bulk_insert_mappings(Answer, [
            {"response_id": r.id, "question_id": qmap["children"], "value": "1"}
            for _ in range(10_050)
        ])
        session.add(AnalyticsOutbox(response_id=r.id, survey_id=survey_id))
        session.commit()
    finally:
        session.close()
    _publish(factory, survey_id)

    s = qy.numeric_summary(survey_id, qmap["children"], base=env["dir"])
    assert s["numeric_answers"] == 10_050
    assert s["mean"] == pytest.approx(1.0)


def test_duckdb_trend_and_missing(env):
    survey_id, qmap = _make_data(env)
    _publish(env["factory"], survey_id)
    base = env["dir"]

    trend = qy.response_trend(survey_id, base=base)
    assert trend["survey_id"] == survey_id
    assert sum(p["count"] for p in trend["trend"]) == 2

    miss = qy.missing_response_analysis(survey_id, base=base)
    assert miss["total_responses"] == 2
    questions = {q["question_id"]: q for q in miss["questions"]}
    assert questions[qmap["owns"]]["answered_responses"] == 2
    assert questions[qmap["joined"]]["answered_responses"] == 2
    notes = questions[qmap["notes"]]
    assert notes["answered_responses"] == 1
    # survey has 2 total responses; notes unanswered by 1 respondent
    assert 2 - notes["answered_responses"] == 1


def test_empty_submission_and_blank_answer_semantics(env):
    """Submissions are counted from the snapshot, not from answer rows.

    - a zero-answer submission must appear in counts/trends/missing analysis
    - a blank answer is a *non-answer* for the missing table but remains an
      answer row (so it is visible as a skipped answer in the summary)
    """
    survey_id, qmap = _seed_survey(env["factory"])
    factory = env["factory"]
    _submit(factory, survey_id, qmap, [
        {"income": "low"},   # answered
        {},                  # zero-answer submission
        {"income": ""},      # blank answer (stored as value_type=missing)
    ])
    _publish(factory, survey_id)
    base = env["dir"]

    summary = qy.submission_summary(survey_id, base=base)
    assert summary["responses"] == 3
    assert summary["answers"] == 2          # answered + blank row
    assert summary["missing_answers"] == 1  # the blank row

    trend = qy.response_trend(survey_id, base=base)
    assert sum(p["count"] for p in trend["trend"]) == 3

    miss = qy.missing_response_analysis(survey_id, base=base)
    assert miss["total_responses"] == 3
    income = next(q for q in miss["questions"] if q["question_id"] == qmap["income"])
    assert income["answered_responses"] == 1  # blank is not an answer


def test_trend_window_uses_most_recent_days(env):
    survey_id, qmap = _seed_survey(env["factory"])
    factory = env["factory"]
    now = datetime.now(timezone.utc)
    session = factory()
    try:
        for when in (now - timedelta(days=200), now - timedelta(days=2)):
            r = Response(survey_id=survey_id, submitted_at=when)
            session.add(r)
            session.flush()
            session.add(Answer(response_id=r.id, question_id=qmap["income"], value="low"))
            session.add(AnalyticsOutbox(response_id=r.id, survey_id=survey_id))
        session.commit()
    finally:
        session.close()
    _publish(factory, survey_id)

    trend = qy.response_trend(survey_id, limit_days=30, base=env["dir"])
    assert sum(p["count"] for p in trend["trend"]) == 1
    wide = qy.response_trend(survey_id, limit_days=366, base=env["dir"])
    assert sum(p["count"] for p in wide["trend"]) == 2


def test_survey_without_questions_still_publishes_submission_snapshot(env):
    """A zero-answer submission to a question-less survey is still data."""
    factory = env["factory"]
    session = factory()
    try:
        admin = User(name="Analyst", email="analyst-empty@t.org",
                     password_hash="x" * 20, role="admin")
        session.add(admin)
        session.flush()
        survey = Survey(title="Empty", created_by=admin.id)
        session.add(survey)
        session.flush()
        r = Response(survey_id=survey.id,
                     submitted_at=datetime.now(timezone.utc))
        session.add(r)
        session.flush()
        session.add(AnalyticsOutbox(response_id=r.id, survey_id=survey.id))
        session.commit()
        survey_id = survey.id
    finally:
        session.close()

    _publish(factory, survey_id)
    base = env["dir"]
    assert qy.has_published_data(survey_id, base=base)
    summary = qy.submission_summary(survey_id, base=base)
    assert summary["responses"] == 1
    assert summary["answers"] == 0
    assert summary["questions"] == 0
    assert sum(p["count"] for p in qy.response_trend(survey_id, base=base)["trend"]) == 1
    miss = qy.missing_response_analysis(survey_id, base=base)
    assert miss["total_responses"] == 1
    assert miss["questions"] == []


def test_duckdb_queries_raise_when_no_data_published(env):
    survey_id, qmap = _seed_survey(env["factory"])
    with pytest.raises(qy.AnalyticsDataUnavailable):
        qy.submission_summary(survey_id, base=env["dir"])
    with pytest.raises(qy.AnalyticsDataUnavailable):
        qy.answer_distribution(survey_id, qmap["income"], base=env["dir"])
    with pytest.raises(qy.AnalyticsDataUnavailable):
        qy.response_trend(survey_id, base=env["dir"])
    with pytest.raises(qy.AnalyticsDataUnavailable):
        qy.missing_response_analysis(survey_id, base=env["dir"])
