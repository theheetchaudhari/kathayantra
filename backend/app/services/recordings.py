"""Recording management and secure two-step audio upload handshake service."""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.core.lifecycle import (
    ALLOWED_AUDIO_MIME_TYPES,
    MIME_TO_AUDIO_FAMILY,
    assert_recording_transition,
    build_storage_path,
    sanitize_filename,
    validate_audio_mime_type,
    validate_storage_path,
)
from app.db.models import ProcessingJob, Recording
from app.schemas.recordings import (
    CompleteUploadResponse,
    CreateRecordingRequest,
    CreateRecordingResponse,
    ProcessingJobSummary,
    RecordingListResponse,
    RecordingResponse,
    UploadInstructions,
)
from app.services.job_queue import default_idempotency_key, enqueue_job
from app.services.storage import StorageObjectInfo, SupabaseStorageService

logger = logging.getLogger(__name__)

_ALREADY_QUEUED_OR_DONE_STATUSES = frozenset({"queued", "processing", "completed"})
_INITIAL_JOB_STAGE = "transcription"


def _get_owned_recording(
    session: Session,
    *,
    recording_id: uuid.UUID,
    user_id: uuid.UUID,
    for_update: bool = False,
) -> Recording:
    stmt = select(Recording).where(
        Recording.id == recording_id,
        Recording.user_id == user_id,
    )
    if for_update:
        stmt = stmt.with_for_update()
    recording = session.execute(stmt).scalar_one_or_none()
    if recording is None:
        raise AppError(
            status_code=404,
            code="recording_not_found",
            message="Recording not found.",
        )
    return recording


def _get_initial_job(
    session: Session, *, recording_id: uuid.UUID
) -> ProcessingJob | None:
    return session.execute(
        select(ProcessingJob).where(
            ProcessingJob.recording_id == recording_id,
            ProcessingJob.stage == _INITIAL_JOB_STAGE,
        )
    ).scalar_one_or_none()


def _validate_uploaded_object(
    obj_info: StorageObjectInfo,
    *,
    expected_mime_type: str,
    max_upload_size_bytes: int,
) -> int:
    if obj_info.size_bytes is None or obj_info.size_bytes <= 0:
        raise AppError(
            status_code=400,
            code="invalid_audio_file",
            message="Uploaded audio object is empty or missing valid size metadata.",
        )
    if obj_info.size_bytes > max_upload_size_bytes:
        raise AppError(
            status_code=400,
            code="file_too_large",
            message="Uploaded audio file exceeds the maximum allowed size.",
        )

    if obj_info.content_type is not None:
        if obj_info.content_type not in ALLOWED_AUDIO_MIME_TYPES:
            raise AppError(
                status_code=400,
                code="unsupported_audio_format",
                message=(
                    f"Uploaded file content type '{obj_info.content_type}' "
                    "is not permitted."
                ),
            )
        expected_family = MIME_TO_AUDIO_FAMILY.get(expected_mime_type)
        actual_family = MIME_TO_AUDIO_FAMILY.get(obj_info.content_type)
        if expected_family and actual_family and expected_family != actual_family:
            raise AppError(
                status_code=400,
                code="mime_type_mismatch",
                message="Uploaded file content type does not match the declared recording format.",
            )

    return obj_info.size_bytes


def create_recording(
    session: Session,
    *,
    user_id: uuid.UUID,
    payload: CreateRecordingRequest,
    storage_service: SupabaseStorageService,
    settings: Settings,
) -> CreateRecordingResponse:
    """Create a recording row in 'uploading' status and return signed upload instructions."""
    normalized_mime = validate_audio_mime_type(payload.mime_type)
    if payload.file_size_bytes > settings.max_upload_size_bytes:
        raise AppError(
            status_code=400,
            code="file_too_large",
            message=(
                f"File size exceeds the maximum allowed limit of "
                f"{settings.max_upload_size_mb} MiB."
            ),
        )

    safe_filename = sanitize_filename(
        payload.original_filename, mime_type=normalized_mime
    )
    recording_id = uuid.uuid4()
    storage_path = build_storage_path(
        user_id=user_id,
        recording_id=recording_id,
        safe_filename=safe_filename,
    )

    recording = Recording(
        id=recording_id,
        user_id=user_id,
        title=payload.title,
        storage_path=storage_path,
        original_filename=safe_filename,
        mime_type=normalized_mime,
        file_size_bytes=payload.file_size_bytes,
        status="uploading",
    )
    session.add(recording)
    session.commit()
    session.refresh(recording)

    try:
        signed_upload = storage_service.create_signed_upload_url(storage_path)
    except Exception:
        # Compensating cleanup so failed signed-URL generation leaves no dangling row.
        try:
            persisted = session.get(Recording, recording_id)
            if persisted is not None:
                session.delete(persisted)
                session.commit()
        except Exception:
            session.rollback()
            logger.exception(
                "Failed compensating delete for recording after upload URL failure",
                extra={"recording_id": str(recording_id)},
            )
        raise

    logger.info(
        "Created recording and issued signed upload URL",
        extra={
            "recording_id": str(recording.id),
            "user_id": str(user_id),
            "mime_type": recording.mime_type,
        },
    )

    return CreateRecordingResponse(
        recording=RecordingResponse.model_validate(recording),
        upload=UploadInstructions(
            bucket=storage_service.bucket_name,
            path=signed_upload.path,
            upload_url=signed_upload.upload_url,
            token=signed_upload.token,
            content_type=normalized_mime,
            max_file_size_bytes=settings.max_upload_size_bytes,
        ),
    )


