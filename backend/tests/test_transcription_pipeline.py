"""Tests for Storage streaming download, TranscriptionJobHandler, heartbeat, and worker."""

from __future__ import annotations

import threading
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest
from storage3.exceptions import StorageApiError

from app.core.config import Settings
from app.core.errors import AppError
from app.db.models import ProcessingJob, Recording
from app.services.sarvam_transcription import (
    ParsedTranscription,
    TranscriptionError,
    TranscriptSegmentData,
)
from app.services.storage import SupabaseStorageService
from app.services.transcription import TranscriptLeaseLostError
from app.worker.handlers import JobContext, JobExecutionResult, JobHandlerError
from app.worker.runner import LeaseHeartbeat, ProcessingWorker
from app.worker.transcription_handler import TranscriptionJobHandler


def _make_pair(
    *,
    payload: dict[str, object] | None = None,
    attempts: int = 1,
) -> tuple[Recording, ProcessingJob]:
    now = datetime.now(UTC)
    user_id = uuid.uuid4()
    rec_id = uuid.uuid4()
    rec = Recording(
        id=rec_id,
        user_id=user_id,
        title="Lecture",
        storage_path=f"{user_id}/{rec_id}/lecture.mp3",
        original_filename="lecture.mp3",
        mime_type="audio/mpeg",
        file_size_bytes=16,
        status="processing",
        created_at=now,
        updated_at=now,
    )
    job = ProcessingJob(
        id=uuid.uuid4(),
        recording_id=rec_id,
        stage="transcription",
        status="running",
        attempts=attempts,
        max_attempts=3,
        locked_by="worker-1",
        locked_at=now,
        idempotency_key=f"{rec_id}:transcription:1",
        payload=payload or {},
        created_at=now,
        updated_at=now,
    )
    return rec, job


def _make_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "sarvam_api_key": "sk_test_handler_secret_value",
        "sarvam_transcription_model": "saaras:v4",
        "sarvam_transcription_mode": "transcribe",
        "sarvam_timestamp_granularity": "segment",
    }
    base.update(overrides)
    return Settings(**base)


def test_storage_download_object_to_file_streams_and_cleans_up_on_error(
    tmp_path: Path,
) -> None:
    path = f"{uuid.uuid4()}/{uuid.uuid4()}/sample.mp3"
    bucket = MagicMock()
    bucket.create_signed_url.return_value = {
        "signed_url": "https://example.supabase.co/storage/v1/object/sign/recordings/sample.mp3?token=secretTok"
    }
    client = MagicMock()
    client.storage.from_.return_value = bucket
    service = SupabaseStorageService(client, bucket_name="recordings")

    dest = tmp_path / "out.mp3"
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(200, content=b"audio-bytes-1234")
        )
    ) as http_client:
        written = service.download_object_to_file(
            path, dest, max_bytes=1024, http_client=http_client
        )
    assert written == 16
    assert dest.read_bytes() == b"audio-bytes-1234"

    # Empty object -> rejected and removed
    empty_dest = tmp_path / "empty.mp3"
    with (
        httpx.Client(
            transport=httpx.MockTransport(lambda _req: httpx.Response(200, content=b""))
        ) as http_client,
        pytest.raises(AppError) as exc_info,
    ):
        service.download_object_to_file(
            path, empty_dest, max_bytes=1024, http_client=http_client
        )
    assert exc_info.value.code == "invalid_audio_file"
    assert not empty_dest.exists()

    # Oversized object -> rejected and removed
    big_dest = tmp_path / "big.mp3"
    with (
        httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(200, content=b"x" * 2048)
            )
        ) as http_client,
        pytest.raises(AppError) as exc_info,
    ):
        service.download_object_to_file(
            path, big_dest, max_bytes=1024, http_client=http_client
        )
    assert exc_info.value.code == "file_too_large"
    assert not big_dest.exists()

    # Missing object (404) -> 404 AppError without leaking URL/token
    bucket.create_signed_url.side_effect = StorageApiError(
        "Object not found", "not_found", 404
    )
    with pytest.raises(AppError) as exc_info:
        service.download_object_to_file(path, tmp_path / "missing.mp3", max_bytes=1024)
    assert exc_info.value.status_code == 404
    assert "secretTok" not in exc_info.value.message


