"""Fraud detection service using IsolationForest and statistical features."""
import json
import math
from typing import Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sqlalchemy.orm import Session

from app.models import Response, Answer, FraudScore, User


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate the great-circle distance between two GPS points in km."""
    R = 6371.0  # Earth radius in km
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def compute_features(response_id: int, prefetched_data: dict) -> dict:
    """Compute fraud detection features for a single response.

    Features:
    1. duration_zscore: z-score of response duration vs survey mean
    2. gps_deviation: distance from enumerator's GPS centroid (km)
    3. straightlining_score: proportion of identical consecutive answers
    4. duplicate_similarity: max Jaccard similarity vs other responses by same enumerator
    5. peer_deviation: cosine distance of answer distribution vs survey-wide
    """
    all_responses = prefetched_data["all_responses"]
    responses_by_id = {r.id: r for r in all_responses}
    response = responses_by_id.get(response_id)
    if not response:
        return {}

    enumerator_id = response.enumerator_id

    # 1. Duration z-score
    durations = prefetched_data["durations"]
    if len(durations) > 1:
        mean_d = np.mean(durations)
        std_d = np.std(durations)
        duration_zscore = (response.duration_seconds - mean_d) / std_d if std_d > 0 else 0.0
    else:
        duration_zscore = 0.0

    # 2. GPS deviation from enumerator centroid
    enum_responses = prefetched_data["responses_by_enumerator"].get(enumerator_id, [])
    gps_points = [(r.gps_lat, r.gps_lng) for r in enum_responses if r.gps_lat is not None and r.gps_lng is not None]
    if len(gps_points) > 1 and response.gps_lat is not None and response.gps_lng is not None:
        centroid_lat = np.mean([p[0] for p in gps_points])
        centroid_lng = np.mean([p[1] for p in gps_points])
        gps_deviation = _haversine(response.gps_lat, response.gps_lng, centroid_lat, centroid_lng)
    else:
        gps_deviation = 0.0

    # 3. Straightlining score
    answers = prefetched_data["answers_by_response"].get(response_id, [])
    if len(answers) > 1:
        consecutive_same = sum(
            1 for i in range(1, len(answers))
            if answers[i].value == answers[i - 1].value and answers[i].value is not None
        )
        straightlining_score = consecutive_same / (len(answers) - 1)
    else:
        straightlining_score = 0.0

    # 4. Duplicate similarity (Jaccard)
    my_answers = set(a.value for a in answers if a.value is not None)
    other_responses = [
        r for r in enum_responses if r.id != response_id
    ]
    max_jaccard = 0.0
    for other_resp in other_responses:
        other_answers_list = prefetched_data["answers_by_response"].get(other_resp.id, [])
        other_set = set(a.value for a in other_answers_list if a.value is not None)
        if my_answers or other_set:
            intersection = len(my_answers & other_set)
            union = len(my_answers | other_set)
            jaccard = intersection / union if union > 0 else 0.0
            max_jaccard = max(max_jaccard, jaccard)
    duplicate_similarity = max_jaccard

    # 5. Peer deviation (cosine distance)
    all_values = prefetched_data["all_values"]
    response_vectors = prefetched_data["response_vectors"]

    if all_values and len(response_vectors) > 1:
        sorted_values = sorted(all_values)
        my_vec = np.array([response_vectors.get(response_id, {}).get(v, 0) for v in sorted_values], dtype=float)
        # Mean vector of all others
        other_vecs = []
        for rid, freq in response_vectors.items():
            if rid != response_id:
                other_vecs.append(np.array([freq.get(v, 0) for v in sorted_values], dtype=float))
        if other_vecs:
            mean_vec = np.mean(other_vecs, axis=0)
            dot = np.dot(my_vec, mean_vec)
            norm_my = np.linalg.norm(my_vec)
            norm_mean = np.linalg.norm(mean_vec)
            if norm_my > 0 and norm_mean > 0:
                cosine_sim = dot / (norm_my * norm_mean)
                peer_deviation = 1.0 - cosine_sim
            else:
                peer_deviation = 0.0
        else:
            peer_deviation = 0.0
    else:
        peer_deviation = 0.0

    return {
        "duration_zscore": round(float(duration_zscore), 4),
        "gps_deviation": round(float(gps_deviation), 4),
        "straightlining_score": round(float(straightlining_score), 4),
        "duplicate_similarity": round(float(duplicate_similarity), 4),
        "peer_deviation": round(float(peer_deviation), 4),
    }


def generate_explanation(features: dict, score: float) -> str:
    """Generate a human-readable explanation of fraud score."""
    parts = []

    if abs(features.get("duration_zscore", 0)) > 1.5:
        direction = "unusually fast" if features["duration_zscore"] < 0 else "unusually slow"
        parts.append(f"Response completion was {direction} (z-score: {features['duration_zscore']:.2f})")

    if features.get("gps_deviation", 0) > 5:
        parts.append(f"GPS location deviates {features['gps_deviation']:.1f}km from enumerator's typical area")

    if features.get("straightlining_score", 0) > 0.5:
        pct = features['straightlining_score'] * 100
        parts.append(f"Straightlining detected: {pct:.0f}% of consecutive answers are identical")

    if features.get("duplicate_similarity", 0) > 0.7:
        pct = features['duplicate_similarity'] * 100
        parts.append(f"High similarity ({pct:.0f}%) with another response from same enumerator")

    if features.get("peer_deviation", 0) > 0.5:
        parts.append(f"Answer pattern deviates significantly from survey-wide distribution (cosine distance: {features['peer_deviation']:.2f})")

    if not parts:
        return f"Score {score:.2f}: No significant anomalies detected."

    return f"Score {score:.2f}: " + "; ".join(parts) + "."


def score_survey_responses(survey_id: int, db: Session) -> int:
    """Compute fraud scores for all responses in a survey using IsolationForest.

    Args:
        survey_id: The survey to score.
        db: Database session.

    Returns:
        Number of responses scored.
    """
    responses = db.query(Response).filter(Response.survey_id == survey_id).all()
    if not responses:
        return 0

    answers = db.query(Answer).join(Response, Answer.response_id == Response.id).filter(Response.survey_id == survey_id).order_by(Answer.question_id).all()
    
    answers_by_response = {}
    for a in answers:
        answers_by_response.setdefault(a.response_id, []).append(a)
    
    durations = [r.duration_seconds for r in responses if r.duration_seconds is not None]
    
    responses_by_enumerator = {}
    for r in responses:
        responses_by_enumerator.setdefault(r.enumerator_id, []).append(r)
    
    all_values = set()
    response_vectors = {}
    for r in responses:
        resp_answers = answers_by_response.get(r.id, [])
        freq = {}
        for a in resp_answers:
            if a.value:
                freq[a.value] = freq.get(a.value, 0) + 1
                all_values.add(a.value)
        response_vectors[r.id] = freq

    prefetched_data = {
        "all_responses": responses,
        "answers_by_response": answers_by_response,
        "durations": durations,
        "responses_by_enumerator": responses_by_enumerator,
        "all_values": all_values,
        "response_vectors": response_vectors,
    }

    # Compute features for all responses
    feature_data = []
    response_ids = []
    for resp in responses:
        features = compute_features(resp.id, prefetched_data)
        if features:
            feature_data.append(features)
            response_ids.append(resp.id)

    if len(feature_data) < 2:
        # Not enough data for IsolationForest, assign neutral scores
        for i, resp_id in enumerate(response_ids):
            features = feature_data[i]
            _save_fraud_score(resp_id, 0.5, features, "Insufficient data for comparative analysis.", db)
        db.commit()
        return len(response_ids)

    # Build feature matrix
    feature_names = ["duration_zscore", "gps_deviation", "straightlining_score", "duplicate_similarity", "peer_deviation"]
    df = pd.DataFrame(feature_data)
    X = df[feature_names].values

    # Handle NaN
    X = np.nan_to_num(X, nan=0.0)

    # Fit IsolationForest
    clf = IsolationForest(
        contamination=0.1,
        random_state=42,
        n_estimators=100,
    )
    clf.fit(X)

    # Get anomaly scores (negative = more anomalous)
    raw_scores = clf.decision_function(X)

    # Normalize to 0-1 range (higher = more suspicious)
    min_score = raw_scores.min()
    max_score = raw_scores.max()
    if max_score > min_score:
        normalized = 1.0 - (raw_scores - min_score) / (max_score - min_score)
    else:
        normalized = np.full_like(raw_scores, 0.5)

    # Save scores
    for i, resp_id in enumerate(response_ids):
        score = round(float(normalized[i]), 4)
        features = feature_data[i]
        explanation = generate_explanation(features, score)
        _save_fraud_score(resp_id, score, features, explanation, db)

    db.commit()
    return len(response_ids)


def _save_fraud_score(response_id: int, score: float, features: dict, explanation: str, db: Session):
    """Save or update a fraud score record."""
    existing = db.query(FraudScore).filter(FraudScore.response_id == response_id).first()
    if existing:
        existing.score = score
        existing.features_json = json.dumps(features)
        existing.explanation = explanation
    else:
        fs = FraudScore(
            response_id=response_id,
            score=score,
            features_json=json.dumps(features),
            explanation=explanation,
        )
        db.add(fs)
