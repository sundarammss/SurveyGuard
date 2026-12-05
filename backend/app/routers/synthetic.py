"""Workspace-scoped synthetic generation, preview and export."""
import csv
import io
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from app.auth import require_role
from app.config import get_settings
from app.database import get_db
from app.models import SyntheticResponse, SyntheticRun, User
from app.services.synthetic.generation import RunError, survey_snapshot
from app.services.synthetic.personas import RETRIEVAL_DETAIL, RETRIEVAL_MODE
from app.services.synthetic.tasks import fail_run, generate_synthetic
from app.submission_identity import survey_fingerprint
from app.workspace_access import require_survey

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/surveys/{survey_id}/synthetic-runs", tags=["Synthetic responses"])
Database = Annotated[Session, Depends(get_db)]
Manager = Annotated[User, Depends(require_role("admin"))]


class RunRequest(BaseModel):
    audience: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
    requested_count: Annotated[int, Field(strict=True, ge=1)]


def run_status(run):
    return dict(
        id=run.id, phase=run.phase, audience=run.audience,
        requested_count=run.requested_count, completed_count=run.completed_count,
        failed_count=run.failed_count, percentage=100 * run.completed_count // run.requested_count,
        reason=run.reason, retrieval_mode=run.retrieval_mode, retrieval_detail=RETRIEVAL_DETAIL,
        definition_fingerprint=run.definition_fingerprint, created_at=run.created_at,
    )


def require_run(survey_id, run_id, db, user):
    require_survey(db, survey_id, user)
    run = db.get(SyntheticRun, run_id)
    if run is None or run.survey_id != survey_id:
        raise HTTPException(404, "Synthetic run not found")
    return run


@router.get("")
def list_runs(survey_id: int, db: Database, user: Manager, before_id: int | None = None):
    require_survey(db, survey_id, user)
    query = db.query(SyntheticRun).filter(SyntheticRun.survey_id == survey_id)
    if before_id is not None:
        query = query.filter(SyntheticRun.id < before_id)
    runs = query.order_by(SyntheticRun.id.desc()).limit(51).all()
    return dict(
        max_responses=get_settings().SYNTHETIC_MAX_RESPONSES,
        retrieval_mode=RETRIEVAL_MODE, retrieval_detail=RETRIEVAL_DETAIL,
        runs=[run_status(run) for run in runs[:50]], next_before_id=runs[49].id if len(runs) > 50 else None,
    )


@router.post("", status_code=202)
def create_run(survey_id: int, body: RunRequest, db: Database, user: Manager):
    survey = require_survey(db, survey_id, user)
    maximum = get_settings().SYNTHETIC_MAX_RESPONSES
    if body.requested_count > maximum:
        raise HTTPException(422, f"Request at most {maximum} synthetic responses.")
    try:
        snapshot = survey_snapshot(survey)
    except RunError as exc:
        raise HTTPException(422, str(exc)) from exc
    run = SyntheticRun(
        survey_id=survey_id, created_by=user.id, audience=body.audience, requested_count=body.requested_count,
        snapshot=snapshot, definition_fingerprint=survey_fingerprint(survey),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    result = run_status(run)
    try:
        generate_synthetic.apply_async(args=[run.id], retry=False)
    except Exception:
        logger.exception("Could not queue synthetic run %s", run.id)
        fail_run(run.id, "The generation job could not be queued. Check that Redis is available.")
        db.rollback()
        result = run_status(db.get(SyntheticRun, run.id))
    return result


@router.get("/{run_id}")
def get_run(survey_id: int, run_id: int, db: Database, user: Manager):
    return run_status(require_run(survey_id, run_id, db, user))


def response_query(db, run_id):
    return db.query(SyntheticResponse).filter(SyntheticResponse.run_id == run_id).order_by(SyntheticResponse.position)


@router.get("/{run_id}/responses")
def preview(
    survey_id: int, run_id: int, db: Database, user: Manager,
    offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    run = require_run(survey_id, run_id, db, user)
    rows = response_query(db, run_id).offset(offset).limit(limit).all()
    questions = {question["id"]: question["text"] for question in run.snapshot["questions"]}
    return dict(
        response_type="synthetic",
        responses=[
            dict(persona_id=row.persona_id, answers=[
                {**answer, "question_text": questions[answer["question_id"]]} for answer in row.answers
            ]) for row in rows
        ],
    )


def csv_cell(value):
    # Survey text and generated text may be opened in spreadsheet applications.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")) else value


@router.get("/{run_id}/export")
def export(survey_id: int, run_id: int, db: Database, user: Manager):
    run = require_run(survey_id, run_id, db, user)
    questions = run.snapshot["questions"]
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["response_type", "synthetic_run_id", "persona_id", "survey_definition_fingerprint", *(
        csv_cell(f"Q{question['id']} {question['text']}") for question in questions
    )])
    for row in response_query(db, run_id):
        values = {answer["question_id"]: answer["value"] for answer in row.answers}
        writer.writerow(["synthetic", run_id, row.persona_id, run.definition_fingerprint, *(
            csv_cell(values.get(question["id"], "")) for question in questions
        )])
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv", headers={
        "Content-Disposition": f'attachment; filename="survey-{survey_id}-synthetic-run-{run_id}.csv"',
    })