def test_transcription_handler_full_flow_and_temp_file_cleanup() -> None:
    rec, job = _make_pair()
    created_temp_dirs: list[Path] = []

    class _TrackingTempDir:
        def __init__(self, prefix: str = "") -> None:
            import tempfile

            self._inner = tempfile.TemporaryDirectory(prefix=prefix)
            created_temp_dirs.append(Path(self._inner.name))

        def __enter__(self) -> str:
            return self._inner.__enter__()

        def __exit__(self, *args: object) -> None:
            self._inner.__exit__(*args)

    storage = MagicMock()

    def _fake_download(_path: str, dest: Path, **_kwargs: object) -> int:
        dest.write_bytes(b"0123456789abcdef")
        return 16

    storage.download_object_to_file.side_effect = _fake_download

    parsed = ParsedTranscription(
        sarvam_job_id="sarvam-job-1",
        model="saaras:v4",
        mode="transcribe",
        timestamp_granularity="segment",
        diarization_enabled=False,
        full_transcript="Hello दुनिया",
        segments=(
            TranscriptSegmentData(
                segment_index=0, start_ms=0, end_ms=2000, text="Hello दुनिया"
            ),
        ),
        request_id="req-1",
        detected_language="hi-IN",
        language_probability=0.95,
        audio_duration_seconds=2.0,
    )
    sarvam = MagicMock()
    sarvam.model = "saaras:v4"
    sarvam.mode = "transcribe"
    sarvam.timestamp_granularity = "segment"
    sarvam.diarization_enabled = False
    sarvam.create_batch_job.return_value = "sarvam-job-1"
    sarvam.upload_audio_file.return_value = "lecture.mp3"
    sarvam.poll_until_complete.return_value = SimpleNamespace(job_state="Completed")
    sarvam.download_and_parse_output.return_value = parsed

    patched_payloads: list[dict[str, object]] = []
    context = JobContext(
        worker_id="worker-1",
        job_id=job.id,
        recording_id=rec.id,
        attempt=1,
        stop_event=threading.Event(),
        _payload_patch_fn=lambda patch, _rm, _m: patched_payloads.append(patch) or True,
    )

    session = MagicMock()
    session.get.return_value = rec

    handler = TranscriptionJobHandler(
        settings=_make_settings(),
        storage_service=storage,
        sarvam_service=sarvam,
        session_factory=MagicMock(return_value=MagicMock()),
        temp_dir_factory=_TrackingTempDir,
    )

    with patch(
        "app.worker.transcription_handler.persist_transcription_result"
    ) as mock_p:
        result = handler(session, job, context)

    assert result == JobExecutionResult(
        mark_recording_completed=False, already_finalized=True
    )
    mock_p.assert_called_once()
    assert mock_p.call_args.kwargs["mark_recording_completed"] is False
    assert mock_p.call_args.kwargs["enqueue_next_stage"] == "chunking"
    assert patched_payloads[0]["sarvam_job_id"] == "sarvam-job-1"
    assert patched_payloads[0]["sarvam_job_state"] == "created"
    assert patched_payloads[1]["sarvam_job_state"] == "uploaded"
    assert patched_payloads[2]["sarvam_job_state"] == "started"
    # Temp directory must be completely removed after upload
    assert len(created_temp_dirs) == 1
    assert not created_temp_dirs[0].exists()


