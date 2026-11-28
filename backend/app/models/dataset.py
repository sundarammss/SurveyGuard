"""
app/models/dataset.py — Models for uploaded external datasets.
"""
from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Text, DateTime, ForeignKey, Index, JSON,
)
from sqlalchemy.orm import relationship

from app.database import Base


class UploadedDataset(Base):
    """Tracks an uploaded CSV/Excel dataset."""
    __tablename__ = "uploaded_datasets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    filename = Column(String(255), nullable=False)
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=True, index=True)
    row_count = Column(Integer, nullable=False)
    column_names = Column(JSON, nullable=False)  # list[str]
    status = Column(
        String(50), nullable=False, default="pending_mapping"
    )  # 'pending_mapping' | 'ready' | 'purged'
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    purged_at = Column(DateTime, nullable=True)

    uploader = relationship("User")
    rows = relationship("UploadedDatasetRow", back_populates="dataset", cascade="all, delete-orphan")
    mappings = relationship("DatasetColumnMapping", back_populates="dataset", cascade="all, delete-orphan")


class UploadedDatasetRow(Base):
    """Stores a single raw un-anonymized row from an uploaded dataset."""
    __tablename__ = "uploaded_dataset_rows"

    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(Integer, ForeignKey("uploaded_datasets.id"), nullable=False, index=True)
    row_index = Column(Integer, nullable=False)
    raw_data = Column(JSON, nullable=False)  # dict of {column_name: value}

    dataset = relationship("UploadedDataset", back_populates="rows")


class DatasetColumnMapping(Base):
    """Maps a column in an uploaded dataset to an anonymization role."""
    __tablename__ = "dataset_column_mappings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(Integer, ForeignKey("uploaded_datasets.id"), nullable=False, index=True)
    column_name = Column(String(255), nullable=False)
    role = Column(
        String(50), nullable=False
    )  # 'direct_identifier' | 'quasi_identifier' | 'sensitive' | 'free_text' | 'gps_lat' | 'gps_lon' | 'date' | 'duration_seconds' | 'ignore'

    dataset = relationship("UploadedDataset", back_populates="mappings")
