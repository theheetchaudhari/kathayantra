"""PostgreSQL-backed processing job queue using SQLAlchemy 2.x and FOR UPDATE SKIP LOCKED."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.lifecycle import (
    JOB_STAGES,
    assert_job_transition,
    assert_recording_transition,
    sanitize_error_message,
)
from app.core.logging import redact_secrets
from app.db.models import ProcessingJob, Recording

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LeaseRecoveryResult:
    """Summary of expired worker leases processed in a recovery pass."""

    retried_job_ids: tuple[uuid.UUID, ...] = ()
    failed_job_ids: tuple[uuid.UUID, ...] = ()


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(UTC)


def default_idempotency_key(recording_id: uuid.UUID, stage: str, run: int = 1) -> str:
    """Build the deterministic idempotency key for a processing stage."""
    return f"{recording_id}:{stage}:{run}"


def compute_retry_delay_seconds(
    attempts: int,
    *,
    base_delay_seconds: int = 30,
    max_delay_seconds: int = 900,
) -> int:
    """Compute bounded exponential backoff delay in seconds."""
    exponent = max(0, attempts - 1)
    delay = base_delay_seconds * (2**exponent)
    return min(delay, max_delay_seconds)


def _clean_error(message: str, secrets: tuple[str, ...] = ()) -> str:
    return sanitize_error_message(redact_secrets(message, secrets))


def enqueue_job(
    session: Session,
    *,
    recording_id: uuid.UUID,
    stage: str,
    idempotency_key: str | None = None,
    max_attempts: int = 3,
    prompt_version: str | None = None,
    model_name: str | None = None,
    payload: dict[str, Any] | None = None,
) -> tuple[ProcessingJob, bool]:
    """Idempotently enqueue a processing job inside the caller's transaction.

    Returns (job, created). Respects both UNIQUE(idempotency_key) and
    UNIQUE(recording_id, stage). Does not commit so callers can compose this
    with recording state transitions atomically.
    """
    if stage not in JOB_STAGES:
        raise ValueError(f"Unsupported processing stage: {stage!r}")
    if max_attempts <= 0:
        raise ValueError("max_attempts must be > 0")

    key = (idempotency_key or default_idempotency_key(recording_id, stage)).strip()
    if not key:
        raise ValueError("idempotency_key must not be empty")

    stmt = (
        pg_insert(ProcessingJob)
        .values(
            recording_id=recording_id,
            stage=stage,
            status="pending",
            attempts=0,
            max_attempts=max_attempts,
            idempotency_key=key,
            prompt_version=prompt_version,
            model_name=model_name,
            payload=payload,
        )
        .on_conflict_do_nothing()
        .returning(ProcessingJob.id)
    )
    inserted_id = session.execute(stmt).scalar_one_or_none()
    if inserted_id is not None:
        job = session.get(ProcessingJob, inserted_id)
        assert job is not None
        return job, True

    existing = session.execute(
        select(ProcessingJob).where(
            or_(
                ProcessingJob.idempotency_key == key,
                and_(
                    ProcessingJob.recording_id == recording_id,
                    ProcessingJob.stage == stage,
                ),
            )
        )
    ).scalar_one()
    return existing, False


def claim_next_job(
    session: Session,
    *,
    worker_id: str,
    now: datetime | None = None,
) -> ProcessingJob | None:
    """Atomically claim the next eligible pending job using FOR UPDATE SKIP LOCKED.

    Commits the claim transaction immediately so the row lock is released quickly
    while the logical lease (`status='running'`, `locked_at`, `locked_by`) stays set.
    """
    if not worker_id.strip():
        raise ValueError("worker_id must not be empty")

    timestamp = now or utc_now()

    stmt = (
        select(ProcessingJob)
        .where(
            ProcessingJob.status == "pending",
            ProcessingJob.attempts < ProcessingJob.max_attempts,
            or_(
                ProcessingJob.next_retry_at.is_(None),
                ProcessingJob.next_retry_at <= timestamp,
            ),
        )
        .order_by(
            ProcessingJob.next_retry_at.asc().nullsfirst(),
            ProcessingJob.created_at.asc(),
        )
        .limit(1)
        .with_for_update(skip_locked=True)
    )

    job = session.execute(stmt).scalar_one_or_none()
    if job is None:
        session.rollback()
        return None

    assert_job_transition(job.status, "running")
    job.status = "running"
    job.locked_at = timestamp
    job.locked_by = worker_id
    job.attempts += 1
    job.next_retry_at = None
    job.error_message = None
    if job.started_at is None:
        job.started_at = timestamp

    recording = session.get(Recording, job.recording_id)
    if recording is not None and recording.status == "queued":
        assert_recording_transition(recording.status, "processing")
        recording.status = "processing"
        recording.error_message = None

    session.commit()
    session.refresh(job)
    return job


def recover_expired_leases(
    session: Session,
    *,
    lease_timeout_seconds: int = 600,
    retry_base_delay_seconds: int = 30,
    retry_max_delay_seconds: int = 900,
    limit: int = 50,
    now: datetime | None = None,
) -> LeaseRecoveryResult:
    """Recover jobs whose worker lease expired using FOR UPDATE SKIP LOCKED."""
    timestamp = now or utc_now()
    cutoff = timestamp - timedelta(seconds=lease_timeout_seconds)

    stmt = (
        select(ProcessingJob)
        .where(
            ProcessingJob.status == "running",
            ProcessingJob.locked_at.is_not(None),
            ProcessingJob.locked_at < cutoff,
        )
        .order_by(ProcessingJob.locked_at.asc())
        .limit(limit)
        .with_for_update(skip_locked=True)
    )

    expired_jobs = list(session.execute(stmt).scalars().all())
    if not expired_jobs:
        session.rollback()
        return LeaseRecoveryResult()

    retried_ids: list[uuid.UUID] = []
    failed_ids: list[uuid.UUID] = []

    for job in expired_jobs:
        recording = session.get(Recording, job.recording_id)
        if job.attempts < job.max_attempts:
            assert_job_transition(job.status, "pending")
            delay_seconds = compute_retry_delay_seconds(
                job.attempts,
                base_delay_seconds=retry_base_delay_seconds,
                max_delay_seconds=retry_max_delay_seconds,
            )
            job.status = "pending"
            job.locked_at = None
            job.locked_by = None
            job.next_retry_at = timestamp + timedelta(seconds=delay_seconds)
            job.error_message = "Worker lease expired; job scheduled for retry."
            if recording is not None and recording.status == "processing":
                assert_recording_transition(recording.status, "queued")
                recording.status = "queued"
            retried_ids.append(job.id)
        else:
            assert_job_transition(job.status, "failed")
            terminal_msg = "Worker lease expired after maximum attempts."
            job.status = "failed"
            job.locked_at = None
            job.locked_by = None
            job.next_retry_at = None
            job.completed_at = timestamp
            job.error_message = terminal_msg
            if recording is not None and recording.status in {"queued", "processing"}:
                assert_recording_transition(recording.status, "failed")
                recording.status = "failed"
                recording.error_message = terminal_msg
            failed_ids.append(job.id)

    session.commit()
    return LeaseRecoveryResult(
        retried_job_ids=tuple(retried_ids),
        failed_job_ids=tuple(failed_ids),
    )


def _lock_owned_running_job(
    session: Session,
    *,
    job_id: uuid.UUID,
    worker_id: str,
    expected_attempt: int | None = None,
) -> ProcessingJob | None:
    conditions = [
        ProcessingJob.id == job_id,
        ProcessingJob.status == "running",
        ProcessingJob.locked_by == worker_id,
    ]
    if expected_attempt is not None:
        conditions.append(ProcessingJob.attempts == expected_attempt)
    return session.execute(
        select(ProcessingJob).where(*conditions).with_for_update()
    ).scalar_one_or_none()


def renew_job_lease(
    session: Session,
    *,
    job_id: uuid.UUID,
    worker_id: str,
    expected_attempt: int | None = None,
    now: datetime | None = None,
) -> bool:
    """Renew locked_at for a running job if still owned by worker_id (and attempt)."""
    timestamp = now or utc_now()
    job = _lock_owned_running_job(
        session,
        job_id=job_id,
        worker_id=worker_id,
        expected_attempt=expected_attempt,
    )
    if job is None:
        session.rollback()
        return False

    job.locked_at = timestamp
    session.commit()
    return True


def update_job_payload(
    session: Session,
    *,
    job_id: uuid.UUID,
    worker_id: str,
    payload_patch: dict[str, Any],
    remove_keys: tuple[str, ...] = (),
    model_name: str | None = None,
    expected_attempt: int | None = None,
) -> bool:
    """Atomically merge metadata into processing_jobs.payload while holding the lease."""
    job = _lock_owned_running_job(
        session,
        job_id=job_id,
        worker_id=worker_id,
        expected_attempt=expected_attempt,
    )
    if job is None:
        session.rollback()
        return False

    merged = dict(job.payload or {})
    for key in remove_keys:
        merged.pop(key, None)
    merged.update(payload_patch)
    job.payload = merged
    if model_name is not None:
        job.model_name = model_name
    session.commit()
    return True


def complete_job(
    session: Session,
    *,
    job_id: uuid.UUID,
    worker_id: str,
    mark_recording_completed: bool = False,
    expected_attempt: int | None = None,
    now: datetime | None = None,
) -> ProcessingJob | None:
    """Mark a running job completed if still owned by worker_id (lease fencing)."""
    timestamp = now or utc_now()
    job = _lock_owned_running_job(
        session,
        job_id=job_id,
        worker_id=worker_id,
        expected_attempt=expected_attempt,
    )
    if job is None:
        session.rollback()
        return None

    assert_job_transition(job.status, "completed")
    job.status = "completed"
    job.locked_at = None
    job.locked_by = None
    job.next_retry_at = None
    job.error_message = None
    if job.started_at is None:
        job.started_at = timestamp
    job.completed_at = max(timestamp, job.started_at)

    if mark_recording_completed:
        recording = session.get(Recording, job.recording_id)
        if recording is not None and recording.status in {"queued", "processing"}:
            assert_recording_transition(recording.status, "completed")
            recording.status = "completed"
            recording.error_message = None

    session.commit()
    session.refresh(job)
    return job


def complete_job_and_enqueue_next(
    session: Session,
    *,
    job_id: uuid.UUID,
    worker_id: str,
    expected_attempt: int | None = None,
    payload_patch: dict[str, Any] | None = None,
    prompt_version: str | None = None,
    model_name: str | None = None,
    next_stage: str | None = None,
    next_stage_max_attempts: int = 3,
    next_stage_prompt_version: str | None = None,
    next_stage_model_name: str | None = None,
    next_stage_payload: dict[str, Any] | None = None,
    mark_recording_completed: bool = False,
    now: datetime | None = None,
) -> tuple[ProcessingJob, ProcessingJob | None] | None:
    """Atomically finalize a running job, patch metadata, and enqueue the next stage.

    Enforces `(status='running', locked_by, attempts)` lease fencing before mutating
    any row. Returns `(completed_job, next_job)` or `None` if lease ownership was lost.
    """
    timestamp = now or utc_now()
    job = _lock_owned_running_job(
        session,
        job_id=job_id,
        worker_id=worker_id,
        expected_attempt=expected_attempt,
    )
    if job is None:
        session.rollback()
        return None

    if payload_patch:
        merged = dict(job.payload or {})
        merged.update(payload_patch)
        job.payload = merged
    if prompt_version is not None:
        job.prompt_version = prompt_version
    if model_name is not None:
        job.model_name = model_name

    assert_job_transition(job.status, "completed")
    job.status = "completed"
    job.locked_at = None
    job.locked_by = None
    job.next_retry_at = None
    job.error_message = None
    if job.started_at is None:
        job.started_at = timestamp
    job.completed_at = max(timestamp, job.started_at)

    next_job: ProcessingJob | None = None
    if next_stage is not None:
        next_job, _created = enqueue_job(
            session,
            recording_id=job.recording_id,
            stage=next_stage,
            idempotency_key=default_idempotency_key(
                job.recording_id, next_stage, run=1
            ),
            max_attempts=next_stage_max_attempts,
            prompt_version=next_stage_prompt_version,
            model_name=next_stage_model_name,
            payload=next_stage_payload,
        )
    elif mark_recording_completed:
        recording = session.get(Recording, job.recording_id)
        if recording is not None and recording.status in {"queued", "processing"}:
            assert_recording_transition(recording.status, "completed")
            recording.status = "completed"
            recording.error_message = None

    session.commit()
    session.refresh(job)
    if next_job is not None:
        session.refresh(next_job)
    return job, next_job


def fail_job(
    session: Session,
    *,
    job_id: uuid.UUID,
    worker_id: str,
    error_message: str,
    retryable: bool = True,
    retry_after_seconds: int | None = None,
    expected_attempt: int | None = None,
    retry_base_delay_seconds: int = 30,
    retry_max_delay_seconds: int = 900,
    secrets: tuple[str, ...] = (),
    now: datetime | None = None,
) -> ProcessingJob | None:
    """Record a job failure with retry scheduling or terminal failure (lease-fenced)."""
    timestamp = now or utc_now()
    job = _lock_owned_running_job(
        session,
        job_id=job_id,
        worker_id=worker_id,
        expected_attempt=expected_attempt,
    )
    if job is None:
        session.rollback()
        return None

    sanitized_error = _clean_error(error_message, secrets=secrets)
    recording = session.get(Recording, job.recording_id)

    if retryable and job.attempts < job.max_attempts:
        assert_job_transition(job.status, "pending")
        delay_seconds = compute_retry_delay_seconds(
            job.attempts,
            base_delay_seconds=retry_base_delay_seconds,
            max_delay_seconds=retry_max_delay_seconds,
        )
        if retry_after_seconds is not None and retry_after_seconds > 0:
            delay_seconds = max(
                delay_seconds, min(retry_after_seconds, retry_max_delay_seconds)
            )
        job.status = "pending"
        job.locked_at = None
        job.locked_by = None
        job.next_retry_at = timestamp + timedelta(seconds=delay_seconds)
        job.error_message = sanitized_error
        if recording is not None and recording.status == "processing":
            assert_recording_transition(recording.status, "queued")
            recording.status = "queued"
            recording.error_message = None
    else:
        assert_job_transition(job.status, "failed")
        job.status = "failed"
        job.locked_at = None
        job.locked_by = None
        job.next_retry_at = None
        if job.started_at is None:
            job.started_at = timestamp
        job.completed_at = max(timestamp, job.started_at)
        job.error_message = sanitized_error
        if recording is not None and recording.status in {"queued", "processing"}:
            assert_recording_transition(recording.status, "failed")
            recording.status = "failed"
            recording.error_message = sanitized_error

    session.commit()
    session.refresh(job)
    return job