def test_transcription_handler_empty_transcript_completes_without_chunking() -> None:
    rec, job = _make_pair(
        payload={"sarvam_job_id": "sarvam-empty-1", "sarvam_job_state": "started"}
    )
    sarvam = MagicMock()
    sarvam.model = "saaras:v4"
    sarvam.get_job_status.return_value = SimpleNamespace(job_state="Completed")
    sarvam.download_and_parse_output.return_value = ParsedTranscription(
        sarvam_job_id="sarvam-empty-1",
        model="saaras:v4",
        mode="transcribe",
        timestamp_granularity="segment",
        diarization_enabled=False,
        full_transcript="",
        segments=(),
        empty_transcript=True,
    )
    context = JobContext(
        worker_id="worker-1",
        job_id=job.id,
        recording_id=rec.id,
        attempt=1,
        stop_event=threading.Event(),
    )
    session = MagicMock()
    session.get.return_value = rec
    handler = TranscriptionJobHandler(
        settings=_make_settings(),
        storage_service=MagicMock(),
        sarvam_service=sarvam,
        session_factory=MagicMock(return_value=MagicMock()),
    )

    with patch(
        "app.worker.transcription_handler.persist_transcription_result"
    ) as mock_p:
        result = handler(session, job, context)

    assert result == JobExecutionResult(
        mark_recording_completed=True, already_finalized=True
    )
    assert mock_p.call_args.kwargs["mark_recording_completed"] is True
    assert mock_p.call_args.kwargs["enqueue_next_stage"] is None


def test_transcription_handler_resumes_existing_sarvam_job_without_reupload() -> None:
    rec, job = _make_pair(
        payload={"sarvam_job_id": "sarvam-existing-9", "sarvam_job_state": "started"}
    )
    storage = MagicMock()
    sarvam = MagicMock()
    sarvam.model = "saaras:v4"
    sarvam.get_job_status.return_value = SimpleNamespace(job_state="Completed")
    sarvam.download_and_parse_output.return_value = ParsedTranscription(
        sarvam_job_id="sarvam-existing-9",
        model="saaras:v4",
        mode="transcribe",
        timestamp_granularity="segment",
        diarization_enabled=False,
        full_transcript="Resumed text",
        segments=(
            TranscriptSegmentData(
                segment_index=0, start_ms=0, end_ms=1000, text="Resumed text"
            ),
        ),
    )

    context = JobContext(
        worker_id="worker-1",
        job_id=job.id,
        recording_id=rec.id,
        attempt=2,
        stop_event=threading.Event(),
    )
    session = MagicMock()
    session.get.return_value = rec
    handler = TranscriptionJobHandler(
        settings=_make_settings(),
        storage_service=storage,
        sarvam_service=sarvam,
        session_factory=MagicMock(return_value=MagicMock()),
    )

    with patch(
        "app.worker.transcription_handler.persist_transcription_result"
    ) as mock_p:
        handler(session, job, context)

    mock_p.assert_called_once()
    storage.download_object_to_file.assert_not_called()
    sarvam.create_batch_job.assert_not_called()
    sarvam.upload_audio_file.assert_not_called()
    sarvam.start_batch_job.assert_not_called()


def test_transcription_handler_clears_stale_job_id_and_propagates_retry_after() -> None:
    rec, job = _make_pair(
        payload={"sarvam_job_id": "stale-404", "sarvam_job_state": "started"}
    )
    removed_keys_seen: list[tuple[str, ...]] = []
    sarvam = MagicMock()
    sarvam.model = "saaras:v4"
    sarvam.get_job_status.side_effect = TranscriptionError(
        "Rate limited",
        code="sarvam_rate_limited",
        retryable=True,
        retry_after_seconds=60,
        clear_remote_job=True,
    )

    context = JobContext(
        worker_id="worker-1",
        job_id=job.id,
        recording_id=rec.id,
        attempt=1,
        stop_event=threading.Event(),
        _payload_patch_fn=lambda _p, rm, _m: removed_keys_seen.append(rm) or True,
    )
    session = MagicMock()
    session.get.return_value = rec
    usage_session = MagicMock()
    handler = TranscriptionJobHandler(
        settings=_make_settings(),
        storage_service=MagicMock(),
        sarvam_service=sarvam,
        session_factory=MagicMock(return_value=usage_session),
    )

    with pytest.raises(JobHandlerError) as exc_info:
        handler(session, job, context)

    assert exc_info.value.retryable is True
    assert exc_info.value.retry_after_seconds == 60
    assert "sarvam_job_id" in removed_keys_seen[0]
    usage_session.commit.assert_called_once()


