"""
tasks.py — Celery tasks for fraud detection pipeline.
"""
from __future__ import annotations

import json
import logging
from typing import Optional

from app.celery_app import celery_app
from app.database import SessionLocal
from app.models import Response, FraudScore, Survey
from app.services.fraud_detection.features import (
    duration_zscore,
    gps_deviation,
    straightlining_score,
    jaccard_duplicate_similarity,
    peer_deviation,
)
from app.services.fraud_detection.model import (
    build_feature_matrix,
    train_isolation_forest,
    score_responses,
    save_model,
    load_model,
)

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)
def score_new_response(self, response_id: int) -> None:
    """Score a single newly submitted response.

    Idempotent: updates existing FraudScore or inserts a new one.
    """
    db = SessionLocal()
    try:
        response = db.query(Response).filter(Response.id == response_id).first()
        if not response:
            logger.warning("Response %d not found for fraud scoring", response_id)
            return

        survey_id = response.survey_id

        # Try to load existing model
        model = load_model(survey_id, allow_global_fallback=response.survey.workspace_id is None)

        # Build feature matrix for this single response
        df = build_feature_matrix([response], db)

        if model is None:
            # Baseline fit if no pre-trained model exists
            all_survey_resps = db.query(Response).filter(Response.survey_id == survey_id).all()
            if len(all_survey_resps) >= 2:
                all_df = build_feature_matrix(all_survey_resps, db)
                model = train_isolation_forest(all_df)
                save_model(model, survey_id)

        if model is not None and not df.empty:
            scores = score_responses(model, df)
            raw_score = float(scores.iloc[0])
        else:
            raw_score = 0.0

        # Extract features for JSON payload & human explanation
        features_dict = df.iloc[0].to_dict() if not df.empty else {}
        explanation = _generate_explanation(features_dict, raw_score)

        # Save score idempotently
        existing = db.query(FraudScore).filter(FraudScore.response_id == response_id).first()
        if existing:
            existing.score = round(raw_score, 4)
            existing.features_json = json.dumps(features_dict)
            existing.explanation = explanation
        else:
            fs = FraudScore(
                response_id=response_id,
                score=round(raw_score, 4),
                features_json=json.dumps(features_dict),
                explanation=explanation,
                status="pending",
            )
            db.add(fs)

        db.commit()
        logger.info("Successfully scored response %d (score=%.4f)", response_id, raw_score)

    except Exception as exc:
        db.rollback()
        logger.exception("score_new_response failed for response %d: %s", response_id, exc)
        raise self.retry(exc=exc)
    finally:
        db.close()


@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)
def retrain_fraud_model(self, survey_id: Optional[int] = None) -> None:
    """Retrain IsolationForest model on survey or global responses and update all scores."""
    db = SessionLocal()
    try:
        query = db.query(Response)
        if survey_id is not None:
            query = query.filter(Response.survey_id == survey_id)
        else:
            query = query.join(Survey).filter(Survey.workspace_id.is_(None))
        responses = query.all()

        if not responses:
            logger.info("No responses found to train fraud model for survey %s", survey_id)
            return

        df = build_feature_matrix(responses, db)
        model = train_isolation_forest(df)
        save_model(model, survey_id)

        scores = score_responses(model, df)

        for resp in responses:
            if resp.id in scores.index:
                raw_score = float(scores.loc[resp.id])
                features_dict = df.loc[resp.id].to_dict()
                explanation = _generate_explanation(features_dict, raw_score)

                existing = db.query(FraudScore).filter(FraudScore.response_id == resp.id).first()
                if existing:
                    existing.score = round(raw_score, 4)
                    existing.features_json = json.dumps(features_dict)
                    existing.explanation = explanation
                else:
                    fs = FraudScore(
                        response_id=resp.id,
                        score=round(raw_score, 4),
                        features_json=json.dumps(features_dict),
                        explanation=explanation,
                        status="pending",
                    )
                    db.add(fs)

        db.commit()
        logger.info("Retrained fraud model and updated scores for %d responses", len(responses))

    except Exception as exc:
        db.rollback()
        logger.exception("retrain_fraud_model failed: %s", exc)
        raise self.retry(exc=exc)
    finally:
        db.close()


def _generate_explanation(features: dict, score: float) -> str:
    parts = []
    dur_z = features.get("duration_zscore")
    if dur_z is not None and abs(float(dur_z)) > 1.5:
        direction = "unusually fast" if float(dur_z) < 0 else "unusually slow"
        parts.append(f"Response completion was {direction} (z-score: {float(dur_z):.2f})")

    gps_dev = features.get("gps_deviation")
    if gps_dev is not None and float(gps_dev) > 5.0:
        parts.append(f"GPS location deviates {float(gps_dev):.1f}km from enumerator centroid")

    st = features.get("straightlining_score")
    if st is not None and float(st) > 0.5:
        parts.append(f"Straightlining detected: {float(st)*100:.0f}% consecutive identical answers")

    jaccard = features.get("jaccard_similarity")
    if jaccard is not None and float(jaccard) > 0.7:
        parts.append(f"High answer similarity ({float(jaccard)*100:.0f}%) with another enumerator")

    peer = features.get("peer_deviation")
    if peer is not None and float(peer) > 0.5:
        parts.append(f"Answer pattern deviates significantly from peer distribution")

    if not parts:
        return f"Score {score:.4f}: Normal submission pattern."

    return f"Score {score:.4f}: " + "; ".join(parts) + "."
