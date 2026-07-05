from fastapi import APIRouter, Depends, HTTPException
from app.models import User
from app.schemas import AIGenerateRequest, QuestionCandidate
from app.auth import require_role
from app.services.ai_service import generate_questions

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
