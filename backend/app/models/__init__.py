from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Text, Boolean, Float, DateTime,
    ForeignKey, UniqueConstraint, Index, JSON,
)
from sqlalchemy.orm import relationship
from app.database import Base

from app.models.dataset import UploadedDataset, UploadedDatasetRow, DatasetColumnMapping
from app.models.analytics import AnalyticsOutbox
from app.models.synthetic import SyntheticResponse, SyntheticRun


class Workspace(Base):
    __tablename__ = "workspaces"

    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)


class WorkspaceInvitation(Base):
    __tablename__ = "workspace_invitations"

    token_digest = Column(String(64), primary_key=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    email = Column(String(255), nullable=False)
    role = Column(String(50), nullable=False)
    expires_at = Column(DateTime, nullable=False)


class SurveyCollector(Base):
    """A collection channel for a survey.

    collector_type: 'enumerator_app' — the existing authenticated enumerator flow
                    'public_link'     — unauthenticated shareable link

    Public-link collectors generate a cryptographically random public_token
    which forms the publicly shareable URL slug.  Enumerator-app collectors
    are created automatically during the migration backfill and have no token.
    """
    __tablename__ = "survey_collectors"

    id = Column(Integer, primary_key=True, autoincrement=True)
    survey_id = Column(Integer, ForeignKey("surveys.id"), nullable=False)
    collector_type = Column(String(50), nullable=False)  # 'enumerator_app' | 'public_link'
    status = Column(String(50), nullable=False, default="active")  # 'active' | 'closed'
    # public_link-specific (NULL for enumerator_app collectors)
    public_token = Column(String(128), nullable=True, unique=True, index=True)
    response_limit = Column(Integer, nullable=True)  # NULL = unlimited
    expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)

    survey = relationship("Survey", back_populates="collectors")
    creator = relationship("User")
    responses = relationship("Response", back_populates="collector")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), nullable=False, default="enumerator")  # 'admin' | 'enumerator'
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=True, index=True)

    surveys_created = relationship("Survey", back_populates="creator")
    responses = relationship("Response", back_populates="enumerator")


class Survey(Base):
    __tablename__ = "surveys"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    is_active = Column(Boolean, default=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=True, index=True)

    creator = relationship("User", back_populates="surveys_created")
    questions = relationship("Question", back_populates="survey", cascade="all, delete-orphan", order_by="Question.order")
    branch_rules = relationship("BranchRule", back_populates="survey", cascade="all, delete-orphan")
    responses = relationship("Response", back_populates="survey", cascade="all, delete-orphan")
    collectors = relationship("SurveyCollector", back_populates="survey", cascade="all, delete-orphan")


class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    survey_id = Column(Integer, ForeignKey("surveys.id"), nullable=False)
    text = Column(Text, nullable=False)
    type = Column(String(50), nullable=False)  # 'single_select' | 'multi_select' | 'free_text'
    options_json = Column(Text, nullable=True)
    order = Column(Integer, nullable=False, default=0)
    ai_generated = Column(Boolean, default=False)
    validation_status = Column(String(50), default="valid")  # 'pending' | 'valid' | 'invalid'

    survey = relationship("Survey", back_populates="questions")
    answers = relationship("Answer", back_populates="question", cascade="all, delete-orphan")


class BranchRule(Base):
    __tablename__ = "branch_rules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    survey_id = Column(Integer, ForeignKey("surveys.id"), nullable=False)
    from_question_id = Column(Integer, ForeignKey("questions.id"), nullable=False)
    condition_json = Column(Text, nullable=False)
    to_question_id = Column(Integer, ForeignKey("questions.id"), nullable=False)

    survey = relationship("Survey", back_populates="branch_rules")
    from_question = relationship("Question", foreign_keys=[from_question_id])
    to_question = relationship("Question", foreign_keys=[to_question_id])


class Response(Base):
    __tablename__ = "responses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    survey_id = Column(Integer, ForeignKey("surveys.id"), nullable=False)
    # nullable=True: public-link responses have no enumerator
    enumerator_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    # collector_id links to SurveyCollector; NULL only for pre-collector legacy rows
    collector_id = Column(Integer, ForeignKey("survey_collectors.id"), nullable=True)
    # Browser-generated UUID for anonymous public respondents (NOT security-sensitive)
    respondent_session_id = Column(String(255), nullable=True)
    submitted_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    duration_seconds = Column(Float, nullable=True)
    gps_lat = Column(Float, nullable=True)
    gps_lng = Column(Float, nullable=True)

    # Paradata fields
    gps_start_lat = Column(Float, nullable=True)
    gps_start_lng = Column(Float, nullable=True)
    gps_end_lat = Column(Float, nullable=True)
    gps_end_lng = Column(Float, nullable=True)
    gps_available = Column(Boolean, default=False, nullable=False)
    total_duration_ms = Column(Integer, nullable=True)
    question_timings_json = Column(Text, nullable=True)

    survey = relationship("Survey", back_populates="responses")
    enumerator = relationship("User", back_populates="responses", foreign_keys=[enumerator_id])
    collector = relationship("SurveyCollector", back_populates="responses")
    answers = relationship("Answer", back_populates="response", cascade="all, delete-orphan")
    fraud_score = relationship("FraudScore", back_populates="response", uselist=False)
    anonymized_record = relationship("AnonymizedRecord", back_populates="response", uselist=False)


