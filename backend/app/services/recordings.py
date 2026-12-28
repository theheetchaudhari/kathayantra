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
    assert_job_transition,
    assert_recording_transition,
    build_storage_path,
    sanitize_filename,
    validate_audio_mime_type,
    validate_storage_path,
)
from app.db.models import (
    EvidenceLink,
    KnowledgeItem,
    ProcessingJob,
    Recording,
    Topic,
    TranscriptSegment,
)
from app.schemas.recordings import (
    PROCESSING_STAGE_ORDER,
    AudioUrlResponse,
    CompleteUploadResponse,
    CreateRecordingRequest,
    CreateRecordingResponse,
    EvidenceReferenceResponse,
    KnowledgeCountsResponse,
    KnowledgeItemResponse,
    KnowledgeResponse,
    ProcessingJobSummary,
    RecordingListResponse,
    RecordingResponse,
    RecordingStatusResponse,
    RetryRecordingResponse,
    StageStatusSummary,
    TopicNodeResponse,
    TranscriptListResponse,
    TranscriptSegmentResponse,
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


def get_recording_audio_url(
    session: Session,
    *,
    recording_id: uuid.UUID,
    user_id: uuid.UUID,
    storage_service: SupabaseStorageService,
    settings: Settings,
) -> AudioUrlResponse:
    """Verify ownership and return a short-lived signed download URL for playback."""
    recording = _get_owned_recording(
        session, recording_id=recording_id, user_id=user_id
    )
    if recording.status == "uploading":
        raise AppError(
            status_code=409,
            code="audio_not_ready",
            message="Recording audio upload has not been completed yet.",
        )

    storage_path = recording.storage_path
    validate_storage_path(
        storage_path, expected_user_id=user_id, expected_recording_id=recording_id
    )
    # Release DB transaction before external Storage signing HTTP call.
    session.rollback()

    signed = storage_service.create_signed_download_url(
        storage_path,
        expires_in_seconds=settings.signed_audio_url_expires_seconds,
    )
    logger.info(
        "Issued signed audio playback URL",
        extra={
            "recording_id": str(recording_id),
            "user_id": str(user_id),
            "expires_in_seconds": signed.expires_in_seconds,
        },
    )
    return AudioUrlResponse(
        recording_id=recording_id,
        url=signed.signed_url,
        expires_in_seconds=signed.expires_in_seconds,
        expires_at=signed.expires_at,
    )


def get_recording_status(
    session: Session,
    *,
    recording_id: uuid.UUID,
    user_id: uuid.UUID,
) -> RecordingStatusResponse:
    """Return recording status and safe ordered per-stage processing summaries."""
    recording = _get_owned_recording(
        session, recording_id=recording_id, user_id=user_id
    )
    jobs = list(
        session.execute(
            select(ProcessingJob).where(ProcessingJob.recording_id == recording_id)
        )
        .scalars()
        .all()
    )
    jobs_by_stage = {job.stage: job for job in jobs}

    stages: list[StageStatusSummary] = []
    completed_count = 0
    running_stage: str | None = None
    first_failed_stage: str | None = None
    first_pending_stage: str | None = None
    last_completed_stage: str | None = None

    for stage_name in PROCESSING_STAGE_ORDER:
        job = jobs_by_stage.get(stage_name)
        if job is None:
            stages.append(StageStatusSummary(stage=stage_name, status="not_started"))
            continue

        if job.status == "completed":
            completed_count += 1
            last_completed_stage = stage_name
        elif job.status == "running" and running_stage is None:
            running_stage = stage_name
        elif job.status == "failed" and first_failed_stage is None:
            first_failed_stage = stage_name
        elif job.status == "pending" and first_pending_stage is None:
            first_pending_stage = stage_name

        stages.append(
            StageStatusSummary(
                stage=stage_name,
                status=job.status,  # type: ignore[arg-type]
                attempts=job.attempts,
                max_attempts=job.max_attempts,
                next_retry_at=job.next_retry_at,
                error_message=job.error_message,
                started_at=job.started_at,
                completed_at=job.completed_at,
                updated_at=job.updated_at,
            )
        )

    total_stages = len(PROCESSING_STAGE_ORDER)
    if recording.status == "completed":
        progress_percent = 100
        current_stage = None
    else:
        raw_progress = round((completed_count / total_stages) * 100)
        progress_percent = (
            min(raw_progress, 99) if completed_count < total_stages else 99
        )
        current_stage = (
            running_stage
            or first_failed_stage
            or first_pending_stage
            or last_completed_stage
        )

    can_retry = False
    retryable_stage = None
    if recording.status == "failed" and running_stage is None and first_failed_stage:
        failed_idx = PROCESSING_STAGE_ORDER.index(first_failed_stage)  # type: ignore[arg-type]
        earlier_incomplete = any(
            (
                jobs_by_stage.get(prev) is None
                or jobs_by_stage[prev].status != "completed"
            )
            for prev in PROCESSING_STAGE_ORDER[:failed_idx]
        )
        if not earlier_incomplete:
            can_retry = True
            retryable_stage = first_failed_stage

    return RecordingStatusResponse(
        recording_id=recording.id,
        status=recording.status,  # type: ignore[arg-type]
        current_stage=current_stage,  # type: ignore[arg-type]
        progress_percent=progress_percent,
        completed_stages=completed_count,
        total_stages=total_stages,
        can_retry=can_retry,
        retryable_stage=retryable_stage,  # type: ignore[arg-type]
        error_message=recording.error_message,
        stages=stages,
        updated_at=recording.updated_at,
    )


def retry_recording(
    session: Session,
    *,
    recording_id: uuid.UUID,
    user_id: uuid.UUID,
    requested_stage: str | None = None,
) -> RetryRecordingResponse:
    """Safely reset only the failed processing stage while preserving prior stages and caches."""
    recording = _get_owned_recording(
        session, recording_id=recording_id, user_id=user_id, for_update=True
    )

    if recording.status != "failed":
        session.rollback()
        raise AppError(
            status_code=409,
            code="invalid_state_transition",
            message=(
                f"Cannot retry recording in '{recording.status}' status. "
                "Only failed recordings can be retried."
            ),
        )

    locked_jobs = list(
        session.execute(
            select(ProcessingJob)
            .where(ProcessingJob.recording_id == recording_id)
            .order_by(ProcessingJob.stage.asc())
            .with_for_update()
        )
        .scalars()
        .all()
    )
    jobs_by_stage = {job.stage: job for job in locked_jobs}

    if any(job.status == "running" for job in locked_jobs):
        session.rollback()
        raise AppError(
            status_code=409,
            code="retry_conflict",
            message="A processing stage is currently running and cannot be retried.",
        )

    ordered_failed = [
        jobs_by_stage[stage]
        for stage in PROCESSING_STAGE_ORDER
        if stage in jobs_by_stage and jobs_by_stage[stage].status == "failed"
    ]
    if not ordered_failed:
        session.rollback()
        raise AppError(
            status_code=409,
            code="no_failed_stage",
            message="No failed processing stage is available to retry.",
        )

    earliest_failed = ordered_failed[0]
    if requested_stage is not None:
        requested_job = jobs_by_stage.get(requested_stage)
        if requested_job is None:
            session.rollback()
            raise AppError(
                status_code=409,
                code="invalid_state_transition",
                message=f"Processing stage '{requested_stage}' has not started and cannot be retried.",
            )
        if requested_job.status == "completed":
            session.rollback()
            raise AppError(
                status_code=409,
                code="invalid_state_transition",
                message=f"Completed stage '{requested_stage}' cannot be retried.",
            )
        if requested_job.status != "failed":
            session.rollback()
            raise AppError(
                status_code=409,
                code="invalid_state_transition",
                message=(
                    f"Processing stage '{requested_stage}' is '{requested_job.status}' "
                    "and cannot be retried."
                ),
            )
        if requested_job.stage != earliest_failed.stage:
            session.rollback()
            raise AppError(
                status_code=409,
                code="invalid_state_transition",
                message=(
                    f"Cannot retry stage '{requested_stage}' before earlier failed "
                    f"stage '{earliest_failed.stage}' completes."
                ),
            )
        target_job = requested_job
    else:
        target_job = earliest_failed

    target_idx = PROCESSING_STAGE_ORDER.index(target_job.stage)  # type: ignore[arg-type]
    for prev_stage in PROCESSING_STAGE_ORDER[:target_idx]:
        prev_job = jobs_by_stage.get(prev_stage)
        if prev_job is None or prev_job.status != "completed":
            session.rollback()
            raise AppError(
                status_code=409,
                code="prerequisite_stage_incomplete",
                message=(
                    f"Cannot retry stage '{target_job.stage}' because prerequisite "
                    f"stage '{prev_stage}' is not completed."
                ),
            )

    assert_job_transition(target_job.status, "pending")
    assert_recording_transition(recording.status, "queued")

    # Preserve payload (e.g., sarvam_job_id, chunk_results, merged_result), idempotency_key,
    # prompt_version, model_name, max_attempts, and all earlier completed stages.
    target_job.status = "pending"
    target_job.attempts = 0
    target_job.locked_at = None
    target_job.locked_by = None
    target_job.next_retry_at = None
    target_job.completed_at = None
    target_job.error_message = None

    recording.status = "queued"
    recording.error_message = None

    session.commit()
    session.refresh(recording)
    session.refresh(target_job)

    logger.info(
        "Scheduled safe retry for failed processing stage",
        extra={
            "recording_id": str(recording.id),
            "job_id": str(target_job.id),
            "user_id": str(user_id),
            "retried_stage": target_job.stage,
        },
    )

    return RetryRecordingResponse(
        recording=RecordingResponse.model_validate(recording),
        job=ProcessingJobSummary.model_validate(target_job),
        retried_stage=target_job.stage,  # type: ignore[arg-type]
    )


def get_recording_transcript(
    session: Session,
    *,
    recording_id: uuid.UUID,
    user_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> TranscriptListResponse:
    """Return paginated authoritative transcript segments ordered by segment_index."""
    _get_owned_recording(session, recording_id=recording_id, user_id=user_id)

    total = int(
        session.execute(
            select(func.count())
            .select_from(TranscriptSegment)
            .where(TranscriptSegment.recording_id == recording_id)
        ).scalar_one()
    )
    rows = list(
        session.execute(
            select(TranscriptSegment)
            .where(TranscriptSegment.recording_id == recording_id)
            .order_by(TranscriptSegment.segment_index.asc(), TranscriptSegment.id.asc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return TranscriptListResponse(
        items=[TranscriptSegmentResponse.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_recording_knowledge(
    session: Session,
    *,
    recording_id: uuid.UUID,
    user_id: uuid.UUID,
) -> KnowledgeResponse:
    """Return recording overview, hierarchical topics, items, and resolved evidence.

    Executes a constant number of recording-scoped queries (no N+1) and enforces
    same-recording joins for every evidence link.
    """
    recording = _get_owned_recording(
        session, recording_id=recording_id, user_id=user_id
    )

    topic_rows = list(
        session.execute(
            select(Topic)
            .where(Topic.recording_id == recording_id)
            .order_by(Topic.order_index.asc(), Topic.created_at.asc(), Topic.id.asc())
        )
        .scalars()
        .all()
    )
    item_rows = list(
        session.execute(
            select(KnowledgeItem)
            .where(KnowledgeItem.recording_id == recording_id)
            .order_by(KnowledgeItem.created_at.asc(), KnowledgeItem.id.asc())
        )
        .scalars()
        .all()
    )
    evidence_rows = list(
        session.execute(
            select(EvidenceLink, TranscriptSegment)
            .join(
                TranscriptSegment,
                (TranscriptSegment.id == EvidenceLink.transcript_segment_id)
                & (TranscriptSegment.recording_id == recording_id),
            )
            .where(EvidenceLink.recording_id == recording_id)
            .order_by(TranscriptSegment.segment_index.asc(), EvidenceLink.id.asc())
        ).all()
    )

    topic_evidence: dict[uuid.UUID, list[EvidenceReferenceResponse]] = {}
    topic_seen_segments: dict[uuid.UUID, set[uuid.UUID]] = {}
    item_evidence: dict[uuid.UUID, list[EvidenceReferenceResponse]] = {}
    item_seen_segments: dict[uuid.UUID, set[uuid.UUID]] = {}
    total_evidence_links = 0

    for link, seg in evidence_rows:
        if link.recording_id != recording_id or seg.recording_id != recording_id:
            continue
        ref = EvidenceReferenceResponse(
            transcript_segment_id=seg.id,
            segment_index=seg.segment_index,
            start_ms=seg.start_ms,
            end_ms=seg.end_ms,
            speaker_label=seg.speaker_label,
            text=seg.text,
            language=seg.language,
        )
        if link.topic_id is not None:
            seen = topic_seen_segments.setdefault(link.topic_id, set())
            if seg.id not in seen:
                seen.add(seg.id)
                topic_evidence.setdefault(link.topic_id, []).append(ref)
                total_evidence_links += 1
        elif link.knowledge_item_id is not None:
            seen = item_seen_segments.setdefault(link.knowledge_item_id, set())
            if seg.id not in seen:
                seen.add(seg.id)
                item_evidence.setdefault(link.knowledge_item_id, []).append(ref)
                total_evidence_links += 1

    topic_nodes: dict[uuid.UUID, TopicNodeResponse] = {
        row.id: TopicNodeResponse(
            id=row.id,
            parent_topic_id=row.parent_topic_id,
            title=row.title,
            summary=row.summary,
            order_index=row.order_index,
            evidence=topic_evidence.get(row.id, []),
            knowledge_items=[],
            children=[],
        )
        for row in topic_rows
    }

    all_items: list[KnowledgeItemResponse] = []
    unassigned_items: list[KnowledgeItemResponse] = []
    type_counts: dict[str, int] = {
        "fact": 0,
        "decision": 0,
        "question": 0,
        "action_item": 0,
    }
    for row in item_rows:
        serialized = KnowledgeItemResponse(
            id=row.id,
            topic_id=row.topic_id,
            item_type=row.item_type,  # type: ignore[arg-type]
            content=row.content,
            confidence=float(row.confidence) if row.confidence is not None else None,
            evidence=item_evidence.get(row.id, []),
        )
        all_items.append(serialized)
        if row.item_type in type_counts:
            type_counts[row.item_type] += 1
        if row.topic_id is not None and row.topic_id in topic_nodes:
            topic_nodes[row.topic_id].knowledge_items.append(serialized)
        else:
            unassigned_items.append(serialized)

    # Assemble parent-child hierarchy safely (prevents cycles/orphans from breaking response).
    parent_map: dict[uuid.UUID, uuid.UUID | None] = {
        row.id: row.parent_topic_id for row in topic_rows
    }

    def _creates_cycle(node_id: uuid.UUID, parent_id: uuid.UUID) -> bool:
        visited = {node_id}
        cursor: uuid.UUID | None = parent_id
        while cursor is not None:
            if cursor in visited:
                return True
            visited.add(cursor)
            cursor = parent_map.get(cursor)
        return False

    root_topics: list[TopicNodeResponse] = []
    for row in topic_rows:
        node = topic_nodes[row.id]
        parent_id = row.parent_topic_id
        if (
            parent_id is not None
            and parent_id in topic_nodes
            and not _creates_cycle(row.id, parent_id)
        ):
            topic_nodes[parent_id].children.append(node)
        else:
            root_topics.append(node)

    return KnowledgeResponse(
        recording_id=recording.id,
        status=recording.status,  # type: ignore[arg-type]
        detected_language=recording.detected_language,
        overview=recording.overview,
        topics=root_topics,
        knowledge_items=all_items,
        unassigned_items=unassigned_items,
        counts=KnowledgeCountsResponse(
            topics=len(topic_rows),
            knowledge_items=len(all_items),
            fact=type_counts["fact"],
            decision=type_counts["decision"],
            question=type_counts["question"],
            action_item=type_counts["action_item"],
            evidence_links=total_evidence_links,
        ),
    )
