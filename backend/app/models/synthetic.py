from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Text, func

from app.database import Base


class SyntheticRun(Base):
    __tablename__ = "synthetic_runs"

    id = Column(Integer, primary_key=True)
    survey_id = Column(Integer, ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    audience = Column(String(500), nullable=False)
    requested_count = Column(Integer, nullable=False)
    completed_count = Column(Integer, nullable=False, default=0)
    failed_count = Column(Integer, nullable=False, default=0)
    phase = Column(String(30), nullable=False, default="queued")
    reason = Column(Text)
    last_failure = Column(Text)
    retrieval_mode = Column(String(20), nullable=False, default="keyword")
    definition_fingerprint = Column(String(64), nullable=False)
    snapshot = Column(JSON, nullable=False)
    candidates = Column(JSON)


class SyntheticResponse(Base):
    __tablename__ = "synthetic_responses"

    run_id = Column(Integer, ForeignKey("synthetic_runs.id", ondelete="CASCADE"), primary_key=True)
    persona_id = Column(String(64), primary_key=True)
    position = Column(Integer, nullable=False)
    answers = Column(JSON, nullable=False)