class Answer(Base):
    __tablename__ = "answers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    response_id = Column(Integer, ForeignKey("responses.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=False)
    value = Column(Text, nullable=True)
    answer_duration_seconds = Column(Float, nullable=True)

    response = relationship("Response", back_populates="answers")
    question = relationship("Question", back_populates="answers")


class FraudScore(Base):
    __tablename__ = "fraud_scores"

    id = Column(Integer, primary_key=True, autoincrement=True)
    response_id = Column(Integer, ForeignKey("responses.id"), unique=True, nullable=False)
    score = Column(Float, nullable=False)
    features_json = Column(Text, nullable=True)
    explanation = Column(Text, nullable=True)
    status = Column(String(50), default="pending")  # 'pending' | 'reviewed' | 'confirmed_fraud' | 'dismissed'

    response = relationship("Response", back_populates="fraud_score")


class AnonymizedRecord(Base):
    __tablename__ = "anonymized_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    response_id = Column(Integer, ForeignKey("responses.id"), nullable=False)
    generalized_fields_json = Column(Text, nullable=True)
    risk_metric = Column(Float, nullable=True)

    response = relationship("Response", back_populates="anonymized_record")


class AnonymizationRun(Base):
    """Tracks a single Celery-based anonymization job for a survey or dataset."""
    __tablename__ = "anonymization_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    survey_id = Column(Integer, ForeignKey("surveys.id"), nullable=True)
    source_type = Column(
        String(50), nullable=False, default="survey_response"
    )  # 'survey_response' | 'uploaded_dataset'
    dataset_id = Column(Integer, ForeignKey("uploaded_datasets.id"), nullable=True)
    dataset_mapping_json = Column(Text, nullable=True)
    privacy_policy = Column(JSON, nullable=True)
    privacy_report = Column(JSON, nullable=True)
    status = Column(
        String(50), nullable=False, default="queued"
    )  # queued | running | completed | failed
    k_threshold = Column(Integer, nullable=False, default=3)
    l_diversity_threshold = Column(Integer, nullable=True)
    progress_pct = Column(Float, nullable=False, default=0.0)
    total_records = Column(Integer, nullable=True)
    processed_records = Column(Integer, nullable=False, default=0)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    survey = relationship("Survey")
    dataset = relationship("UploadedDataset")
    creator = relationship("User")
    anonymized_responses = relationship(
        "AnonymizedResponse", back_populates="run", cascade="all, delete-orphan"
    )


class AnonymizedResponse(Base):
    """Stores the generalized + PII-redacted payload for a single survey response or dataset row.

    Two mutually-exclusive ID columns track the originating record:
    - original_response_id  (FK → responses.id)   — used for survey-response runs
    - dataset_row_id        (plain Integer, no FK) — used for uploaded-dataset runs

    Keeping them separate avoids FK constraint violations when dataset row IDs
    are stored alongside survey response IDs in the same table.
    """
    __tablename__ = "anonymized_responses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(Integer, ForeignKey("anonymization_runs.id"), nullable=False)
    # Survey-response path: FK to responses.id
    original_response_id = Column(Integer, ForeignKey("responses.id"), nullable=True)
    # Dataset path: plain integer referencing uploaded_dataset_rows.id (no FK to avoid
    # cross-table constraint violations when dataset row IDs != any response ID)
    dataset_row_id = Column(Integer, nullable=True, index=True)
    # JSON string of generalized fields + redacted free-text answers
    anonymized_payload = Column(Text, nullable=False)
    # SHA-256 of quasi-identifier values — used for k-anonymity grouping
    equivalence_class_key = Column(String(64), nullable=False, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        # Survey runs: each (run, response) pair must be unique
        UniqueConstraint("run_id", "original_response_id", name="uq_run_response"),
        # Dataset runs: each (run, dataset_row) pair must be unique
        UniqueConstraint("run_id", "dataset_row_id", name="uq_run_dataset_row"),
    )

    run = relationship("AnonymizationRun", back_populates="anonymized_responses")
    original_response = relationship("Response")


class AnonymizationReleaseApproval(Base):
    __tablename__ = "anonymization_release_approvals"

    run_id = Column(Integer, ForeignKey("anonymization_runs.id"), primary_key=True)
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    fingerprint = Column(String(64), nullable=False)
    approved_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))


class AnonymizationDownloadEvent(Base):
    __tablename__ = "anonymization_download_events"

    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, ForeignKey("anonymization_runs.id"), nullable=False, index=True)
    downloaded_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    fingerprint = Column(String(64), nullable=False)
    file_format = Column(String(4), nullable=False)
    row_count = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))


class SubmissionReceipt(Base):
    __tablename__ = "submission_receipts"
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    submission_id = Column(String(36), primary_key=True)
    survey_id = Column(Integer, ForeignKey("surveys.id"), nullable=False)
    payload_hash = Column(String(64), nullable=False)
    response_id = Column(Integer, ForeignKey("responses.id"), nullable=False)


class RedactionReview(Base):
    __tablename__ = "redaction_reviews"
    row_id = Column(Integer, ForeignKey("anonymized_responses.id"), primary_key=True)
    status = Column(String(20), nullable=False)
    payload_hash = Column(String(64), nullable=False)
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=False)


class RedactionReviewEvent(Base):
    __tablename__ = "redaction_review_events"
    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, ForeignKey("anonymization_runs.id"), nullable=False, index=True)
    row_id = Column(Integer, ForeignKey("anonymized_responses.id"), nullable=False)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String(20), nullable=False)
    reason = Column(Text, nullable=False)
    before_hash = Column(String(64), nullable=False)
    after_hash = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
