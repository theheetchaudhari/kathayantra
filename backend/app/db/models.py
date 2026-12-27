"""SQLAlchemy 2.x ORM models mapped to the existing Supabase PostgreSQL schema.

Note: supabase/migrations/ is the sole source of truth for database schema
migrations, constraints, RLS policies, and Storage policies. Do not run
Base.metadata.create_all() against Supabase.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base for Kathayantra ORM models."""


class Recording(Base):
    """ORM mapping for public.recordings."""

    __tablename__ = "recordings"
    __table_args__ = (
        UniqueConstraint("storage_path", name="recordings_storage_path_key"),
        UniqueConstraint("id", "user_id", name="recordings_id_user_id_key"),
        CheckConstraint(
            "status IN ('uploading', 'queued', 'processing', 'completed', 'failed')",
            name="recordings_status_check",
        ),
        {"schema": "public"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    overview: Mapped[str | None] = mapped_column(Text, nullable=True)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    original_filename: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(Text, nullable=False)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detected_language: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="uploading")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class ProcessingJob(Base):
    """ORM mapping for public.processing_jobs."""

    __tablename__ = "processing_jobs"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="processing_jobs_idempotency_key_key"),
        UniqueConstraint(
            "recording_id", "stage", name="processing_jobs_recording_stage_key"
        ),
        CheckConstraint(
            "stage IN ('transcription', 'chunking', 'extraction', 'merging', 'validation')",
            name="processing_jobs_stage_check",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed')",
            name="processing_jobs_status_check",
        ),
        CheckConstraint("attempts >= 0", name="processing_jobs_attempts_check"),
        CheckConstraint("max_attempts > 0", name="processing_jobs_max_attempts_check"),
        {"schema": "public"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    recording_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.recordings.id", ondelete="CASCADE"),
        nullable=False,
    )
    stage: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    locked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    locked_by: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class TranscriptSegment(Base):
    """ORM mapping for public.transcript_segments."""

    __tablename__ = "transcript_segments"
    __table_args__ = (
        UniqueConstraint(
            "recording_id",
            "segment_index",
            name="transcript_segments_recording_index_key",
        ),
        UniqueConstraint(
            "recording_id",
            "id",
            name="transcript_segments_recording_id_key",
        ),
        CheckConstraint(
            "segment_index >= 0",
            name="transcript_segments_segment_index_check",
        ),
        CheckConstraint(
            "start_ms >= 0",
            name="transcript_segments_start_ms_check",
        ),
        CheckConstraint(
            "end_ms >= start_ms",
            name="transcript_segments_end_ms_check",
        ),
        {"schema": "public"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    recording_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.recordings.id", ondelete="CASCADE"),
        nullable=False,
    )
    segment_index: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    end_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Topic(Base):
    """ORM mapping for public.topics."""

    __tablename__ = "topics"
    __table_args__ = (
        UniqueConstraint("recording_id", "id", name="topics_recording_id_key"),
        ForeignKeyConstraint(
            ["recording_id", "parent_topic_id"],
            ["public.topics.recording_id", "public.topics.id"],
            name="topics_parent_same_recording_fkey",
            ondelete="CASCADE",
        ),
        CheckConstraint("order_index >= 0", name="topics_order_index_check"),
        CheckConstraint(
            "parent_topic_id IS NULL OR parent_topic_id <> id",
            name="topics_no_self_parent_check",
        ),
        {"schema": "public"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    recording_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.recordings.id", ondelete="CASCADE"),
        nullable=False,
    )
    parent_topic_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class KnowledgeItem(Base):
    """ORM mapping for public.knowledge_items."""

    __tablename__ = "knowledge_items"
    __table_args__ = (
        UniqueConstraint("recording_id", "id", name="knowledge_items_recording_id_key"),
        ForeignKeyConstraint(
            ["recording_id", "topic_id"],
            ["public.topics.recording_id", "public.topics.id"],
            name="knowledge_items_topic_same_recording_fkey",
        ),
        CheckConstraint(
            "item_type IN ('fact', 'decision', 'question', 'action_item')",
            name="knowledge_items_item_type_check",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="knowledge_items_confidence_check",
        ),
        {"schema": "public"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    recording_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.recordings.id", ondelete="CASCADE"),
        nullable=False,
    )
    topic_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    item_type: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class EvidenceLink(Base):
    """ORM mapping for public.evidence_links."""

    __tablename__ = "evidence_links"
    __table_args__ = (
        ForeignKeyConstraint(
            ["recording_id", "transcript_segment_id"],
            [
                "public.transcript_segments.recording_id",
                "public.transcript_segments.id",
            ],
            name="evidence_links_segment_same_recording_fkey",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["recording_id", "topic_id"],
            ["public.topics.recording_id", "public.topics.id"],
            name="evidence_links_topic_same_recording_fkey",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["recording_id", "knowledge_item_id"],
            ["public.knowledge_items.recording_id", "public.knowledge_items.id"],
            name="evidence_links_item_same_recording_fkey",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "(topic_id IS NOT NULL) <> (knowledge_item_id IS NOT NULL)",
            name="evidence_links_exactly_one_target_check",
        ),
        {"schema": "public"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    recording_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.recordings.id", ondelete="CASCADE"),
        nullable=False,
    )
    topic_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    knowledge_item_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    transcript_segment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ApiUsageLog(Base):
    """ORM mapping for public.api_usage_logs."""

    __tablename__ = "api_usage_logs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('success', 'error')",
            name="api_usage_logs_status_check",
        ),
        {"schema": "public"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    recording_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.recordings.id", ondelete="SET NULL"),
        nullable=True,
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.processing_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    provider: Mapped[str] = mapped_column(Text, nullable=False, default="sarvam")
    model: Mapped[str] = mapped_column(Text, nullable=False)
    operation: Mapped[str] = mapped_column(Text, nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    audio_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
