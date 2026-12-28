"""Pydantic schemas for recording management, upload handshake, and job summaries."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.lifecycle import JobStage, JobStatus, RecordingStatus


class CreateRecordingRequest(BaseModel):
    """Request body for initiating a two-step direct audio upload."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=255)
    original_filename: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=128)
    file_size_bytes: int = Field(gt=0)

    @field_validator("title", "original_filename", "mime_type")
    @classmethod
    def _reject_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be empty or whitespace only.")
        return cleaned


class RecordingResponse(BaseModel):
    """Serialized recording metadata returned to its authenticated owner."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    overview: str | None = None
    storage_path: str
    original_filename: str
    mime_type: str
    file_size_bytes: int | None = None
    duration_seconds: int | None = None
    detected_language: str | None = None
    status: RecordingStatus
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class UploadInstructions(BaseModel):
    """Short-lived direct-to-Storage upload details returned on recording creation."""

    bucket: str
    path: str
    upload_url: str
    token: str
    method: Literal["PUT"] = "PUT"
    content_type: str
    max_file_size_bytes: int


class CreateRecordingResponse(BaseModel):
    """Response payload for POST /api/v1/recordings."""

    recording: RecordingResponse
    upload: UploadInstructions


class RecordingListResponse(BaseModel):
    """Paginated list of authenticated user's recordings."""

    items: list[RecordingResponse]
    total: int
    limit: int
    offset: int


class ProcessingJobSummary(BaseModel):
    """Safe summary of a processing job returned by recording endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    recording_id: uuid.UUID
    stage: JobStage
    status: JobStatus
    attempts: int
    max_attempts: int
    next_retry_at: datetime | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class CompleteUploadResponse(BaseModel):
    """Response payload for POST /api/v1/recordings/{recording_id}/complete-upload."""

    recording: RecordingResponse
    job: ProcessingJobSummary
    already_completed: bool = False


KnowledgeItemType = Literal["fact", "decision", "question", "action_item"]

PROCESSING_STAGE_ORDER: tuple[JobStage, ...] = (
    "transcription",
    "chunking",
    "extraction",
    "merging",
    "validation",
)


class AudioUrlResponse(BaseModel):
    """Short-lived signed download URL for private audio playback."""

    recording_id: uuid.UUID
    url: str
    expires_in_seconds: int = Field(gt=0)
    expires_at: datetime


class StageStatusSummary(BaseModel):
    """Safe per-stage processing status without internal payloads or worker IDs."""

    stage: JobStage
    status: JobStatus | Literal["not_started"]
    attempts: int = 0
    max_attempts: int = 0
    next_retry_at: datetime | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime | None = None


class RecordingStatusResponse(BaseModel):
    """Processing status and ordered per-stage progress for a recording."""

    recording_id: uuid.UUID
    status: RecordingStatus
    current_stage: JobStage | None = None
    progress_percent: int = Field(ge=0, le=100)
    completed_stages: int = Field(ge=0)
    total_stages: int = Field(ge=1)
    can_retry: bool = False
    retryable_stage: JobStage | None = None
    error_message: str | None = None
    stages: list[StageStatusSummary]
    updated_at: datetime


class RetryRecordingRequest(BaseModel):
    """Optional request body for retrying a failed processing stage."""

    model_config = ConfigDict(extra="forbid")

    stage: JobStage | None = None


class RetryRecordingResponse(BaseModel):
    """Response payload for POST /api/v1/recordings/{recording_id}/retry."""

    recording: RecordingResponse
    job: ProcessingJobSummary
    retried_stage: JobStage


class TranscriptSegmentResponse(BaseModel):
    """Authoritative transcript segment returned to the recording owner."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    segment_index: int
    speaker_label: str | None = None
    start_ms: int
    end_ms: int
    text: str
    language: str | None = None


class TranscriptListResponse(BaseModel):
    """Paginated transcript segments ordered by segment_index ascending."""

    items: list[TranscriptSegmentResponse]
    total: int
    limit: int
    offset: int


class EvidenceReferenceResponse(BaseModel):
    """Authoritative transcript evidence reference resolved from PostgreSQL."""

    transcript_segment_id: uuid.UUID
    segment_index: int
    start_ms: int
    end_ms: int
    speaker_label: str | None = None
    text: str
    language: str | None = None


class KnowledgeItemResponse(BaseModel):
    """Structured knowledge item grounded in resolved transcript evidence."""

    id: uuid.UUID
    topic_id: uuid.UUID | None = None
    item_type: KnowledgeItemType
    content: str
    confidence: float | None = None
    evidence: list[EvidenceReferenceResponse] = Field(default_factory=list)


class TopicNodeResponse(BaseModel):
    """Hierarchical topic node with nested subtopics, items, and evidence."""

    id: uuid.UUID
    parent_topic_id: uuid.UUID | None = None
    title: str
    summary: str | None = None
    order_index: int
    evidence: list[EvidenceReferenceResponse] = Field(default_factory=list)
    knowledge_items: list[KnowledgeItemResponse] = Field(default_factory=list)
    children: list[TopicNodeResponse] = Field(default_factory=list)


TopicNodeResponse.model_rebuild()


class KnowledgeCountsResponse(BaseModel):
    """Summary counts for extracted knowledge entities."""

    topics: int = 0
    knowledge_items: int = 0
    fact: int = 0
    decision: int = 0
    question: int = 0
    action_item: int = 0
    evidence_links: int = 0


class KnowledgeResponse(BaseModel):
    """Full recording overview, topic hierarchy, knowledge items, and evidence."""

    recording_id: uuid.UUID
    status: RecordingStatus
    detected_language: str | None = None
    overview: str | None = None
    topics: list[TopicNodeResponse] = Field(default_factory=list)
    knowledge_items: list[KnowledgeItemResponse] = Field(default_factory=list)
    unassigned_items: list[KnowledgeItemResponse] = Field(default_factory=list)
    counts: KnowledgeCountsResponse = Field(default_factory=KnowledgeCountsResponse)
