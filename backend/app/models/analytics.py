"""Transactional-outbox model for the Parquet analytics pipeline.

Reliability design notes
------------------------
* ``response_id`` has NO foreign-key constraint.  The outbox is a
  producer-side queue:  survey responses are deleted through ORM cascades
  (survey deletion), and a FK would force the deletion handler to know
  about analytics rows.  Orphaned rows are reconciled by the exporter
  worker sweep instead.
* ``response_id`` IS unique — one outbox row per submitted response.
  Ingestion is therefore idempotent even under duplicate task delivery.
* Status lifecycle:  pending -> processing -> processed
                       processing -> pending (stale-worker sweep retry)
                       processing -> failed (attempts exhausted)
                       pending  -> deleted (survey removed / retention sweep)
* The rows act as a *persistent checkpoint*: only rows with
  ``status != processed`` need analytical work, so no timestamp-based
  tracking is required.
"""
from datetime import datetime, timezone

from sqlalchemy import Column, Integer, String, DateTime, Index

from app.database import Base


class AnalyticsOutbox(Base):
    """Marks a committed survey response as awaiting analytical export."""

    __tablename__ = "analytics_outbox"

    id = Column(Integer, primary_key=True, autoincrement=True)
    response_id = Column(Integer, nullable=False, unique=True, index=True)
    survey_id = Column(Integer, nullable=False, index=True)
    status = Column(String(20), nullable=False, default="pending")
    attempts = Column(Integer, nullable=False, default=0)
    last_attempted_at = Column(DateTime, nullable=True)
    error_message = Column(String(512), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    processed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        # Claim query pattern: status + age ordered by id (bounded batches).
        Index("ix_analytics_outbox_status", "status", "last_attempted_at"),
    )
