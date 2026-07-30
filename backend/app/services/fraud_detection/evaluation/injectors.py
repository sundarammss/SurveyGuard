"""
injectors.py — Controlled synthetic fraud pattern injection functions.
"""
from __future__ import annotations

import copy
import json
import math
from dataclasses import dataclass, field
from typing import Optional, Any, Union
import numpy as np

from app.services.fraud_detection.features import _haversine_km


@dataclass
class MockQuestion:
    id: int
    text: str = "Question"
    type: str = "single_select"
    options: list[str] = field(default_factory=list)


@dataclass
class MockAnswer:
    id: Optional[int] = None
    response_id: Optional[int] = None
    question_id: int = 1
    value: Optional[str] = None
    answer_duration_seconds: Optional[float] = 1.0
    question: Optional[MockQuestion] = None


@dataclass
class MockResponse:
    id: int
    survey_id: int
    enumerator_id: int
    submitted_at: Any = None
    duration_seconds: Optional[float] = 30.0
    gps_lat: Optional[float] = 12.9716
    gps_lng: Optional[float] = 77.5946
    gps_start_lat: Optional[float] = 12.9716
    gps_start_lng: Optional[float] = 77.5946
    gps_end_lat: Optional[float] = 12.9716
    gps_end_lng: Optional[float] = 77.5946
    gps_available: bool = True
    total_duration_ms: Optional[int] = 30000
    question_timings_json: Optional[str] = None
    answers: list[MockAnswer] = field(default_factory=list)


def clone_response(response: Any) -> MockResponse:
    """Create an in-memory mutable MockResponse clone of a Response OR MockResponse."""
    answers = []
    orig_answers = getattr(response, "answers", [])
    for a in orig_answers:
        q_obj = getattr(a, "question", None)
        q_mock = None
        if q_obj:
            q_type = getattr(q_obj, "type", "single_select")
            q_text = getattr(q_obj, "text", "")
            opts_json = getattr(q_obj, "options_json", None)
            opts = []
            if opts_json:
                try:
                    opts = json.loads(opts_json) if isinstance(opts_json, str) else opts_json
                except Exception:
                    opts = []
            q_mock = MockQuestion(id=getattr(q_obj, "id", a.question_id), text=q_text, type=q_type, options=opts)
        answers.append(
            MockAnswer(
                id=getattr(a, "id", None),
                response_id=getattr(a, "response_id", None),
                question_id=getattr(a, "question_id", 1),
                value=getattr(a, "value", None),
                answer_duration_seconds=getattr(a, "answer_duration_seconds", 0.0),
                question=q_mock,
            )
        )

    return MockResponse(
        id=getattr(response, "id", 1),
        survey_id=getattr(response, "survey_id", 1),
        enumerator_id=getattr(response, "enumerator_id", 1),
        submitted_at=getattr(response, "submitted_at", None),
        duration_seconds=getattr(response, "duration_seconds", 30.0),
        gps_lat=getattr(response, "gps_lat", 12.9716),
        gps_lng=getattr(response, "gps_lng", 77.5946),
        gps_start_lat=getattr(response, "gps_start_lat", 12.9716),
        gps_start_lng=getattr(response, "gps_start_lng", 77.5946),
        gps_end_lat=getattr(response, "gps_end_lat", 12.9716),
        gps_end_lng=getattr(response, "gps_end_lng", 77.5946),
        gps_available=getattr(response, "gps_available", True),
        total_duration_ms=getattr(response, "total_duration_ms", 30000),
        question_timings_json=getattr(response, "question_timings_json", None),
        answers=answers,
    )


def inject_speeding(
    response: Any, speed_factor: float = 0.2
) -> tuple[MockResponse, dict]:
    """Compress response duration and per-question timings by speed_factor."""
    corrupted = clone_response(response)

    if corrupted.total_duration_ms is not None:
        corrupted.total_duration_ms = max(500, int(corrupted.total_duration_ms * speed_factor))
    if corrupted.duration_seconds is not None:
        corrupted.duration_seconds = max(0.5, corrupted.duration_seconds * speed_factor)

    if corrupted.question_timings_json:
        try:
            timings = json.loads(corrupted.question_timings_json)
            for t in timings:
                if "duration_ms" in t:
                    t["duration_ms"] = max(50.0, float(t["duration_ms"]) * speed_factor)
            corrupted.question_timings_json = json.dumps(timings)
        except Exception:
            pass

    for a in corrupted.answers:
        if a.answer_duration_seconds is not None:
            a.answer_duration_seconds = max(0.1, a.answer_duration_seconds * speed_factor)

    return corrupted, {"fraud_type": "speeding", "injected": True, "speed_factor": speed_factor}


