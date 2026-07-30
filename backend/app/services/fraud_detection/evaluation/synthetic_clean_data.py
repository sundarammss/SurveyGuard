"""
synthetic_clean_data.py — Reproducible clean synthetic response generator.
"""
from __future__ import annotations

import json
from typing import Optional, Any
import numpy as np
from sqlalchemy.orm import Session

from app.models import Survey, Question, Response
from app.services.fraud_detection.evaluation.injectors import (
    MockResponse,
    MockAnswer,
    MockQuestion,
    clone_response,
)


def generate_clean_responses(
    survey: Any,
    n_enumerators: int = 5,
    n_responses_per_enumerator: int = 10,
    seed: int = 42,
) -> list[MockResponse]:
    """Generate realistic, clean 'normal' responses deterministically."""
    rng = np.random.default_rng(seed)

    # Extract questions from survey object or mock survey
    questions = []
    raw_questions = getattr(survey, "questions", [])
    for q in raw_questions:
        q_id = getattr(q, "id", len(questions) + 1)
        q_text = getattr(q, "text", f"Question {q_id}")
        q_type = getattr(q, "type", "single_select")
        opts_raw = getattr(q, "options_json", None) or getattr(q, "options", [])
        if isinstance(opts_raw, str):
            try:
                opts = json.loads(opts_raw)
            except Exception:
                opts = ["Option A", "Option B", "Option C"]
        elif isinstance(opts_raw, list):
            opts = opts_raw
        else:
            opts = ["Option A", "Option B", "Option C"]

        if not opts and q_type != "free_text":
            opts = ["Option A", "Option B", "Option C"]

        questions.append(MockQuestion(id=q_id, text=q_text, type=q_type, options=opts))

    if not questions:
        # Fallback default questions if survey has none
        questions = [
            MockQuestion(id=1, text="Age Group", type="single_select", options=["18-25", "26-40", "41-60", "60+"]),
            MockQuestion(id=2, text="Satisfaction", type="single_select", options=["High", "Medium", "Low"]),
            MockQuestion(id=3, text="Feedback", type="free_text", options=[]),
        ]

    responses: list[MockResponse] = []
    resp_counter = 1

    for enum_idx in range(1, n_enumerators + 1):
        # Per-enumerator baseline speed and GPS centroid
        enum_base_duration_s = rng.uniform(35.0, 60.0)
        enum_centroid_lat = 12.9716 + rng.uniform(-0.05, 0.05)
        enum_centroid_lng = 77.5946 + rng.uniform(-0.05, 0.05)

        for _ in range(n_responses_per_enumerator):
            # Duration jitter (+-15%)
            duration_s = float(enum_base_duration_s * rng.uniform(0.85, 1.15))
            duration_ms = int(duration_s * 1000)

            # GPS jitter (small ~100-300m)
            gps_lat = float(enum_centroid_lat + rng.uniform(-0.002, 0.002))
            gps_lng = float(enum_centroid_lng + rng.uniform(-0.002, 0.002))

            # Build per-question answers
            answers: list[MockAnswer] = []
            timings = []
            rem_ms = duration_ms

            for q_idx, q in enumerate(questions):
                # Distribute duration
                if q_idx == len(questions) - 1:
                    q_dur_ms = max(500, rem_ms)
                else:
                    q_dur_ms = max(500, int(rem_ms / (len(questions) - q_idx) * rng.uniform(0.7, 1.3)))
                    rem_ms -= q_dur_ms

                # Answer value
                if q.type == "free_text":
                    val = f"Detailed respondent feedback response #{resp_counter}"
                elif q.options:
                    val = str(rng.choice(q.options))
                else:
                    val = "Option A"

                answers.append(
                    MockAnswer(
                        id=resp_counter * 100 + q.id,
                        response_id=resp_counter,
                        question_id=q.id,
                        value=val,
                        answer_duration_seconds=q_dur_ms / 1000.0,
                        question=q,
                    )
                )
                timings.append({"question_id": q.id, "duration_ms": float(q_dur_ms)})

            mock_resp = MockResponse(
                id=resp_counter,
                survey_id=getattr(survey, "id", 1),
                enumerator_id=enum_idx,
                submitted_at=None,
                duration_seconds=round(duration_s, 2),
                gps_lat=gps_lat,
                gps_lng=gps_lng,
                gps_start_lat=gps_lat,
                gps_start_lng=gps_lng,
                gps_end_lat=gps_lat,
                gps_end_lng=gps_lng,
                gps_available=True,
                total_duration_ms=duration_ms,
                question_timings_json=json.dumps(timings),
                answers=answers,
            )
            responses.append(mock_resp)
            resp_counter += 1

    return responses


def load_or_generate_clean_responses(
    survey_id: int, session: Session, seed: int = 42, min_real_threshold: int = 30
) -> list[Any]:
    """Loads real responses from DB if count >= min_real_threshold, else generates synthetic ones."""
    survey = session.query(Survey).filter(Survey.id == survey_id).first()
    real_resps = session.query(Response).filter(Response.survey_id == survey_id).all()

    if len(real_resps) >= min_real_threshold:
        return [clone_response(r) for r in real_resps]

    return generate_clean_responses(
        survey=survey or MockQuestion(id=survey_id),
        n_enumerators=5,
        n_responses_per_enumerator=10,
        seed=seed,
    )
