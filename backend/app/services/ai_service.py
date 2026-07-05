"""AI-powered survey question generation using LiteLLM."""
import json
import re
from app.config import get_settings
from app.schemas import QuestionCandidate

settings = get_settings()

LEADING_PHRASES = [
    "don't you think", "wouldn't you agree", "isn't it true",
    "obviously", "clearly", "everyone knows",
]


def validate_question(text: str, question_type: str, options: list[str] | None) -> tuple[str, str]:
    """Validate a single question candidate.

    Returns (status, notes) tuple where status is 'valid' or 'invalid'.
    """
    notes = []
    if len(text.strip()) <= 10:
        notes.append("Question text is too short (must be > 10 chars)")

    if question_type in ("single_select", "multi_select"):
        if not options or len(options) < 2:
            notes.append("MCQ must have at least 2 options")

    text_lower = text.lower()
    for phrase in LEADING_PHRASES:
        if phrase in text_lower:
            notes.append(f"Contains leading phrasing: '{phrase}'")

    if notes:
        return "invalid", "; ".join(notes)
    return "valid", ""


def generate_questions(topic: str, n: int = 5, question_type: str = "single_select") -> list[QuestionCandidate]:
    """Generate survey questions using an LLM.

    Args:
        topic: The survey topic to generate questions for.
        n: Number of questions to generate.
        question_type: Type of questions (single_select, multi_select, free_text).

    Returns:
        List of QuestionCandidate objects with validation status.
    """
    import litellm

    system_prompt = f"""You are a survey methodology expert. Generate exactly {n} survey questions about the topic: "{topic}".

Question type: {question_type}

Return a JSON array of objects with this structure:
{{
  "questions": [
    {{
      "text": "The question text",
      "type": "{question_type}",
      "options": ["Option 1", "Option 2", "Option 3", "Option 4"]
    }}
  ]
}}

Rules:
- For single_select and multi_select: include 3-6 realistic answer options
- For free_text: set options to null
- Questions should be neutral, unbiased, and professionally worded
- Questions should be relevant to the topic
- Avoid leading or loaded questions
- Return ONLY the JSON, no other text"""

    try:
        response = litellm.completion(
            model=settings.LLM_MODEL,
            api_key=settings.LLM_API_KEY,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Generate {n} {question_type} survey questions about: {topic}"},
            ],
            temperature=0.7,
        )

        content = response.choices[0].message.content.strip()

        # Try to extract JSON from the response
        json_match = re.search(r'\{[\s\S]*\}', content)
        if json_match:
            data = json.loads(json_match.group())
        else:
            # Try parsing as array
            json_match = re.search(r'\[[\s\S]*\]', content)
            if json_match:
                data = {"questions": json.loads(json_match.group())}
            else:
                raise ValueError("Could not parse LLM response as JSON")

        questions_data = data.get("questions", data if isinstance(data, list) else [])

        candidates = []
        for q in questions_data:
            text = q.get("text", "")
            qtype = q.get("type", question_type)
            options = q.get("options", None)

            v_status, notes = validate_question(text, qtype, options)

            candidates.append(QuestionCandidate(
                text=text,
                type=qtype,
                options=options,
                validation_status=v_status,
                validation_notes=notes or None,
            ))

        return candidates

    except json.JSONDecodeError as e:
        raise ValueError(f"Failed to parse LLM response: {str(e)}")
    except Exception as e:
        if "litellm" in str(getattr(type(e), "__module__", "") or ""):
            raise ValueError(f"LLM API error: {str(e)}")
        raise
