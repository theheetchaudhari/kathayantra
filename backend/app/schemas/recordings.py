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
