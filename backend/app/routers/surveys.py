import json
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, Survey, Question, BranchRule, Answer, SurveyCollector
from app.schemas import (
    SurveyCreate, SurveyResponse, SurveyDetail,
    QuestionCreate, QuestionResponse,
    BranchRuleCreate, BranchRuleResponse,
)
from app.auth import get_current_user, require_role
from app.workspace_access import require_survey
from app.services.analytics.service import enqueue_export, mark_survey_pending

router = APIRouter(prefix="/api/surveys", tags=["Surveys"])


@router.get("/", response_model=list[SurveyResponse])
def list_surveys(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """List surveys. Admin sees all, enumerator sees active surveys with open enumerator_app collector."""
    workspace_surveys = db.query(Survey).filter(Survey.workspace_id == current_user.workspace_id)
    if current_user.role in ("admin", "organization"):
        surveys = workspace_surveys.all()
    else:
        active_surveys = workspace_surveys.filter(Survey.is_active == True).all()
        closed_survey_ids = set(
            row[0] for row in db.query(SurveyCollector.survey_id)
            .filter(
                SurveyCollector.collector_type == "enumerator_app",
                SurveyCollector.status == "closed",
            )
            .all()
        )
        surveys = [s for s in active_surveys if s.id not in closed_survey_ids]
    return surveys


@router.post("/", response_model=SurveyResponse, status_code=status.HTTP_201_CREATED)
def create_survey(
    body: SurveyCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Create a new survey (admin only). Automatically creates default enumerator_app collector."""
    survey = Survey(title=body.title, description=body.description, created_by=admin.id, workspace_id=admin.workspace_id)
    db.add(survey)
    db.flush()

    collector = SurveyCollector(
        survey_id=survey.id,
        collector_type="enumerator_app",
        status="active",
        created_by=admin.id,
    )
    db.add(collector)
    db.commit()
    db.refresh(survey)
    return survey


@router.get("/{survey_id}", response_model=SurveyDetail)
def get_survey(survey_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Get survey detail with questions and branch rules."""
    survey = require_survey(db, survey_id, current_user)

    if current_user.role not in ("admin", "organization"):
        if not survey.is_active:
            raise HTTPException(status_code=400, detail="Survey is not active")
        collector = (
            db.query(SurveyCollector)
            .filter(
                SurveyCollector.survey_id == survey_id,
                SurveyCollector.collector_type == "enumerator_app",
            )
            .first()
        )
        if collector and collector.status != "active":
            raise HTTPException(
                status_code=410,
                detail="Enumerator collection channel is closed for this survey",
            )

    from app.submission_identity import survey_fingerprint
    result = SurveyDetail.model_validate(survey)
    result.definition_fingerprint = survey_fingerprint(survey)
    return result


@router.post("/{survey_id}/questions", response_model=QuestionResponse, status_code=status.HTTP_201_CREATED)
def add_question(
    survey_id: int,
    body: QuestionCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Add a question to a survey (admin only)."""
    survey = require_survey(db, survey_id, admin)
    question = Question(
        survey_id=survey_id,
        text=body.text,
        type=body.type,
        options_json=body.options_json,
        order=body.order,
        ai_generated=body.ai_generated or False,
    )
    db.add(question)
    flagged = mark_survey_pending(db, survey_id)
    db.commit()
    db.refresh(question)
    if flagged:
        enqueue_export()
    return question


@router.put("/{survey_id}/questions/{question_id}", response_model=QuestionResponse)
def update_question(
    survey_id: int,
    question_id: int,
    body: QuestionCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Update a question (admin only)."""
    require_survey(db, survey_id, admin)
    question = db.query(Question).filter(
        Question.id == question_id, Question.survey_id == survey_id
    ).first()
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")
    question.text = body.text
    question.type = body.type
    question.options_json = body.options_json
    question.order = body.order
    question.ai_generated = body.ai_generated or False
    # Questionnaire changed: re-flag processed analytics outbox rows so the
    # next export re-materializes under a new question_set_hash.
    flagged = mark_survey_pending(db, survey_id)
    db.commit()
    db.refresh(question)
    if flagged:
        enqueue_export()
    return question


@router.delete("/{survey_id}/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_question(
    survey_id: int,
    question_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Delete a question (admin only)."""
    require_survey(db, survey_id, admin)
    question = db.query(Question).filter(
        Question.id == question_id, Question.survey_id == survey_id
    ).first()
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")

    # Delete branch rules that reference this question (as source or destination)
    # before deleting the question to avoid FK constraint violations.
    db.query(BranchRule).filter(
        (BranchRule.from_question_id == question_id) |
        (BranchRule.to_question_id == question_id)
    ).delete(synchronize_session=False)

    # Delete answers referencing this question before deleting it.
    db.query(Answer).filter(Answer.question_id == question_id).delete(synchronize_session=False)

    db.delete(question)
    # Questionnaire changed (its answers just disappeared) — re-export.
    flagged = mark_survey_pending(db, survey_id)
    db.commit()
    if flagged:
        enqueue_export()


@router.post("/{survey_id}/branch-rules", response_model=list[BranchRuleResponse])
def save_branch_rules(
    survey_id: int,
    rules: list[BranchRuleCreate],
    db: Session = Depends(get_db),
    admin: User = Depends(require_role("admin")),
):
    """Replace all branch rules for a survey (admin only)."""
    survey = require_survey(db, survey_id, admin)
    # Validate that both from_question_id and to_question_id belong to survey_id
    valid_q_ids = {q.id for q in db.query(Question.id).filter(Question.survey_id == survey_id).all()}

    # Delete existing rules
    db.query(BranchRule).filter(BranchRule.survey_id == survey_id).delete()
    # Insert new rules
    new_rules = []
    for rule in rules:
        if rule.from_question_id not in valid_q_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Question ID {rule.from_question_id} (from) does not belong to survey {survey_id}",
            )
        if rule.to_question_id not in valid_q_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Question ID {rule.to_question_id} (to) does not belong to survey {survey_id}",
            )
        br = BranchRule(
            survey_id=survey_id,
            from_question_id=rule.from_question_id,
            condition_json=json.dumps(rule.condition_json),
            to_question_id=rule.to_question_id,
        )
        db.add(br)
        new_rules.append(br)
    db.commit()
    for r in new_rules:
        db.refresh(r)
    return new_rules


@router.get("/{survey_id}/branch-rules", response_model=list[BranchRuleResponse])
def get_branch_rules(
    survey_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get branch rules for a survey."""
    get_survey(survey_id, db, current_user)
    rules = db.query(BranchRule).filter(BranchRule.survey_id == survey_id).all()
    return rules
