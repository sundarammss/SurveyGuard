"""AI-powered survey question generation using LiteLLM."""
import json
import os
import re
from app.config import get_settings
from app.schemas import QuestionCandidate, BranchSuggestion, BranchConditionSuggestion, QuestionSummary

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

    # Read the API key fresh from env every call (bypasses lru_cache staleness)
    api_key = os.environ.get("OPENROUTER_API_KEY") or settings.LLM_API_KEY
    model = os.environ.get("LLM_MODEL") or settings.LLM_MODEL

    if not api_key or not api_key.startswith("sk-or-v1-"):
        raise ValueError(
            "OPENROUTER_API_KEY is not set or is invalid. "
            "It must start with 'sk-or-v1-'. "
            "Get a free key at https://openrouter.ai/settings/keys and set it in backend/.env"
        )

    try:
        response = litellm.completion(
            model=model,
            api_key=api_key,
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


def suggest_branch_logic(questions: list[QuestionSummary]) -> list[BranchSuggestion]:
    """Use an LLM to suggest meaningful branch/skip rules for a survey.

    Args:
        questions: List of QuestionSummary objects (id, text, type, options).

    Returns:
        List of BranchSuggestion objects with from/to IDs, condition, and rationale.
    """
    import litellm

    if len(questions) < 2:
        raise ValueError("Need at least 2 questions to suggest branch logic.")

    # Build readable question list for the prompt
    q_lines = []
    for q in questions:
        opts = ", ".join(q.options) if q.options else "(open text)"
        q_lines.append(f"  Q{q.id} [{q.type}]: \"{q.text}\" | options: {opts}")
    questions_text = "\n".join(q_lines)

    valid_ids = [q.id for q in questions]

    system_prompt = f"""You are a survey design expert specialising in conditional/skip logic.

Here are the questions in this survey (id, type, text, answer options):
{questions_text}

Your task: Suggest smart branch rules that improve the survey flow.
A branch rule means: "If the answer to question A matches condition C, skip to question B."

Rules for good suggestions:
- Only create rules where the answer genuinely determines relevance of a later question
- Prefer rules with 'equals' operator on specific option values
- Never suggest a rule from a question to itself
- Never suggest skipping backwards (to_question_id must be a HIGHER id than from_question_id)
- Only use question IDs from this list: {valid_ids}
- Only use option values that actually exist for that question
- Aim for 2-5 high-quality suggestions (not every possible combination)

Return ONLY a JSON array (no other text) in this exact format:
[
  {{
    "from_question_id": <int>,
    "condition": {{
      "operator": "equals",
      "value": "<exact option text>"
    }},
    "to_question_id": <int>,
    "rationale": "<one sentence explaining why this skip makes sense>"
  }}
]

Operator must be one of: equals, not_equals, contains"""

    # Read API key fresh
    api_key = os.environ.get("OPENROUTER_API_KEY") or settings.LLM_API_KEY
    model = os.environ.get("LLM_MODEL") or settings.LLM_MODEL

    if not api_key or not api_key.startswith("sk-or-v1-"):
        raise ValueError(
            "OPENROUTER_API_KEY is not set or invalid. "
            "Get a free key at https://openrouter.ai/settings/keys"
        )

    try:
        response = litellm.completion(
            model=model,
            api_key=api_key,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": "Suggest branch logic rules for this survey."},
            ],
            temperature=0.4,   # lower temp for more deterministic rule output
        )

        content = response.choices[0].message.content.strip()

        # Extract JSON array from response
        json_match = re.search(r'\[[\s\S]*\]', content)
        if not json_match:
            raise ValueError("Could not parse LLM response as a JSON array")

        raw_suggestions = json.loads(json_match.group())

        valid_id_set = set(valid_ids)
        suggestions: list[BranchSuggestion] = []

        for item in raw_suggestions:
            from_id = item.get("from_question_id")
            to_id = item.get("to_question_id")
            cond = item.get("condition", {})
            rationale = item.get("rationale", "")

            # Validate IDs exist in the survey
            if from_id not in valid_id_set or to_id not in valid_id_set:
                continue
            # No self-loops
            if from_id == to_id:
                continue
            # Only skip forwards
            if to_id <= from_id:
                continue
            operator = cond.get("operator", "equals")
            if operator not in ("equals", "not_equals", "contains"):
                operator = "equals"
            value = str(cond.get("value", "")).strip()
            if not value:
                continue

            suggestions.append(BranchSuggestion(
                from_question_id=from_id,
                condition=BranchConditionSuggestion(operator=operator, value=value),
                to_question_id=to_id,
                rationale=rationale,
            ))

        return suggestions

    except json.JSONDecodeError as e:
        raise ValueError(f"Failed to parse LLM branch suggestions: {str(e)}")
    except Exception as e:
        if "litellm" in str(getattr(type(e), "__module__", "") or ""):
            raise ValueError(f"LLM API error: {str(e)}")
        raise
