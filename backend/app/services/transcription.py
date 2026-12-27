"""Transactional, lease-fenced transcript persistence and API usage logging."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.lifecycle import assert_job_transition, assert_recording_transition
from app.db.models import ApiUsageLog, ProcessingJob, Recording, TranscriptSegment
from app.services.job_queue import default_idempotency_key, enqueue_job, utc_now
from app.services.sarvam_transcription import ParsedTranscription

logger = logging.getLogger(__name__)

_MAX_RECORDING_DURATION_SECONDS = 1800


class TranscriptLeaseLostError(RuntimeError):
    """Raised when a worker loses ownership of a job before final transcript commit."""


def _normalize_duration_seconds(raw_seconds: float | None) -> int | None:
    """Convert audio duration to an integer respecting public.recordings CHECK (1..1800)."""
    if raw_seconds is None or raw_seconds <= 0:
        return None
    rounded = max(1, round(raw_seconds))
    if rounded > _MAX_RECORDING_DURATION_SECONDS:
        return None
    return rounded


def _normalize_usage_audio_seconds(raw_seconds: float | None) -> int | None:
    if raw_seconds is None or raw_seconds < 0:
        return None
    return round(raw_seconds)


def persist_transcription_result(
    session: Session,
    *,
    job_id: uuid.UUID,
    worker_id: str,
    expected_attempt: int,
    recording_id: uuid.UUID,
    parsed: ParsedTranscription,
    payload_updates: dict[str, Any] | None = None,
    mark_recording_completed: bool = True,
    enqueue_next_stage: str | None = None,
    next_stage_max_attempts: int = 3,
    now: datetime | None = None,
) -> ProcessingJob:
    """Atomically persist transcript segments, metadata, usage log, and job completion.

    Enforces row-level lease fencing (`status='running'`, `locked_by=worker_id`,
    `attempts=expected_attempt`) BEFORE mutating any transcript or recording row.
    """
    timestamp = now or utc_now()

    job = session.execute(
        select(ProcessingJob)
        .where(
            ProcessingJob.id == job_id,
            ProcessingJob.status == "running",
            ProcessingJob.locked_by == worker_id,
            ProcessingJob.attempts == expected_attempt,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if job is None:
        session.rollback()
        raise TranscriptLeaseLostError(
            "Worker lease was lost before transcript persistence."
        )

    recording = session.execute(
        select(Recording).where(Recording.id == recording_id).with_for_update()
    ).scalar_one_or_none()
    if recording is None:
        session.rollback()
        raise RuntimeError("Recording was deleted before transcript persistence.")

    # Atomic replacement ensures retries never leave duplicate or partial segments.
    session.execute(
        delete(TranscriptSegment).where(TranscriptSegment.recording_id == recording_id)
    )
    if parsed.segments:
        session.add_all(
            [
                TranscriptSegment(
                    recording_id=recording_id,
                    segment_index=segment.segment_index,
                    speaker_label=segment.speaker_label,
                    start_ms=segment.start_ms,
                    end_ms=segment.end_ms,
                    text=segment.text,
                    language=segment.language,
                )
                for segment in parsed.segments
            ]
        )

    if parsed.detected_language is not None:
        recording.detected_language = parsed.detected_language
    duration_int = _normalize_duration_seconds(parsed.audio_duration_seconds)
    if duration_int is not None:
        recording.duration_seconds = duration_int

    if mark_recording_completed and recording.status in {"queued", "processing"}:
        assert_recording_transition(recording.status, "completed")
        recording.status = "completed"
        recording.error_message = None

    merged_payload = dict(job.payload or {})
    if payload_updates:
        merged_payload.update(payload_updates)
    merged_payload["sarvam_job_id"] = parsed.sarvam_job_id
    merged_payload["sarvam_job_state"] = "completed"
    merged_payload["sarvam_request_id"] = parsed.request_id
    merged_payload["transcription_metadata"] = parsed.metadata_dict()
    job.payload = merged_payload
    job.model_name = parsed.model

    assert_job_transition(job.status, "completed")
    job.status = "completed"
    job.locked_at = None
    job.locked_by = None
    job.next_retry_at = None
    job.error_message = None
    if job.started_at is None:
        job.started_at = timestamp
    job.completed_at = max(timestamp, job.started_at)

    session.add(
        ApiUsageLog(
            recording_id=recording_id,
            job_id=job_id,
            provider="sarvam",
            model=parsed.model,
            operation="batch_transcription",
            audio_seconds=_normalize_usage_audio_seconds(parsed.audio_duration_seconds),
            status="success",
        )
    )

    if enqueue_next_stage is not None:
        enqueue_job(
            session,
            recording_id=recording_id,
            stage=enqueue_next_stage,
            idempotency_key=default_idempotency_key(
                recording_id, enqueue_next_stage, run=1
            ),
            max_attempts=next_stage_max_attempts,
        )

    session.commit()
    session.refresh(job)
    return job


def record_api_usage_log(
    session: Session,
    *,
    recording_id: uuid.UUID | None,
    job_id: uuid.UUID | None,
    model: str,
    operation: str = "batch_transcription",
    audio_seconds: float | None = None,
    status: str = "error",
) -> None:
    """Best-effort insert into public.api_usage_logs without masking caller errors."""
    try:
        session.add(
            ApiUsageLog(
                recording_id=recording_id,
                job_id=job_id,
                provider="sarvam",
                model=model,
                operation=operation,
                audio_seconds=_normalize_usage_audio_seconds(audio_seconds),
                status=status,
            )
        )
        session.commit()
    except Exception as exc:  # noqa: BLE001 - best-effort telemetry must never mask root error
        session.rollback()
        logger.warning(
            "Failed to record Sarvam API usage log",
            extra={
                "recording_id": str(recording_id) if recording_id else None,
                "job_id": str(job_id) if job_id else None,
                "status": status,
                "error_type": type(exc).__name__,
            },
        )