def test_transcription_handler_missing_key_fails_permanently_without_download() -> None:
    rec, job = _make_pair()
    storage = MagicMock()
    handler = TranscriptionJobHandler(
        settings=_make_settings(sarvam_api_key=None),
        storage_service=storage,
        sarvam_service=MagicMock(),
        session_factory=MagicMock(return_value=MagicMock()),
    )
    context = JobContext(
        worker_id="worker-1",
        job_id=job.id,
        recording_id=rec.id,
        attempt=1,
        stop_event=threading.Event(),
    )
    with pytest.raises(JobHandlerError) as exc_info:
        handler(MagicMock(), job, context)

    assert exc_info.value.retryable is False
    assert "SARVAM_API_KEY" in str(exc_info.value)
    storage.download_object_to_file.assert_not_called()


def test_lease_heartbeat_renews_and_flags_lost_ownership() -> None:
    lost_event = threading.Event()
    calls = 0

    def _fake_renew(*_args: object, **_kwargs: object) -> bool:
        nonlocal calls
        calls += 1
        return calls < 2

    hb = LeaseHeartbeat(
        session_factory=MagicMock(return_value=MagicMock()),
        job_id=uuid.uuid4(),
        worker_id="worker-hb",
        expected_attempt=1,
        interval_seconds=0.05,
        lease_lost_event=lost_event,
    )
    with patch("app.worker.runner.renew_job_lease", side_effect=_fake_renew):
        hb.start()
        assert lost_event.wait(timeout=1.5) is True
        hb.stop()
    assert calls == 2


def test_worker_aborts_on_lease_loss_and_skips_complete_on_already_finalized() -> None:
    _rec, job = _make_pair()
    session_factory = MagicMock(return_value=MagicMock())

    # Case 1: already_finalized=True skips redundant complete_job
    worker_done = ProcessingWorker(
        session_factory=session_factory,
        worker_id="worker-1",
        context_handlers={
            "transcription": lambda _s, _j, _c: JobExecutionResult(
                mark_recording_completed=True, already_finalized=True
            )
        },
        heartbeat_interval_seconds=5.0,
    )
    with (
        patch("app.worker.runner.recover_expired_leases") as mock_rec,
        patch("app.worker.runner.claim_next_job", return_value=job),
        patch("app.worker.runner.complete_job") as mock_complete,
    ):
        mock_rec.return_value = MagicMock(retried_job_ids=(), failed_job_ids=())
        step = worker_done.run_once()
    assert step.outcome == "completed"
    mock_complete.assert_not_called()

    # Case 2: TranscriptLeaseLostError returns lease_lost without failing/completing
    def _lost(_s: object, _j: object, _c: object) -> JobExecutionResult:
        time.sleep(0.01)
        raise TranscriptLeaseLostError("lost")

    worker_lost = ProcessingWorker(
        session_factory=session_factory,
        worker_id="worker-1",
        context_handlers={"transcription": _lost},
        heartbeat_interval_seconds=5.0,
    )
    with (
        patch("app.worker.runner.recover_expired_leases") as mock_rec,
        patch("app.worker.runner.claim_next_job", return_value=job),
        patch("app.worker.runner.complete_job") as mock_complete,
        patch("app.worker.runner.fail_job") as mock_fail,
    ):
        mock_rec.return_value = MagicMock(retried_job_ids=(), failed_job_ids=())
        step_lost = worker_lost.run_once()
    assert step_lost.outcome == "lease_lost"
    mock_complete.assert_not_called()
    mock_fail.assert_not_called()


