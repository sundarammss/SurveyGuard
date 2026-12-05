"""
tasks.py — Celery tasks for the anonymization pipeline.

Pipeline chain:
    start_anonymization_run
        → group(anonymize_batch, ...) [one task per 500-record batch]
        → compute_k_anonymity
        → coarsen_and_reprocess   (dispatched only if violations found)
        → finalize_run

Schema-policy uploads use process_schema_run and publish rows only after
final validation. Legacy jobs record redaction failure flags for review.
"""
from __future__ import annotations

import json
import logging
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import redis
from celery import chain, group
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.celery_app import celery_app
from app.config import get_settings
from app.database import SessionLocal
from app.models import (
    AnonymizationRun, AnonymizedResponse, DatasetColumnMapping, Question, Response,
    UploadedDataset, UploadedDatasetRow,
)
from app.services.anonymization.generalizers import (
    generalize_gps,
    bucket_duration,
    bucket_numeric,
    date_only,
    compute_equivalence_key,
)
from app.services.anonymization.pii_engine import redact_free_text, anonymize_column_value
from app.services.anonymization.release import sensitive_columns, violates_thresholds
from app.services.anonymization.engine import enforce, stored_key
from app.services.anonymization.policy import PrivacyPolicy
from app.services.anonymization.survey_policy import SURVEY_QUASI_IDENTIFIERS, survey_coordinates, survey_paradata

logger = logging.getLogger(__name__)

BATCH_SIZE = 500
MAX_COARSEN_PASSES = 3
QUASI_IDENTIFIERS = SURVEY_QUASI_IDENTIFIERS

# ---------------------------------------------------------------------------
# Redis helper
# ---------------------------------------------------------------------------

_redis: redis.Redis | None = None

def _redis_client() -> redis.Redis:
    global _redis
    if _redis is None:
        settings = get_settings()
        _redis = redis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis


def _progress_key(run_id: int) -> str:
    return f"anon_run:{run_id}:processed"


# ---------------------------------------------------------------------------
# Error callback
# ---------------------------------------------------------------------------

@celery_app.task
def mark_run_failed(request, exc, traceback, run_id: int) -> None:
    """Unbound Celery errback, called inline with the failed request and exception."""
    db = SessionLocal()
    try:
        run = db.query(AnonymizationRun).filter(AnonymizationRun.id == run_id).with_for_update().first()
        if run and run.status in ("queued", "running"):
            run.status = "failed"
            if run.privacy_policy is not None:
                run.error_message = "The privacy worker could not complete this job."
                run.privacy_report = {"valid": False, "failure_code": "job_failed", "message": run.error_message}
            else:
                run.error_message = f"{type(exc).__name__}: {exc}"
            run.completed_at = datetime.now(timezone.utc)
            db.commit()
            logger.error("Run %d marked failed: %s", run_id, type(exc).__name__)
    except Exception as e:
        db.rollback()
        logger.error("Could not mark run %d failed: %s", run_id, type(e).__name__)
    finally:
        db.close()