def list_recordings(
    session: Session,
    *,
    user_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> RecordingListResponse:
    """List recordings owned by the authenticated user with pagination."""
    total = int(
        session.execute(
            select(func.count())
            .select_from(Recording)
            .where(Recording.user_id == user_id)
        ).scalar_one()
    )
    items = list(
        session.execute(
            select(Recording)
            .where(Recording.user_id == user_id)
            .order_by(Recording.created_at.desc(), Recording.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return RecordingListResponse(
        items=[RecordingResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_recording(
    session: Session,
    *,
    recording_id: uuid.UUID,
    user_id: uuid.UUID,
) -> RecordingResponse:
    """Return a single recording owned by the authenticated user."""
    recording = _get_owned_recording(
        session, recording_id=recording_id, user_id=user_id
    )
    return RecordingResponse.model_validate(recording)


def delete_recording(
    session: Session,
    *,
    recording_id: uuid.UUID,
    user_id: uuid.UUID,
    storage_service: SupabaseStorageService,
) -> None:
    """Delete a user-owned recording from PostgreSQL and clean up its Storage object."""
    recording = _get_owned_recording(
        session, recording_id=recording_id, user_id=user_id, for_update=True
    )
    storage_path = recording.storage_path
    session.delete(recording)
    session.commit()

    # Best-effort Storage cleanup after DB commit so committed deletions stay consistent.
    try:
        removed = storage_service.remove_object(storage_path)
        logger.info(
            "Deleted recording and attempted Storage cleanup",
            extra={
                "recording_id": str(recording_id),
                "user_id": str(user_id),
                "storage_object_removed": removed,
            },
        )
    except AppError as exc:
        logger.warning(
            "Orphaned Storage object left for cleanup after recording deletion",
            extra={
                "recording_id": str(recording_id),
                "storage_path": storage_path,
                "error_code": exc.code,
            },
        )


def complete_upload(
    session: Session,
    *,
    recording_id: uuid.UUID,
    user_id: uuid.UUID,
    storage_service: SupabaseStorageService,
    settings: Settings,
) -> CompleteUploadResponse:
    """Verify the uploaded Storage object and atomically queue the transcription job.

    Uses a 3-phase flow to avoid holding a PostgreSQL row lock during Storage HTTP I/O:
    1. Short read to check ownership and short-circuit duplicate completions.
    2. Storage metadata inspection and validation outside any DB lock.
    3. Locked DB transaction transitioning recording -> 'queued' and idempotently
       enqueuing the initial 'transcription' job.
    """
    recording = _get_owned_recording(
        session, recording_id=recording_id, user_id=user_id
    )

    if recording.status in _ALREADY_QUEUED_OR_DONE_STATUSES:
        existing_job = _get_initial_job(session, recording_id=recording.id)
        if existing_job is not None:
            return CompleteUploadResponse(
                recording=RecordingResponse.model_validate(recording),
                job=ProcessingJobSummary.model_validate(existing_job),
                already_completed=True,
            )
        raise AppError(
            status_code=409,
            code="processing_job_missing",
            message="Recording upload is already finalized, but its initial job is missing.",
        )

    if recording.status != "uploading":
        raise AppError(
            status_code=409,
            code="invalid_state_transition",
            message=f"Cannot complete upload for recording in '{recording.status}' status.",
        )

    storage_path = recording.storage_path
    declared_mime = recording.mime_type
    validate_storage_path(
        storage_path, expected_user_id=user_id, expected_recording_id=recording_id
    )
    # End the read transaction before external Storage I/O.
    session.rollback()

    obj_info = storage_service.get_object_info(storage_path)
    if obj_info is None:
        raise AppError(
            status_code=404,
            code="storage_object_not_found",
            message="Uploaded audio file was not found in storage.",
        )

    authoritative_size = _validate_uploaded_object(
        obj_info,
        expected_mime_type=declared_mime,
        max_upload_size_bytes=settings.max_upload_size_bytes,
    )

    locked_recording = _get_owned_recording(
        session, recording_id=recording_id, user_id=user_id, for_update=True
    )
    if locked_recording.status in _ALREADY_QUEUED_OR_DONE_STATUSES:
        existing_job = _get_initial_job(session, recording_id=locked_recording.id)
        session.rollback()
        if existing_job is not None:
            return CompleteUploadResponse(
                recording=RecordingResponse.model_validate(locked_recording),
                job=ProcessingJobSummary.model_validate(existing_job),
                already_completed=True,
            )
        raise AppError(
            status_code=409,
            code="processing_job_missing",
            message="Recording upload is already finalized, but its initial job is missing.",
        )

    if locked_recording.status != "uploading":
        session.rollback()
        raise AppError(
            status_code=409,
            code="invalid_state_transition",
            message=(
                f"Cannot complete upload for recording in '{locked_recording.status}' status."
            ),
        )

    assert_recording_transition(locked_recording.status, "queued")
    locked_recording.status = "queued"
    locked_recording.file_size_bytes = authoritative_size
    locked_recording.error_message = None

    job, created = enqueue_job(
        session,
        recording_id=locked_recording.id,
        stage=_INITIAL_JOB_STAGE,
        idempotency_key=default_idempotency_key(
            locked_recording.id, _INITIAL_JOB_STAGE, run=1
        ),
        max_attempts=settings.worker_max_attempts,
        payload={
            "storage_path": locked_recording.storage_path,
            "mime_type": locked_recording.mime_type,
            "file_size_bytes": authoritative_size,
        },
    )

    session.commit()
    session.refresh(locked_recording)
    session.refresh(job)

    logger.info(
        "Completed recording upload and enqueued processing job",
        extra={
            "recording_id": str(locked_recording.id),
            "job_id": str(job.id),
            "user_id": str(user_id),
            "job_created": created,
        },
    )

    return CompleteUploadResponse(
        recording=RecordingResponse.model_validate(locked_recording),
        job=ProcessingJobSummary.model_validate(job),
        already_completed=not created,
    )
