from fastapi import APIRouter, Depends, HTTPException
from app.models import User
from app.schemas import AIGenerateRequest, QuestionCandidate, BranchSuggestionRequest, BranchSuggestion
from app.auth import require_role
from app.services.ai_service import generate_questions, suggest_branch_logic

router = APIRouter(prefix="/api/ai", tags=["AI"])


@router.post("/generate-questions", response_model=list[QuestionCandidate])
def generate_ai_questions(
    body: AIGenerateRequest,
    admin: User = Depends(require_role("admin")),
):
    """Generate survey questions using AI (admin only)."""
    try:
        candidates = generate_questions(body.topic, body.n, body.question_type)
        return candidates
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI generation failed: {str(e)}")


@router.post("/suggest-branch-logic", response_model=list[BranchSuggestion])
def suggest_ai_branch_logic(
    body: BranchSuggestionRequest,
    admin: User = Depends(require_role("admin")),
):
    """Suggest branch/skip logic rules for a survey using AI (admin only)."""
    try:
        suggestions = suggest_branch_logic(body.questions)
        return suggestions
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI suggestion failed: {str(e)}")