@celery_app.task(ignore_result=True)
def process_schema_run(run_id: int) -> None:
    """Process a bounded upload and atomically publish its validated result."""
    with SessionLocal() as db:
        run = db.query(AnonymizationRun).filter_by(id=run_id).with_for_update().first()
        if run is None or run.privacy_policy is None or run.status not in ("queued", "running"):
            return
        run.status = "running"
        run.started_at = run.started_at or datetime.now(timezone.utc)
        db.commit()
        try:
            policy = PrivacyPolicy.model_validate(run.privacy_policy)
            dataset = db.get(UploadedDataset, run.dataset_id)
            columns = dataset.column_names
            sources = db.query(UploadedDatasetRow.id, UploadedDatasetRow.raw_data).filter_by(
                dataset_id=dataset.id,
            ).order_by(UploadedDatasetRow.row_index).all()
            run_count = run.total_records
            db.rollback()  # Release the read transaction before calling Presidio.
            if len(sources) != run_count:
                raise ValueError("Dataset rows changed or are no longer available")
            rows, report = enforce([source.raw_data for source in sources], columns, policy)
            serialized = [json.dumps(payload, allow_nan=False) for _, payload in rows]
            if any(len(payload) > 65_535 for payload in serialized):
                raise ValueError("A processed row exceeds the storage limit. Reduce exceptionally long cells.")
        except ValidationError:
            rows, report = [], {
                "valid": False, "failure_code": "invalid_dataset_or_policy",
                "message": "The stored privacy policy is invalid.",
            }
        except ValueError as exc:
            rows, report = [], {
                "valid": False, "failure_code": "invalid_dataset_or_policy", "message": str(exc),
            }
        except Exception as exc:
            rows, report = [], {
                "valid": False, "failure_code": "job_failed",
                "message": "Processing failed. Check worker availability and time limits.",
            }
            logger.error("Schema run %d failed (%s)", run_id, type(exc).__name__)

        run = db.query(AnonymizationRun).filter_by(id=run_id).with_for_update().one()
        if run.status != "running":
            return
        if report["valid"]:
            db.add_all([
                AnonymizedResponse(
                    run_id=run_id, dataset_row_id=sources[index].id,
                    anonymized_payload=encoded,
                    equivalence_class_key=stored_key(payload, policy.quasi_identifiers),
                )
                for (index, payload), encoded in zip(rows, serialized)
            ])
        run.privacy_report = report
        run.status = "completed" if report["valid"] else "failed"
        run.error_message = report.get("message") or report["failure_code"]
        run.completed_at = datetime.now(timezone.utc)
        run.processed_records = report.get("original_record_count", 0)
        run.progress_pct = 100.0
        db.commit()


# ---------------------------------------------------------------------------
# Task 1: start_anonymization_run
# ---------------------------------------------------------------------------

@celery_app.task(bind=True)
def start_anonymization_run(self, run_id: int) -> None:
    """Mark run running, chunk item IDs, dispatch batch group chained to k-anonymity."""
    db = SessionLocal()
    try:
        run = db.query(AnonymizationRun).filter(AnonymizationRun.id == run_id).first()
        if not run:
            raise ValueError(f"AnonymizationRun {run_id} not found")

        run.status = "running"
        run.started_at = datetime.now(timezone.utc)

        if run.source_type == "uploaded_dataset":
            response_ids = [
                r[0]
                for r in db.query(UploadedDatasetRow.id)
                .filter(UploadedDatasetRow.dataset_id == run.dataset_id)
                .order_by(UploadedDatasetRow.row_index)
                .all()
            ]
        else:
            response_ids = [
                r[0]
                for r in db.query(Response.id)
                .filter(Response.survey_id == run.survey_id)
                .all()
            ]

        run.total_records = len(response_ids)
        db.commit()
    except Exception:
        db.close()
        raise

    db.close()

    if not response_ids:
        # Nothing to do — go straight to finalize
        finalize_run.apply_async(
            args=[run_id],
            link_error=mark_run_failed.s(run_id=run_id),
        )
        return

    # Chunk into batches of BATCH_SIZE
    chunks = [
        response_ids[i: i + BATCH_SIZE]
        for i in range(0, len(response_ids), BATCH_SIZE)
    ]

    batch_group = group(
        anonymize_batch.s(run_id, chunk).set(
            link_error=mark_run_failed.s(run_id=run_id)
        )
        for chunk in chunks
    )

    pipeline = chain(
        batch_group,
        compute_k_anonymity.si(run_id).set(
            link_error=mark_run_failed.s(run_id=run_id)
        ),
    )
    pipeline.apply_async()


# ---------------------------------------------------------------------------
# Task 2: anonymize_batch
# ---------------------------------------------------------------------------

