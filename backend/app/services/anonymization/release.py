"""Eligibility checks shared by the anonymization worker and export routes."""
from collections import defaultdict
from hashlib import sha256
import json
from typing import Any

from sqlalchemy.orm import Session

from app.models import AnonymizationRun, AnonymizedResponse, DatasetColumnMapping, RedactionReview
from app.services.anonymization.review import payload_hash


def sensitive_columns(db: Session, run: AnonymizationRun) -> tuple[str, ...]:
    if run.dataset_id is None or run.l_diversity_threshold is None:
        return ()
    if run.dataset_mapping_json is not None:
        return tuple(name for name, role in json.loads(run.dataset_mapping_json).items() if role == "sensitive")
    return tuple(
        name for (name,) in db.query(DatasetColumnMapping.column_name)
        .filter(
            DatasetColumnMapping.dataset_id == run.dataset_id,
            DatasetColumnMapping.role == "sensitive",
        )
        .order_by(DatasetColumnMapping.column_name)
        .all()
    )


def validate_mapping_outputs(mapping: dict[str, str]) -> None:
    """Reject column names that would overwrite generated export fields."""
    used = {"dataset_row_id", "row_index", "any_redaction_failed", "suppressed", "coarsening_pass"}
    if "gps_lat" in mapping.values() and "gps_lon" in mapping.values():
        used.update(("gps_lat_gen", "gps_lng_gen"))
    for name, role in mapping.items():
        if role in ("direct_identifier", "gps_lat", "gps_lon"):
            continue
        output = name + {"date": "_date", "duration_seconds": "_bucket"}.get(role, "")
        if output in used:
            raise ValueError(f"Column '{name}' conflicts with an anonymized output field; rename it before uploading")
        used.add(output)


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def violates_thresholds(
    payloads: list[dict],
    run: AnonymizationRun,
    columns: tuple[str, ...],
) -> bool:
    if len(payloads) < run.k_threshold:
        return True
    threshold = run.l_diversity_threshold
    if threshold is None:
        return False

    if run.source_type == "uploaded_dataset":
        if not columns:
            return True
        return any(
            len({
                canonical_json(payload[column])
                for payload in payloads
                if payload.get(column) not in (None, "")
            }) < threshold
            for column in columns
        )

    answers = defaultdict(set)
    for payload in payloads:
        for answer in payload.get("answers", []):
            value = answer.get("value")
            if value not in (None, "") and not answer.get("redaction_failed"):
                answers[answer["question_id"]].add(canonical_json(value))
    return not answers or any(len(values) < threshold for values in answers.values())


def release_candidate(db: Session, run: AnonymizationRun) -> tuple[list[dict], str]:
    """Build the releasable subset and fingerprint the exact reviewed payload."""
    columns = sensitive_columns(db, run)
    if run.source_type == "uploaded_dataset" and run.dataset_mapping_json is None:
        # Older runs did not retain the mapping used to group and redact rows.
        return [], ""
    groups = defaultdict(list)
    rows = (
        db.query(AnonymizedResponse)
        .filter(
            AnonymizedResponse.run_id == run.id,
            AnonymizedResponse.equivalence_class_key != "SUPPRESSED",
        )
        .order_by(AnonymizedResponse.id)
    )
    excluded = {review.row_id: review.payload_hash for review in db.query(RedactionReview).join(
        AnonymizedResponse, AnonymizedResponse.id == RedactionReview.row_id,
    ).filter(AnonymizedResponse.run_id == run.id, RedactionReview.status == 'excluded')}
    for row in rows:
        if excluded.get(row.id) == payload_hash(row):
            continue
        payload = json.loads(row.anonymized_payload)
        if payload.get("any_redaction_failed") or payload.get("suppressed") is True:
            continue
        if run.source_type == "uploaded_dataset":
            # Older workers could regroup dataset rows using survey-only GPS keys.
            if "coarsening_pass" in payload:
                continue
            payload.pop("dataset_row_id", None)
            payload.pop("row_index", None)
        else:
            payload.pop("original_response_id", None)
        payload.pop("any_redaction_failed", None)
        payload.pop("coarsening_pass", None)
        groups[row.equivalence_class_key].append(payload)

    eligible = [
        payload
        for group in groups.values()
        if not violates_thresholds(group, run, columns)
        for payload in group
    ]
    fingerprint = sha256(canonical_json({
        "k": run.k_threshold,
        "l": run.l_diversity_threshold,
        "sensitive_columns": columns,
        "mapping": run.dataset_mapping_json,
        "rows": eligible,
    }).encode()).hexdigest()
    return eligible, fingerprint