def test_transcription_handler_cleans_temp_dir_on_upload_error_and_distinguishes_storage_errors() -> (
    None
):
    rec, job = _make_pair()
    created_dirs: list[Path] = []

    class _TrackingTempDir:
        def __init__(self, prefix: str = "") -> None:
            import tempfile

            self._inner = tempfile.TemporaryDirectory(prefix=prefix)
            created_dirs.append(Path(self._inner.name))

        def __enter__(self) -> str:
            return self._inner.__enter__()

        def __exit__(self, *args: object) -> None:
            self._inner.__exit__(*args)

    storage = MagicMock()
    storage.download_object_to_file.side_effect = lambda _p, dest, **_k: (
        dest.write_bytes(b"audio"),
        5,
    )[1]
    sarvam = MagicMock()
    sarvam.model = "saaras:v4"
    sarvam.mode = "transcribe"
    sarvam.timestamp_granularity = "segment"
    sarvam.diarization_enabled = False
    sarvam.create_batch_job.return_value = "sv-err-1"
    sarvam.upload_audio_file.side_effect = TranscriptionError(
        "upload network error", code="sarvam_upload_network_error", retryable=True
    )

    context = JobContext(
        worker_id="worker-1",
        job_id=job.id,
        recording_id=rec.id,
        attempt=1,
        stop_event=threading.Event(),
    )
    session = MagicMock()
    session.get.return_value = rec
    handler = TranscriptionJobHandler(
        settings=_make_settings(),
        storage_service=storage,
        sarvam_service=sarvam,
        session_factory=MagicMock(return_value=MagicMock()),
        temp_dir_factory=_TrackingTempDir,
    )
    with pytest.raises(JobHandlerError) as exc_info:
        handler(session, job, context)
    assert exc_info.value.retryable is True
    assert len(created_dirs) == 1
    assert not created_dirs[0].exists()

    # Transient Storage 503 -> retryable; missing Storage 404 -> permanent
    storage_503 = MagicMock()
    storage_503.download_object_to_file.side_effect = AppError(
        status_code=503, code="storage_unavailable", message="temp outage"
    )
    handler_503 = TranscriptionJobHandler(
        settings=_make_settings(),
        storage_service=storage_503,
        sarvam_service=sarvam,
        session_factory=MagicMock(return_value=MagicMock()),
    )
    with pytest.raises(JobHandlerError) as err_503:
        handler_503(session, job, context)
    assert err_503.value.retryable is True

    storage_404 = MagicMock()
    storage_404.download_object_to_file.side_effect = AppError(
        status_code=404, code="storage_object_not_found", message="missing object"
    )
    handler_404 = TranscriptionJobHandler(
        settings=_make_settings(),
        storage_service=storage_404,
        sarvam_service=sarvam,
        session_factory=MagicMock(return_value=MagicMock()),
    )
    with pytest.raises(JobHandlerError) as err_404:
        handler_404(session, job, context)
    assert err_404.value.retryable is False


def test_fail_job_respects_retry_after_seconds() -> None:
    from datetime import timedelta

    from app.services.job_queue import fail_job

    rec, job = _make_pair(attempts=1)
    now = datetime(2026, 12, 27, 8, 0, tzinfo=UTC)
    session = MagicMock()
    found = MagicMock()
    found.scalar_one_or_none.return_value = job
    session.execute.return_value = found
    session.get.return_value = rec

    updated = fail_job(
        session,
        job_id=job.id,
        worker_id="worker-1",
        error_message="429 rate limited",
        retryable=True,
        retry_after_seconds=120,
        expected_attempt=1,
        retry_base_delay_seconds=30,
        retry_max_delay_seconds=900,
        now=now,
    )
    assert updated is job
    assert job.status == "pending"
    assert job.next_retry_at == now + timedelta(seconds=120)