@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)
def anonymize_batch(self, run_id: int, response_ids: list[int]) -> None:
    """Generalize + redact a batch of survey responses or dataset rows.

    Idempotency: we check for existing rows before inserting and before
    incrementing the Redis counter, so retried tasks don't double-count.
    """
    db = SessionLocal()
    r = _redis_client()
    try:
        # Load the run once for source_type & k_threshold
        run = db.query(AnonymizationRun).filter(AnonymizationRun.id == run_id).first()
        if not run:
            raise ValueError(f"Run {run_id} not found")

        # Idempotency check — query differs by source type:
        # - Survey runs: keyed by original_response_id (FK to responses)
        # - Dataset runs: keyed by dataset_row_id (plain integer, no FK)
        if run.source_type == "uploaded_dataset":
            existing = {
                row[0]
                for row in db.query(AnonymizedResponse.dataset_row_id)
                .filter(
                    AnonymizedResponse.run_id == run_id,
                    AnonymizedResponse.dataset_row_id.in_(response_ids),
                )
                .all()
            }
        else:
            existing = {
                row[0]
                for row in db.query(AnonymizedResponse.original_response_id)
                .filter(
                    AnonymizedResponse.run_id == run_id,
                    AnonymizedResponse.original_response_id.in_(response_ids),
                )
                .all()
            }

        new_records: list[AnonymizedResponse] = []
        newly_processed_ids: list[int] = []

        if run.source_type == "uploaded_dataset":
            if run.dataset_mapping_json is not None:
                col_roles = json.loads(run.dataset_mapping_json)
            else:
                col_roles = dict(db.query(DatasetColumnMapping.column_name, DatasetColumnMapping.role)
                                 .filter(DatasetColumnMapping.dataset_id == run.dataset_id).all())
            lat_col = next((c for c, r in col_roles.items() if r == "gps_lat"), None)
            lon_col = next((c for c, r in col_roles.items() if r == "gps_lon"), None)

            dataset_rows = (
                db.query(UploadedDatasetRow)
                .filter(UploadedDatasetRow.dataset_id == run.dataset_id, UploadedDatasetRow.id.in_(response_ids))
                .all()
            )

            # Per-batch value-consistency cache: (col_lower::raw_val) → (anon_val, failed)
            # Guarantees identical raw values always produce identical anonymized values
            # within a batch, and eliminates redundant Presidio HTTP calls.
            _anon_cache: dict[str, tuple[Any, bool]] = {}

            # Determine which quasi-identifier columns are numeric for bucketing
            _numeric_qi_cols: set[str] = set()
            for col_name, role in col_roles.items():
                if role == "quasi_identifier":
                    # Probe first non-null value in this batch to detect numeric type
                    for d_row in dataset_rows:
                        probe = (d_row.raw_data or {}).get(col_name)
                        if probe is not None:
                            try:
                                float(probe)
                                _numeric_qi_cols.add(col_name)
                            except (TypeError, ValueError):
                                pass
                            break

            for d_row in dataset_rows:
                if d_row.id in existing:
                    continue

                raw_data = d_row.raw_data or {}
                payload: dict[str, Any] = {"dataset_row_id": d_row.id, "row_index": d_row.row_index}
                quasi_dict: dict[str, str] = {}
                any_redaction_failed = False

                # Handle GPS lat & lon pair if present
                if lat_col and lon_col:
                    lat_val = raw_data.get(lat_col)
                    lon_val = raw_data.get(lon_col)
                    lat_gen, lon_gen = generalize_gps(lat_val, lon_val, precision=1)
                    payload["gps_lat_gen"] = lat_gen
                    payload["gps_lng_gen"] = lon_gen
                    if lat_gen is not None:
                        quasi_dict["gps_lat_gen"] = str(lat_gen)
                    if lon_gen is not None:
                        quasi_dict["gps_lng_gen"] = str(lon_gen)

                for col_name, role in col_roles.items():
                    val = raw_data.get(col_name)

                    # Determine if this column contains PII by name
                    col_lower = col_name.lower().replace(" ", "").replace("_", "").replace("-", "")
                    is_pii_col = any(
                        k in col_lower
                        for k in (
                            "name", "email", "phone", "mobile", "contact", "tele",
                            "dob", "birth", "address", "location", "street",
                            "aadhaar", "aadhar", "pan", "passport",
                            "driver", "license", "dl",
                        )
                    )

                    if role == "direct_identifier":
                        # Dropped completely from anonymized payload
                        logger.debug("Dropping direct_identifier column '%s'", col_name)
                        continue

                    elif role == "free_text":
                        # Pass the shared cache so identical values hit Presidio once
                        anon_val, failed = anonymize_column_value(col_name, val, _cache=_anon_cache)
                        payload[col_name] = anon_val
                        if failed:
                            any_redaction_failed = True

                    elif role in ("gps_lat", "gps_lon"):
                        # Already generalized above via the lat/lon pair logic
                        pass

                    elif role == "date":
                        d_gen = date_only(val)  # now handles ISO strings
                        payload[col_name + "_date"] = str(d_gen) if d_gen else None
                        quasi_dict[col_name + "_date"] = str(d_gen) if d_gen else "None"

                    elif role == "duration_seconds":
                        dur_b = bucket_duration(val)  # now handles string-typed numbers
                        payload[col_name + "_bucket"] = dur_b
                        quasi_dict[col_name + "_bucket"] = dur_b

                    elif role == "quasi_identifier":
                        if is_pii_col:
                            anon_val, failed = anonymize_column_value(col_name, val, _cache=_anon_cache)
                            payload[col_name] = anon_val
                            if failed:
                                any_redaction_failed = True
                        elif col_name in _numeric_qi_cols:
                            # Generalise numeric quasi-identifiers into ranges for better
                            # k-anonymity grouping (e.g. Age=25 → '20-30')
                            bucketed = bucket_numeric(val, bucket_size=10)
                            payload[col_name] = bucketed
                            quasi_dict[col_name] = bucketed
                        else:
                            payload[col_name] = val
                            quasi_dict[col_name] = str(val) if val is not None else "None"

                    elif role in ("sensitive", "ignore"):
                        if is_pii_col:
                            anon_val, failed = anonymize_column_value(col_name, val, _cache=_anon_cache)
                            payload[col_name] = anon_val
                            if failed:
                                any_redaction_failed = True
                        else:
                            payload[col_name] = val

                payload["any_redaction_failed"] = any_redaction_failed

                qi_keys = sorted(list(quasi_dict.keys()))
                eq_key = compute_equivalence_key(quasi_dict, qi_keys)

                new_records.append(
                    AnonymizedResponse(
                        run_id=run_id,
                        original_response_id=None,      # NULL — not a survey response
                        dataset_row_id=d_row.id,         # correct column for dataset rows
                        anonymized_payload=json.dumps(payload),
                        equivalence_class_key=eq_key,
                    )
                )
                newly_processed_ids.append(d_row.id)

        else:
            # Existing behavior for survey responses
            responses = (
                db.query(Response)
                .filter(Response.survey_id == run.survey_id, Response.id.in_(response_ids))
                .all()
            )

            all_question_ids = {a.question_id for resp in responses for a in resp.answers}
            question_types: dict[int, str] = {}
            if all_question_ids:
                rows = (
                    db.query(Question.id, Question.type)
                    .filter(Question.id.in_(all_question_ids))
                    .all()
                )
                question_types = {row[0]: row[1] for row in rows}

            text_cache = {}
            for resp in responses:
                if resp.id in existing:
                    continue  # Already processed — skip to preserve idempotency

                paradata = survey_paradata(resp)

                # --- Redact free-text answers ---
                answers_payload: list[dict] = []
                for ans in resp.answers:
                    q_type = question_types.get(ans.question_id, "")
                    if q_type == "free_text" and ans.value:
                        redacted_value, redaction_failed = redact_free_text(ans.value, _cache=text_cache)
                    else:
                        redacted_value = ans.value
                        redaction_failed = False
                    answers_payload.append(
                        {
                            "question_id": ans.question_id,
                            "value": redacted_value,
                            "redaction_failed": redaction_failed,
                        }
                    )

                payload = {
                    "original_response_id": resp.id,
                    **paradata,
                    "answers": answers_payload,
                    # Track if any answer had a Presidio failure
                    "any_redaction_failed": any(a["redaction_failed"] for a in answers_payload),
                }

                eq_key = compute_equivalence_key(
                    paradata,
                    QUASI_IDENTIFIERS,
                )

                new_records.append(
                    AnonymizedResponse(
                        run_id=run_id,
                        original_response_id=resp.id,
                        anonymized_payload=json.dumps(payload),
                        equivalence_class_key=eq_key,
                    )
                )
                newly_processed_ids.append(resp.id)

        # Commit in a single transaction.  If there's a conflict (e.g. Celery
        # retry race), fall back to inserting one row at a time so that only
        # the duplicate is skipped instead of the entire batch being lost.
        if new_records:
            try:
                db.add_all(new_records)
                db.commit()
            except IntegrityError:
                db.rollback()
                logger.warning(
                    "Bulk insert conflict in run %d — falling back to per-row insert",
                    run_id,
                )
                # Per-row fallback: skip rows that are already present
                for record in new_records:
                    try:
                        db.add(record)
                        db.commit()
                    except IntegrityError:
                        db.rollback()  # skip this one duplicate
                    except Exception:
                        db.rollback()
                        raise

        # Increment Redis counter only for records we actually inserted
        if newly_processed_ids:
            r.incrby(_progress_key(run_id), len(newly_processed_ids))

    except IntegrityError:
        # Should rarely reach here after the per-row fallback above,
        # but guard anyway to avoid crashing the worker.
        db.rollback()
        logger.warning("Integrity error in run %d batch — likely a duplicate insert during retry", run_id)
    except Exception as exc:
        db.rollback()
        logger.exception("anonymize_batch failed for run %d: %s", run_id, exc)
        raise self.retry(exc=exc)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Task 3: compute_k_anonymity
