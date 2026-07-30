"""
harness.py — Synthetic Fraud Injection Evaluation Harness for SurveyGuard.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from typing import Optional, Any
import numpy as np
import pandas as pd

from app.services.fraud_detection.evaluation.injectors import (
    clone_response,
    inject_speeding,
    inject_gps_teleport,
    inject_straightlining,
    inject_duplicate,
    inject_peer_deviation,
)
from app.services.fraud_detection.evaluation.synthetic_clean_data import (
    load_or_generate_clean_responses,
    generate_clean_responses,
)
from app.services.fraud_detection.model import (
    build_feature_matrix,
    train_isolation_forest,
    score_responses,
)


@dataclass
class EvaluationReport:
    survey_id: int
    injection_rate: float
    seed: int
    n_responses: int
    n_clean: int
    n_injected: int
    precision: float
    recall: float
    f1_score: float
    precision_at_k: dict[str, float]
    recall_by_fraud_type: dict[str, float]
    injected_counts_by_type: dict[str, int]
    top_flagged_ids: list[int] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def run_evaluation(
    survey_id: int,
    injection_rate: float = 0.1,
    session: Any = None,
    seed: int = 42,
    contamination: float = 0.1,
) -> EvaluationReport:
    """Run full evaluation pipeline: load/generate clean data, inject fraud, score, and evaluate."""
    rng = np.random.default_rng(seed)

    # 1. Load clean base population
    if session is not None:
        clean_population = load_or_generate_clean_responses(survey_id, session, seed=seed)
    else:
        mock_survey = type("MockSurvey", (), {"id": survey_id, "questions": []})()
        clean_population = generate_clean_responses(mock_survey, n_enumerators=5, n_responses_per_enumerator=10, seed=seed)

    n_total = len(clean_population)
    n_inject = max(1, int(np.round(n_total * injection_rate)))

    # Select indices to corrupt
    corrupt_indices = set(rng.choice(n_total, size=n_inject, replace=False))

    # Pre-calculate centroids and question options for injectors
    centroids_by_enum: dict[int, tuple[float, float]] = {}
    for r in clean_population:
        e_id = r.enumerator_id
        if e_id not in centroids_by_enum and r.gps_lat is not None and r.gps_lng is not None:
            centroids_by_enum[e_id] = (r.gps_lat, r.gps_lng)

    q_options_map: dict[int, list[str]] = {}
    for r in clean_population:
        for a in r.answers:
            if a.question and getattr(a.question, "options", None):
                q_options_map[a.question_id] = a.question.options

    # Injector function list
    injector_types = [
        "speeding",
        "gps_teleport",
        "straightlining",
        "duplicate",
        "peer_deviation",
    ]

    mixed_responses = []
    labels: dict[int, dict[str, Any]] = {}
    injected_counts: dict[str, int] = {ft: 0 for ft in injector_types}

    injector_cycle_idx = 0

    for idx, resp in enumerate(clean_population):
        r_id = getattr(resp, "id", idx + 1)

        if idx in corrupt_indices:
            ftype = injector_types[injector_cycle_idx % len(injector_types)]
            injector_cycle_idx += 1

            if ftype == "speeding":
                corrupted, lbl = inject_speeding(resp, speed_factor=0.15)
            elif ftype == "gps_teleport":
                cent = centroids_by_enum.get(resp.enumerator_id, (12.9716, 77.5946))
                corrupted, lbl = inject_gps_teleport(resp, min_distance_km=25.0, centroid_lat=cent[0], centroid_lng=cent[1], rng=rng)
            elif ftype == "straightlining":
                corrupted, lbl = inject_straightlining(resp, target_ratio=1.0, rng=rng)
            elif ftype == "duplicate":
                # Pick a source response from another enumerator
                other_resps = [other for other in clean_population if other.enumerator_id != resp.enumerator_id]
                source_resp = rng.choice(other_resps) if other_resps else clean_population[0]
                corrupted, lbl = inject_duplicate(resp, source_response=source_resp, is_cross_enumerator=True)
            elif ftype == "peer_deviation":
                corrupted, lbl = inject_peer_deviation(resp, question_options_map=q_options_map, rng=rng)
            else:
                corrupted, lbl = clone_response(resp), {"fraud_type": "none", "injected": False}

            mixed_responses.append(corrupted)
            labels[r_id] = lbl
            injected_counts[ftype] = injected_counts.get(ftype, 0) + 1
        else:
            mixed_responses.append(clone_response(resp))
            labels[r_id] = {"fraud_type": "none", "injected": False}

    # 3. Run feature engineering and IsolationForest model pipeline
    df_features = build_feature_matrix(mixed_responses, session)
    model = train_isolation_forest(df_features, contamination=contamination, random_state=seed)
    scores = score_responses(model, df_features)

    # 4. Rank responses (most negative score = most anomalous first)
    ranked_df = pd.DataFrame(
        {
            "score": scores,
            "injected": [labels[rid]["injected"] for rid in scores.index],
            "fraud_type": [labels[rid]["fraud_type"] for rid in scores.index],
        },
        index=scores.index,
    ).sort_values(by="score", ascending=True)

    # Contamination threshold cutoff for top flagged set
    flag_cutoff_k = max(1, int(np.ceil(contamination * len(ranked_df))))
    flagged_ids = list(ranked_df.index[:flag_cutoff_k])

    # Precision, Recall, F1 at cutoff
    flagged_df = ranked_df.iloc[:flag_cutoff_k]
    tp = int(flagged_df["injected"].sum())
    fp = flag_cutoff_k - tp
    fn = int(ranked_df["injected"].sum()) - tp

    precision = float(tp / (tp + fp)) if (tp + fp) > 0 else 0.0
    recall = float(tp / (tp + fn)) if (tp + fn) > 0 else 0.0
    f1 = float(2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    # Precision@k for k = 10, 20, 50
    precision_at_k = {}
    for k in [10, 20, 50]:
        sub_k = ranked_df.iloc[: min(k, len(ranked_df))]
        p_k = float(sub_k["injected"].mean()) if not sub_k.empty else 0.0
        precision_at_k[f"p@{k}"] = round(p_k, 4)

    # Per-fraud-type recall (fraction of each injected fraud type flagged in top cutoff)
    recall_by_type = {}
    for ftype in injector_types:
        total_type = injected_counts.get(ftype, 0)
        if total_type > 0:
            flagged_type = int((flagged_df["fraud_type"] == ftype).sum())
            recall_by_type[ftype] = round(float(flagged_type / total_type), 4)
        else:
            recall_by_type[ftype] = 0.0

    return EvaluationReport(
        survey_id=survey_id,
        injection_rate=injection_rate,
        seed=seed,
        n_responses=n_total,
        n_clean=n_total - n_inject,
        n_injected=n_inject,
        precision=round(precision, 4),
        recall=round(recall, 4),
        f1_score=round(f1, 4),
        precision_at_k=precision_at_k,
        recall_by_fraud_type=recall_by_type,
        injected_counts_by_type=injected_counts,
        top_flagged_ids=[int(x) for x in flagged_ids],
    )
