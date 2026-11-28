"""
model.py — IsolationForest training, scoring, and persistence for fraud detection.
"""
from __future__ import annotations

import os
import pickle
import logging
from typing import Optional, Any
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sqlalchemy.orm import Session

from app.models import Response, Answer
from app.services.fraud_detection.features import (
    duration_zscore,
    gps_deviation,
    straightlining_score,
    jaccard_duplicate_similarity,
    peer_deviation,
)

logger = logging.getLogger(__name__)

FEATURE_COLUMNS = [
    "duration_zscore",
    "gps_deviation",
    "straightlining_score",
    "jaccard_similarity",
    "peer_deviation",
]

MODELS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "models_dir")


def _get_model_path(survey_id: Optional[int] = None) -> str:
    os.makedirs(MODELS_DIR, exist_ok=True)
    suffix = f"survey_{survey_id}" if survey_id is not None else "global"
    return os.path.join(MODELS_DIR, f"isolation_forest_{suffix}.pkl")


def build_feature_matrix(responses: list[Response], session: Session) -> pd.DataFrame:
    """Build feature matrix for a list of responses.

    Handles None/NaN values via median imputation.
    """
    if not responses:
        return pd.DataFrame(columns=FEATURE_COLUMNS)

    # Group responses by survey to calculate cross-enumerator similarity efficiently
    responses_by_survey: dict[int, list[Response]] = {}
    for r in responses:
        responses_by_survey.setdefault(r.survey_id, []).append(r)

    rows = []
    response_ids = []

    for resp in responses:
        survey_resps = responses_by_survey.get(resp.survey_id, [])

        # For enumerator responses: compare against other enumerators' responses.
        # For public responses (enumerator_id=None): compare against all other
        # responses in the survey, since there is no enumerator grouping.
        if resp.enumerator_id is not None:
            other_enum_resps = [
                r for r in survey_resps if r.enumerator_id != resp.enumerator_id
            ]
        else:
            other_enum_resps = [r for r in survey_resps if r.id != resp.id]

        # 1. duration_zscore
        duration_val = resp.total_duration_ms
        if duration_val is None and resp.duration_seconds is not None:
            duration_val = float(resp.duration_seconds) * 1000.0

        dur_z, _ = duration_zscore(
            duration_val,
            resp.enumerator_id,
            session,
            response_id=resp.id,
            population_responses=responses,
            survey_id=resp.survey_id,
        )

        # 2. gps_deviation
        gps_dev = gps_deviation(
            resp.gps_lat,
            resp.gps_lng,
            resp.enumerator_id,
            session,
            gps_available=getattr(resp, "gps_available", True),
            response_id=resp.id,
            population_responses=responses,
        )

        # 3. straightlining_score
        st_score = straightlining_score(resp.answers)

        # 4. jaccard_duplicate_similarity
        jaccard_sim = jaccard_duplicate_similarity(resp.answers, other_enum_resps)

        # 5. peer_deviation
        peer_dev = peer_deviation(
            resp.answers,
            resp.survey_id,
            session,
            response_id=resp.id,
            population_responses=responses,
        )

        rows.append(
            {
                "duration_zscore": dur_z,
                "gps_deviation": gps_dev,
                "straightlining_score": st_score,
                "jaccard_similarity": jaccard_sim,
                "peer_deviation": peer_dev,
            }
        )
        response_ids.append(resp.id)

    df = pd.DataFrame(rows, index=response_ids, columns=FEATURE_COLUMNS)

    # Median imputation for None / NaN values
    for col in FEATURE_COLUMNS:
        if df[col].isnull().all():
            df[col] = 0.0
        else:
            median_val = df[col].median()
            df[col] = df[col].fillna(median_val if not pd.isna(median_val) else 0.0)

    return df


def train_isolation_forest(
    feature_matrix: pd.DataFrame, contamination: Any = "auto", random_state: int = 42
) -> IsolationForest:
    """Fit IsolationForest on feature matrix."""
    model = IsolationForest(
        contamination=contamination,
        random_state=random_state,
        n_estimators=100,
    )
    if not feature_matrix.empty:
        model.fit(feature_matrix.values)
    return model


def score_responses(model: IsolationForest, feature_matrix: pd.DataFrame) -> pd.Series:
    """Score feature matrix with continuous anomaly score using score_samples.

    More negative = more anomalous.
    """
    if feature_matrix.empty:
        return pd.Series(dtype=float)

    scores = model.score_samples(feature_matrix.values)
    return pd.Series(scores, index=feature_matrix.index)


def save_model(model: IsolationForest, survey_id: Optional[int] = None) -> str:
    """Persist trained model to disk."""
    path = _get_model_path(survey_id)
    with open(path, "wb") as f:
        pickle.dump(model, f)
    logger.info("Saved IsolationForest model to %s", path)
    return path


def load_model(survey_id: Optional[int] = None, *, allow_global_fallback: bool = True) -> Optional[IsolationForest]:
    """Load trained model from disk."""
    path = _get_model_path(survey_id)
    if not os.path.exists(path):
        # Try global model if survey-specific model doesn't exist
        if survey_id is not None and allow_global_fallback:
            path = _get_model_path(None)
            if not os.path.exists(path):
                return None
        else:
            return None

    try:
        with open(path, "rb") as f:
            model = pickle.load(f)
        return model
    except Exception as exc:
        logger.warning("Failed to load model from %s: %s", path, exc)
        return None
