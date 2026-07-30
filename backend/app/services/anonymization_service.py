"""K-anonymity based data anonymization service."""
import json
from datetime import datetime
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from app.models import Response, Answer, AnonymizedRecord, Question
from app.services.anonymization.pii_engine import redact_free_text


def _bucket_duration(seconds: float | None) -> str:
    """Bucket duration into ranges."""
    if seconds is None:
        return "unknown"
    minutes = seconds / 60
    if minutes <= 5:
        return "0-5min"
    elif minutes <= 10:
        return "5-10min"
    elif minutes <= 20:
        return "10-20min"
    else:
        return "20+min"


def _generalize_gps(value: float | None) -> float | None:
    """Round GPS coordinate to 1 decimal place (district-level)."""
    if value is None:
        return None
    return round(value, 1)


def _redact_text(text: str | None) -> str | None:
    """Redact free text using the same Presidio path as async releases.

    The legacy synchronous endpoint used to merely truncate text, which left
    PII at the beginning of an answer visible.  Keeping both code paths on the
    same redaction function prevents the two release formats from diverging.
    """
    if text is None:
        return None
    redacted, _ = redact_free_text(text)
    return redacted


def _generalize_timestamp(dt: datetime | None) -> str | None:
    """Round timestamp to date only."""
    if dt is None:
        return None
    return dt.strftime("%Y-%m-%d")


def anonymize_responses(survey_id: int, db: Session) -> dict[str, Any]:
    """Anonymize survey responses using k-anonymity generalization.

    Generalizations applied:
    - GPS: round lat/lng to 1 decimal place
    - Duration: bucket into ranges (0-5 min, 5-10 min, etc.)
    - Free text: redacted via Presidio + India-specific regex pass
    - Timestamps: round to date only

    Args:
        survey_id: Survey to anonymize.
        db: Database session.

    Returns:
        Dictionary with before/after comparison and metrics.
    """
    responses = db.query(Response).filter(Response.survey_id == survey_id).all()
    if not responses:
        return {"message": "No responses found", "records": 0}

    # Get free-text question IDs
    free_text_q_ids = set(
        q.id for q in db.query(Question).filter(
            Question.survey_id == survey_id,
            Question.type == "free_text"
        ).all()
    )

    before_data = []
    after_data = []

    for resp in responses:
        # Before (raw)
        before_record = {
            "response_id": resp.id,
            "gps_lat": resp.gps_lat,
            "gps_lng": resp.gps_lng,
            "duration_seconds": resp.duration_seconds,
            "submitted_at": resp.submitted_at.isoformat() if resp.submitted_at else None,
        }

        # After (generalized)
        generalized = {
            "response_id": resp.id,
            "gps_lat": _generalize_gps(resp.gps_lat),
            "gps_lng": _generalize_gps(resp.gps_lng),
            "duration_bucket": _bucket_duration(resp.duration_seconds),
            "submitted_date": _generalize_timestamp(resp.submitted_at),
        }

        # Process answers
        before_answers = []
        after_answers = []
        for ans in resp.answers:
            before_answers.append({"question_id": ans.question_id, "value": ans.value})
            if ans.question_id in free_text_q_ids:
                after_answers.append({"question_id": ans.question_id, "value": _redact_text(ans.value)})
            else:
                after_answers.append({"question_id": ans.question_id, "value": ans.value})

        before_record["answers"] = before_answers
        generalized["answers"] = after_answers

        before_data.append(before_record)
        after_data.append(generalized)

        # Save anonymized record
        existing = db.query(AnonymizedRecord).filter(
            AnonymizedRecord.response_id == resp.id
        ).first()

        # Calculate risk metric (inverse of group size in generalized data)
        risk_metric = 1.0  # Will be updated after k-anonymity calculation

        if existing:
            existing.generalized_fields_json = json.dumps(generalized)
            existing.risk_metric = risk_metric
        else:
            record = AnonymizedRecord(
                response_id=resp.id,
                generalized_fields_json=json.dumps(generalized),
                risk_metric=risk_metric,
            )
            db.add(record)

    # Calculate k-anonymity
    k_anonymity = 1
    if after_data:
        quasi_identifiers = []
        for d in after_data:
            quasi_identifiers.append({
                "gps_lat": d["gps_lat"],
                "gps_lng": d["gps_lng"],
                "duration_bucket": d["duration_bucket"],
                "submitted_date": d["submitted_date"],
            })

        df = pd.DataFrame(quasi_identifiers)

        if not df.empty:
            group_sizes = df.groupby(list(df.columns)).size()
            k_anonymity = int(group_sizes.min()) if len(group_sizes) > 0 else 1

            # Update risk metrics based on group size
            for d in after_data:
                mask = pd.Series([True] * len(df))
                for col in df.columns:
                    val = d.get(col)
                    if val is None:
                        mask = mask & df[col].isna()
                    else:
                        mask = mask & (df[col] == val)
                group_size = int(mask.sum())
                risk = 1.0 / group_size if group_size > 0 else 1.0

                anon_record = db.query(AnonymizedRecord).filter(
                    AnonymizedRecord.response_id == d["response_id"]
                ).first()
                if anon_record:
                    anon_record.risk_metric = round(risk, 4)

    db.commit()

    return {
        "survey_id": survey_id,
        "total_records": len(responses),
        "k_anonymity_achieved": k_anonymity,
        "before": before_data,
        "after": after_data,
        "generalizations_applied": [
            "GPS coordinates rounded to 1 decimal place (district-level)",
            "Duration bucketed into ranges (0-5min, 5-10min, 10-20min, 20+min)",
            "Free text answers redacted with Presidio and deterministic identifier rules",
            "Timestamps rounded to date only",
        ],
    }
