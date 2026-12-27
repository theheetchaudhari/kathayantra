"""Phase 5 Sarvam Saaras V4 Batch transcription job handler."""

from __future__ import annotations

import logging
import tempfile
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.core.lifecycle import normalize_mime_type, validate_storage_path
from app.core.logging import redact_secrets
from app.db.models import ProcessingJob, Recording
from app.services.sarvam_transcription import (
    SarvamTranscriptionService,
    TranscriptionError,
)
from app.services.storage import SupabaseStorageService
from app.services.transcription import (
    TranscriptLeaseLostError,
    persist_transcription_result,
    record_api_usage_log,
)
from app.worker.handlers import (
    JobContext,
    JobExecutionResult,
    JobHandlerError,
    LeaseLostError,
)

logger = logging.getLogger(__name__)


def _sanitize_exc_message(exc: Exception, secrets: tuple[str, ...]) -> str:
    return redact_secrets(str(exc), secrets)


def _is_retryable_storage_error(exc: AppError) -> bool:
    return exc.status_code >= 500 or exc.status_code == 429


class TranscriptionJobHandler:
    """Executes the full Sarvam Saaras V4 Batch transcription pipeline for a job.

    Handles:
    - Safe resume/recovery when `sarvam_job_id` is already persisted in `job.payload`.
    - Private Supabase Storage streaming download into an auto-cleaned temp directory.
    - Sarvam Batch API workflow: create job -> persist ID -> upload -> start -> poll
      -> download -> validate.
    - Lease-fenced, atomic transcript persistence with `api_usage_logs` tracking.
    """

    def __init__(
        self,
        *,
        settings: Settings,
        storage_service: SupabaseStorageService,
        sarvam_service: SarvamTranscriptionService,
        session_factory: sessionmaker[Session],
        temp_dir_factory: Callable[..., Any] = tempfile.TemporaryDirectory,
    ) -> None:
        self._settings = settings
        self._storage = storage_service
        self._sarvam = sarvam_service
        self._session_factory = session_factory
        self._temp_dir_factory = temp_dir_factory
        self._secrets = tuple(settings.secret_values())

    def _log_usage_error(
        self,
        *,
        recording_id: uuid.UUID,
        job_id: uuid.UUID,
    ) -> None:
        session = self._session_factory()
        try:
            record_api_usage_log(
                session,
                recording_id=recording_id,
                job_id=job_id,
                model=self._sarvam.model,
                operation="batch_transcription",
                status="error",
            )
        finally:
            session.close()

    def _download_and_verify_audio(
        self,
        *,
        storage_path: str,
        filename: str,
        expected_size_bytes: int | None,
        temp_dir: Path,
        context: JobContext,
    ) -> Path:
        context.assert_lease_held()
        safe_name = Path(filename).name or "audio.bin"
        destination = temp_dir / safe_name

        try:
            written = self._storage.download_object_to_file(
                storage_path,
                destination,
                max_bytes=self._settings.max_upload_size_bytes,
                timeout_seconds=self._settings.sarvam_storage_download_timeout_seconds,
            )
        except AppError as exc:
            raise JobHandlerError(
                _sanitize_exc_message(exc, self._secrets),
                retryable=_is_retryable_storage_error(exc),
            ) from None

        if not destination.is_file() or written <= 0:
            raise JobHandlerError(
                "Downloaded audio file is missing or empty.",
                retryable=False,
            )
        if (
            expected_size_bytes is not None
            and expected_size_bytes > 0
            and written != expected_size_bytes
        ):
            logger.warning(
                "Downloaded audio size differs from recording metadata",
                extra={
                    "recording_id": str(context.recording_id),
                    "expected_size_bytes": expected_size_bytes,
                    "downloaded_size_bytes": written,
                },
            )
        return destination

    def _upload_and_start_remote_job(
        self,
        *,
        sarvam_job_id: str,
        storage_path: str,
        original_filename: str,
        mime_type: str,
        expected_size_bytes: int | None,
        need_upload: bool,
        context: JobContext,
    ) -> None:
        if need_upload:
            with self._temp_dir_factory(prefix="kathayantra_audio_") as temp_dir_str:
                temp_dir = Path(temp_dir_str)
                local_audio = self._download_and_verify_audio(
                    storage_path=storage_path,
                    filename=original_filename,
                    expected_size_bytes=expected_size_bytes,
                    temp_dir=temp_dir,
                    context=context,
                )
                context.assert_lease_held()
                uploaded_filename = self._sarvam.upload_audio_file(
                    job_id=sarvam_job_id,
                    file_path=local_audio,
                    mime_type=mime_type,
                )
                context.persist_payload_patch(
                    {
                        "sarvam_job_id": sarvam_job_id,
                        "sarvam_job_state": "uploaded",
                        "sarvam_uploaded_filename": uploaded_filename,
                    },
                    model_name=self._sarvam.model,
                )
            # Temporary audio directory and file are deleted here before starting/polling.

        context.assert_lease_held()
        self._sarvam.start_batch_job(sarvam_job_id)
        context.persist_payload_patch(
            {
                "sarvam_job_id": sarvam_job_id,
                "sarvam_job_state": "started",
            },
            model_name=self._sarvam.model,
        )

    def __call__(
        self,
        session: Session,
        job: ProcessingJob,
        context: JobContext,
    ) -> JobExecutionResult:
        # 1. Fail fast if SARVAM_API_KEY is missing (before any Storage download).
        try:
            self._settings.require_sarvam_api_key()
        except ValueError as exc:
            raise JobHandlerError(
                _sanitize_exc_message(exc, self._secrets),
                retryable=False,
            ) from None

        # 2. Load and validate recording metadata; release read transaction before HTTP I/O.
        recording = session.get(Recording, job.recording_id)
        if recording is None:
            raise JobHandlerError(
                "Recording no longer exists.",
                retryable=False,
            )

        storage_path = recording.storage_path
        original_filename = recording.original_filename
        mime_type = normalize_mime_type(recording.mime_type)
        expected_size_bytes = recording.file_size_bytes
        existing_payload = dict(job.payload or {})
        try:
            validate_storage_path(
                storage_path,
                expected_user_id=recording.user_id,
                expected_recording_id=recording.id,
            )
        except AppError as exc:
            raise JobHandlerError(
                _sanitize_exc_message(exc, self._secrets),
                retryable=False,
            ) from None

        session.rollback()

        sarvam_job_id_raw = existing_payload.get("sarvam_job_id")
        sarvam_job_id = (
            sarvam_job_id_raw.strip()
            if isinstance(sarvam_job_id_raw, str) and sarvam_job_id_raw.strip()
            else None
        )
        sarvam_job_state = str(existing_payload.get("sarvam_job_state") or "").lower()
        provider_attempted = False

        try:
            status_response: Any = None
            if sarvam_job_id is not None:
                # Resume existing Sarvam job to avoid submitting duplicate paid jobs.
                provider_attempted = True
                context.assert_lease_held()
                logger.info(
                    "Resuming existing Sarvam batch job",
                    extra={
                        "worker_id": context.worker_id,
                        "job_id": str(job.id),
                        "recording_id": str(job.recording_id),
                        "sarvam_job_id": sarvam_job_id,
                        "recorded_state": sarvam_job_state or "unknown",
                    },
                )
                status_response = self._sarvam.get_job_status(sarvam_job_id)
                remote_state = str(
                    getattr(status_response, "job_state", "") or ""
                ).lower()

                if remote_state == "completed":
                    pass
                elif remote_state == "failed":
                    self._sarvam.raise_for_failed_status(status_response)
                elif remote_state == "running":
                    status_response = self._sarvam.poll_until_complete(
                        sarvam_job_id,
                        on_tick=context.assert_lease_held,
                        stop_event=context.stop_event,
                    )
                else:
                    # Accepted / Pending: upload if not yet uploaded, then start and poll.
                    need_upload = sarvam_job_state not in {"uploaded", "started"}
                    self._upload_and_start_remote_job(
                        sarvam_job_id=sarvam_job_id,
                        storage_path=storage_path,
                        original_filename=original_filename,
                        mime_type=mime_type,
                        expected_size_bytes=expected_size_bytes,
                        need_upload=need_upload,
                        context=context,
                    )
                    status_response = self._sarvam.poll_until_complete(
                        sarvam_job_id,
                        on_tick=context.assert_lease_held,
                        stop_event=context.stop_event,
                    )
            else:
                # Fresh submission: create job -> persist ID -> upload -> start -> poll.
                provider_attempted = True
                context.assert_lease_held()
                sarvam_job_id = self._sarvam.create_batch_job(mime_type=mime_type)
                context.persist_payload_patch(
                    {
                        "sarvam_job_id": sarvam_job_id,
                        "sarvam_job_state": "created",
                    },
                    model_name=self._sarvam.model,
                )
                logger.info(
                    "Created Sarvam batch transcription job",
                    extra={
                        "worker_id": context.worker_id,
                        "job_id": str(job.id),
                        "recording_id": str(job.recording_id),
                        "sarvam_job_id": sarvam_job_id,
                        "model": self._sarvam.model,
                        "mode": self._sarvam.mode,
                        "timestamp_granularity": self._sarvam.timestamp_granularity,
                        "diarization_enabled": self._sarvam.diarization_enabled,
                    },
                )
                self._upload_and_start_remote_job(
                    sarvam_job_id=sarvam_job_id,
                    storage_path=storage_path,
                    original_filename=original_filename,
                    mime_type=mime_type,
                    expected_size_bytes=expected_size_bytes,
                    need_upload=True,
                    context=context,
                )
                status_response = self._sarvam.poll_until_complete(
                    sarvam_job_id,
                    on_tick=context.assert_lease_held,
                    stop_event=context.stop_event,
                )

            assert sarvam_job_id is not None
            context.assert_lease_held()
            parsed = self._sarvam.download_and_parse_output(
                job_id=sarvam_job_id,
                status_response=status_response,
            )

            # Final fencing check before atomic DB commit.
            context.assert_lease_held()
            should_enqueue_chunking = (
                bool(parsed.segments) and not parsed.empty_transcript
            )
            mark_completed = not should_enqueue_chunking
            persist_transcription_result(
                session,
                job_id=job.id,
                worker_id=context.worker_id,
                expected_attempt=context.attempt,
                recording_id=job.recording_id,
                parsed=parsed,
                mark_recording_completed=mark_completed,
                enqueue_next_stage="chunking" if should_enqueue_chunking else None,
                next_stage_max_attempts=self._settings.worker_max_attempts,
            )
            logger.info(
                "Persisted transcript and completed transcription job",
                extra={
                    "worker_id": context.worker_id,
                    "job_id": str(job.id),
                    "recording_id": str(job.recording_id),
                    "sarvam_job_id": sarvam_job_id,
                    "request_id_provider": parsed.request_id,
                    "detected_language": parsed.detected_language,
                    "language_probability": parsed.language_probability,
                    "segment_count": len(parsed.segments),
                    "empty_transcript": parsed.empty_transcript,
                    "next_stage": "chunking" if should_enqueue_chunking else None,
                },
            )
            return JobExecutionResult(
                mark_recording_completed=mark_completed,
                already_finalized=True,
            )
        except LeaseLostError, TranscriptLeaseLostError:
            raise LeaseLostError(
                "Worker lease was lost during transcription."
            ) from None
        except TranscriptionError as exc:
            if exc.clear_remote_job:
                try:
                    context.persist_payload_patch(
                        {},
                        remove_keys=(
                            "sarvam_job_id",
                            "sarvam_job_state",
                            "sarvam_uploaded_filename",
                        ),
                    )
                except LeaseLostError:
                    raise
                except Exception:  # noqa: BLE001 - best-effort cleanup
                    logger.warning(
                        "Failed to clear stale sarvam_job_id from job payload",
                        extra={"job_id": str(job.id)},
                    )
            if provider_attempted and exc.code != "worker_shutdown":
                self._log_usage_error(recording_id=job.recording_id, job_id=job.id)
            raise JobHandlerError(
                _sanitize_exc_message(exc, self._secrets),
                retryable=exc.retryable,
                retry_after_seconds=exc.retry_after_seconds,
            ) from None