# ---------------------------------------------------------------------------

def _violating_keys(db, run: AnonymizationRun, keys: set[str] | None = None) -> list[str]:
    rows = db.query(AnonymizedResponse.equivalence_class_key, AnonymizedResponse.anonymized_payload).filter(
        AnonymizedResponse.run_id == run.id,
        AnonymizedResponse.equivalence_class_key != "SUPPRESSED",
    )
    if keys is not None:
        rows = rows.filter(AnonymizedResponse.equivalence_class_key.in_(keys))
    groups = defaultdict(list)
    for key, payload in rows:
        groups[key].append(json.loads(payload))
    columns = sensitive_columns(db, run)
    return [key for key, payloads in groups.items() if violates_thresholds(payloads, run, columns)]


@celery_app.task(bind=True)
def compute_k_anonymity(self, run_id: int) -> None:
    """Group AnonymizedResponse rows by equivalence key; dispatch coarsening if needed."""
    db = SessionLocal()
    try:
        run = db.query(AnonymizationRun).filter(AnonymizationRun.id == run_id).first()
        if not run:
            raise ValueError(f"Run {run_id} not found")

        all_violating = _violating_keys(db, run)

        if all_violating:
            chain(
                coarsen_and_reprocess.si(run_id, all_violating, pass_number=1).set(
                    link_error=mark_run_failed.s(run_id=run_id)
                ),
                finalize_run.si(run_id).set(
                    link_error=mark_run_failed.s(run_id=run_id)
                ),
            ).apply_async()
        else:
            finalize_run.apply_async(
                args=[run_id],
                link_error=mark_run_failed.s(run_id=run_id),
            )
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Task 4: coarsen_and_reprocess
# ---------------------------------------------------------------------------