def inject_gps_teleport(
    response: Any,
    min_distance_km: float = 20.0,
    centroid_lat: float = 12.9716,
    centroid_lng: float = 77.5946,
    rng: Optional[np.random.Generator] = None,
) -> tuple[MockResponse, dict]:
    """Replace GPS coordinates with a location >= min_distance_km from centroid."""
    if rng is None:
        rng = np.random.default_rng()

    corrupted = clone_response(response)

    bearing = rng.uniform(0, 2 * math.pi)
    distance_km = min_distance_km + rng.uniform(1.0, 10.0)

    # Earth angular distance
    angular_dist = distance_km / 6371.0
    lat1 = math.radians(centroid_lat)
    lon1 = math.radians(centroid_lng)

    lat2 = math.asin(
        math.sin(lat1) * math.cos(angular_dist)
        + math.cos(lat1) * math.sin(angular_dist) * math.cos(bearing)
    )
    lon2 = lon1 + math.atan2(
        math.sin(bearing) * math.sin(angular_dist) * math.cos(lat1),
        math.cos(angular_dist) - math.sin(lat1) * math.sin(lat2),
    )

    new_lat = math.degrees(lat2)
    new_lng = math.degrees(lon2)

    corrupted.gps_lat = new_lat
    corrupted.gps_lng = new_lng
    corrupted.gps_start_lat = new_lat
    corrupted.gps_start_lng = new_lng
    corrupted.gps_end_lat = new_lat
    corrupted.gps_end_lng = new_lng
    corrupted.gps_available = True

    return corrupted, {
        "fraud_type": "gps_teleport",
        "injected": True,
        "min_distance_km": min_distance_km,
        "actual_distance_km": _haversine_km(new_lat, new_lng, centroid_lat, centroid_lng),
    }


def inject_straightlining(
    response: Any, target_ratio: float = 0.9, rng: Optional[np.random.Generator] = None
) -> tuple[MockResponse, dict]:
    """Overwrite MCQ choices so target_ratio proportion match the same choice."""
    if rng is None:
        rng = np.random.default_rng()

    corrupted = clone_response(response)
    mcq_answers = [
        a for a in corrupted.answers
        if not a.question or getattr(a.question, "type", "") != "free_text"
    ]

    if not mcq_answers:
        return corrupted, {"fraud_type": "straightlining", "injected": True, "mcq_count": 0}

    # Target choice to straightline
    first_choice = mcq_answers[0].value or "Option A"
    n_target = max(1, int(math.ceil(len(mcq_answers) * target_ratio)))

    indices = rng.choice(len(mcq_answers), size=n_target, replace=False)
    for idx in indices:
        mcq_answers[idx].value = first_choice

    return corrupted, {"fraud_type": "straightlining", "injected": True, "target_ratio": target_ratio}


def inject_duplicate(
    response: Any, source_response: Any, is_cross_enumerator: bool = True
) -> tuple[MockResponse, dict]:
    """Copy source_response's answers onto response."""
    corrupted = clone_response(response)
    source_mock = clone_response(source_response)

    src_map = {a.question_id: a.value for a in source_mock.answers}

    for a in corrupted.answers:
        if a.question_id in src_map:
            a.value = src_map[a.question_id]

    return corrupted, {
        "fraud_type": "duplicate",
        "injected": True,
        "source_response_id": getattr(source_response, "id", None),
        "is_cross_enumerator": is_cross_enumerator,
    }


def inject_peer_deviation(
    response: Any,
    question_options_map: Optional[dict[int, list[str]]] = None,
    rng: Optional[np.random.Generator] = None,
) -> tuple[MockResponse, dict]:
    """Replace MCQ answers with rare/unusual choices to induce peer distribution deviation."""
    if rng is None:
        rng = np.random.default_rng()

    corrupted = clone_response(response)

    for a in corrupted.answers:
        if a.question and getattr(a.question, "type", "") == "free_text":
            continue

        q_id = a.question_id
        opts = []
        if question_options_map and q_id in question_options_map:
            opts = question_options_map[q_id]
        elif a.question and getattr(a.question, "options", None):
            opts = a.question.options

        if opts and len(opts) > 1:
            # Pick a rare option (e.g. last option in list or unusual choice)
            rare_opt = opts[-1] if a.value != opts[-1] else opts[0]
            a.value = rare_opt
        else:
            a.value = f"RareChoice_{q_id}"

    return corrupted, {"fraud_type": "peer_deviation", "injected": True}
