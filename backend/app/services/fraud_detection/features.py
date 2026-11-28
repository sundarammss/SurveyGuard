"""
features.py — Feature engineering functions for fraud detection.
"""
from __future__ import annotations

import math
from typing import Optional, Union, Any
import numpy as np
from sqlalchemy.orm import Session

from app.models import Response, Answer, Question, Survey


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate the great-circle distance between two GPS points in kilometers."""
    R = 6371.0  # Earth radius in km
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2.0) ** 2
    )
    return R * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def duration_zscore(
    response_duration_ms: Optional[Union[int, float]],
    enumerator_id: Optional[int],
    session: Optional[Session] = None,
    response_id: Optional[int] = None,
    population_responses: Optional[list[Any]] = None,
    survey_id: int | None = None,
) -> tuple[Optional[float], bool]:
    """Compute z-score of total response duration against enumerator's own history.

    Cold-start / public response: If enumerator_id is None (public respondent) or the
    enumerator has fewer than 10 prior responses, falls back to global population
    mean/stddev instead.

    Returns:
        (zscore: float | None, used_fallback: bool)
    """
    if response_duration_ms is None or response_duration_ms < 0:
        return None, False

    duration_val = float(response_duration_ms)

    enum_durations = []
    global_durations = []

    if session is not None:
        duration_query = session.query(Response.total_duration_ms, Response.duration_seconds)
        if survey_id is not None:
            workspace_id = session.query(Survey.workspace_id).filter(Survey.id == survey_id).scalar()
            duration_query = duration_query.join(Survey).filter(Survey.workspace_id == workspace_id)
        # Only query enumerator-specific history when we have a real enumerator
        if enumerator_id is not None:
            enum_query = duration_query.filter(Response.enumerator_id == enumerator_id)
            if response_id is not None:
                enum_query = enum_query.filter(Response.id != response_id)
            for row in enum_query.all():
                if row.total_duration_ms is not None:
                    enum_durations.append(float(row.total_duration_ms))
                elif row.duration_seconds is not None:
                    enum_durations.append(float(row.duration_seconds) * 1000.0)

        global_query = duration_query
        if response_id is not None:
            global_query = global_query.filter(Response.id != response_id)
        for row in global_query.all():
            if row.total_duration_ms is not None:
                global_durations.append(float(row.total_duration_ms))
            elif row.duration_seconds is not None:
                global_durations.append(float(row.duration_seconds) * 1000.0)
    elif population_responses is not None:
        for r in population_responses:
            if response_id is not None and getattr(r, "id", None) == response_id:
                continue
            dur = getattr(r, "total_duration_ms", None)
            if dur is None and getattr(r, "duration_seconds", None) is not None:
                dur = float(getattr(r, "duration_seconds")) * 1000.0
            if dur is not None:
                global_durations.append(float(dur))
                if enumerator_id is not None and getattr(r, "enumerator_id", None) == enumerator_id:
                    enum_durations.append(float(dur))

    # Use enumerator history if we have enough data points
    if enumerator_id is not None and len(enum_durations) >= 10:
        mean = float(np.mean(enum_durations))
        std = float(np.std(enum_durations))
        if std == 0.0:
            return 0.0, False
        return (duration_val - mean) / std, False

    # Fall back to global baseline (also the only path for public responses)
    if len(global_durations) < 2:
        return 0.0, True

    mean = float(np.mean(global_durations))
    std = float(np.std(global_durations))
    if std == 0.0:
        return 0.0, True
    return (duration_val - mean) / std, True


def gps_deviation(
    gps_lat: Optional[float],
    gps_lon: Optional[float],
    enumerator_id: Optional[int],
    session: Optional[Session] = None,
    gps_available: bool = True,
    response_id: Optional[int] = None,
    population_responses: Optional[list[Any]] = None,
) -> Optional[float]:
    """Compute distance in km from response's GPS to enumerator's historical centroid.

    Returns None when:
    - GPS was not available (gps_available=False)
    - Coordinates are missing
    - enumerator_id is None (public respondent — no enumerator centroid exists)
    """
    if not gps_available or gps_lat is None or gps_lon is None:
        return None

    # Public respondents have no enumerator history to compare against
    if enumerator_id is None:
        return None

    pts = []
    if session is not None:
        enum_query = (
            session.query(Response.gps_lat, Response.gps_lng)
            .filter(
                Response.enumerator_id == enumerator_id,
                Response.gps_lat.isnot(None),
                Response.gps_lng.isnot(None),
            )
        )
        if response_id is not None:
            enum_query = enum_query.filter(Response.id != response_id)
        pts = [(p.gps_lat, p.gps_lng) for p in enum_query.all()]
    elif population_responses is not None:
        for r in population_responses:
            if response_id is not None and getattr(r, "id", None) == response_id:
                continue
            if getattr(r, "enumerator_id", None) == enumerator_id:
                lat = getattr(r, "gps_lat", None)
                lng = getattr(r, "gps_lng", None)
                if lat is not None and lng is not None:
                    pts.append((lat, lng))

    if not pts:
        return 0.0

    centroid_lat = float(np.mean([p[0] for p in pts]))
    centroid_lon = float(np.mean([p[1] for p in pts]))

    return _haversine_km(gps_lat, gps_lon, centroid_lat, centroid_lon)


def straightlining_score(answers: list[Union[dict, Answer]]) -> float:
    """Compute proportion of consecutive MCQ questions with identical option selected.

    Free-text questions are excluded.
    Returns 0.0 if fewer than 2 MCQ questions exist.
    """
    mcq_values: list[str] = []
    for ans in answers:
        if isinstance(ans, Answer):
            val = ans.value
            # Check question type if loaded or infer from value length/content
            q_type = getattr(ans, "question", None)
            if q_type and getattr(q_type, "type", None) == "free_text":
                continue
            if val is not None and len(val) < 200:
                mcq_values.append(val.strip())
        elif isinstance(ans, dict):
            q_type = ans.get("question_type", "")
            val = ans.get("value")
            if q_type == "free_text":
                continue
            if val is not None and len(str(val)) < 200:
                mcq_values.append(str(val).strip())

    if len(mcq_values) < 2:
        return 0.0

    consecutive_same = sum(
        1 for i in range(1, len(mcq_values)) if mcq_values[i] == mcq_values[i - 1]
    )
    return float(consecutive_same / (len(mcq_values) - 1))


def jaccard_duplicate_similarity(
    this_response_answers: Union[list[dict], list[Answer], dict],
    other_enumerator_responses: list[Union[list[dict], list[Answer], dict]],
) -> float:
    """Maximum Jaccard similarity between this response's answers and any response
    from a DIFFERENT enumerator.
    """
    def _extract_set(ans_data: Any) -> set[str]:
        s = set()
        if isinstance(ans_data, dict):
            # Format: {question_id: value} or [{"question_id": 1, "value": "A"}]
            if "answers" in ans_data:
                ans_data = ans_data["answers"]
            elif not isinstance(next(iter(ans_data.values()), None), dict):
                for k, v in ans_data.items():
                    if v is not None:
                        s.add(f"{k}:{v}")
                return s

        if isinstance(ans_data, list):
            for item in ans_data:
                if isinstance(item, Answer):
                    if item.value:
                        s.add(f"{item.question_id}:{item.value}")
                elif isinstance(item, dict):
                    q_id = item.get("question_id")
                    val = item.get("value")
                    if q_id is not None and val is not None:
                        s.add(f"{q_id}:{val}")
        return s

    this_set = _extract_set(this_response_answers)
    if not this_set:
        return 0.0

    max_sim = 0.0
    for other in other_enumerator_responses:
        other_set = _extract_set(other)
        if other_set:
            intersection = len(this_set & other_set)
            union = len(this_set | other_set)
            sim = intersection / union if union > 0 else 0.0
            if sim > max_sim:
                max_sim = sim

    return float(max_sim)


def peer_deviation(
    answers: Union[list[dict], list[Answer], dict],
    survey_id: int,
    session: Optional[Session] = None,
    response_id: Optional[int] = None,
    population_responses: Optional[list[Any]] = None,
) -> float:
    """Compute answer distribution deviation from population-wide average for the survey."""
    all_resps = []
    if session is not None:
        all_resps = (
            session.query(Response)
            .filter(Response.survey_id == survey_id)
            .all()
        )
    elif population_responses is not None:
        all_resps = population_responses

    if not all_resps:
        return 0.0

    # Build question answer frequency map
    freq_map: dict[tuple[int, str], int] = {}
    total_responses_per_q: dict[int, int] = {}

    for r in all_resps:
        ans_list = getattr(r, "answers", [])
        for a in ans_list:
            val = getattr(a, "value", None)
            q_id = getattr(a, "question_id", None)
            if val and q_id is not None:
                key = (q_id, val)
                freq_map[key] = freq_map.get(key, 0) + 1
                total_responses_per_q[q_id] = total_responses_per_q.get(q_id, 0) + 1

    if not total_responses_per_q:
        return 0.0

    # Extract this response's answers
    my_answers: list[tuple[int, str]] = []
    if isinstance(answers, list):
        for item in answers:
            if isinstance(item, Answer):
                if item.value:
                    my_answers.append((item.question_id, item.value))
            elif isinstance(item, dict):
                q_id = item.get("question_id")
                val = item.get("value")
                if q_id is not None and val is not None:
                    my_answers.append((int(q_id), str(val)))
    elif isinstance(answers, dict):
        for q_id, val in answers.items():
            if val is not None:
                my_answers.append((int(q_id), str(val)))

    if not my_answers:
        return 0.0

    deviations = []
    for q_id, val in my_answers:
        tot = total_responses_per_q.get(q_id, 0)
        if tot > 0:
            count = freq_map.get((q_id, val), 0)
            proportion = count / tot
            # Deviation: 1.0 - proportion (lower proportion = rarer answer = higher deviation)
            deviations.append(1.0 - proportion)

    return float(np.mean(deviations)) if deviations else 0.0