@celery_app.task(bind=True)
def coarsen_and_reprocess(self, run_id: int, violating_keys: list[str], pass_number: int = 1) -> None:
    """Re-generalize records in violating equivalence classes at a coarser GPS level.

    Runs all coarsening passes synchronously in a loop to avoid a race condition
    where the chained `finalize_run` would execute before recursive async passes
    completed.

    Coarsening ladder (GPS precision only — free-text is NOT re-redacted):
        pass 1: precision 1 → 0  (round to nearest degree)
        pass 2: precision 0 (suppress records still in violation)
        pass 3+: suppress remaining violators

    A record is 'suppressed' by setting its equivalence_class_key to 'SUPPRESSED'
    and clearing GPS from its payload.
    """
    db = SessionLocal()
    try:
        run = db.get(AnonymizationRun, run_id)
        if run is None:
            raise ValueError(f"Run {run_id} not found")

        current_violating_keys = violating_keys
        current_pass = pass_number

        while current_violating_keys:
            records = (
                db.query(AnonymizedResponse)
                .filter(
                    AnonymizedResponse.run_id == run_id,
                    AnonymizedResponse.equivalence_class_key.in_(current_violating_keys),
                )
                .all()
            )

            if not records:
                break

            if run.source_type == "uploaded_dataset" or current_pass > MAX_COARSEN_PASSES:
                # Suppress all remaining violators
                for rec in records:
                    payload = json.loads(rec.anonymized_payload)
                    payload["suppressed"] = True
                    payload["gps_lat_gen"] = None
                    payload["gps_lng_gen"] = None
                    rec.anonymized_payload = json.dumps(payload)
                    rec.equivalence_class_key = "SUPPRESSED"
                db.commit()
                logger.info("Run %d: suppressed %d records after max coarsening passes", run_id, len(records))
                break

            updated_keys: set[str] = set()
            for rec in records:
                payload = json.loads(rec.anonymized_payload)
                lat_raw = payload.get("gps_lat_gen")
                lng_raw = payload.get("gps_lng_gen")

                new_lat, new_lng = survey_coordinates(lat_raw, lng_raw, level=1)
                payload["gps_lat_gen"] = new_lat
                payload["gps_lng_gen"] = new_lng
                payload["coarsening_pass"] = current_pass

                new_key = compute_equivalence_key(
                    {
                        "gps_lat_gen": str(new_lat),
                        "gps_lng_gen": str(new_lng),
                        "duration_bucket": payload.get("duration_bucket"),
                        "date": payload.get("date"),
                    },
                    QUASI_IDENTIFIERS,
                )
                rec.anonymized_payload = json.dumps(payload)
                rec.equivalence_class_key = new_key
                updated_keys.add(new_key)

            db.commit()

            current_violating_keys = _violating_keys(db, run, updated_keys)

            current_pass += 1

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Task 5: finalize_run
# ---------------------------------------------------------------------------

@celery_app.task(bind=True)
def finalize_run(self, run_id: int) -> None:
    """Mark run completed and sync the processed_records count from Redis."""
    db = SessionLocal()
    r = _redis_client()
    try:
        run = db.query(AnonymizationRun).filter(AnonymizationRun.id == run_id).first()
        if not run:
            raise ValueError(f"Run {run_id} not found")

        # Read live count from Redis (may differ from DB if retries happened)
        redis_count = r.get(_progress_key(run_id))
        processed = int(redis_count) if redis_count is not None else run.processed_records

        run.status = "completed"
        run.completed_at = datetime.now(timezone.utc)
        run.processed_records = processed
        run.progress_pct = 100.0
        db.commit()

        # Clean up Redis key
        r.delete(_progress_key(run_id))
        logger.info("Run %d completed. %d records processed.", run_id, processed)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
