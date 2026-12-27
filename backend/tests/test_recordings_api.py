"""Tests for recording management APIs, auth enforcement, and upload handshake."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from supabase_auth.errors import AuthApiError, AuthRetryableError

from app.api.auth import AuthenticatedUser, get_current_user
from app.api.dependencies import provide_db_session, provide_supabase_client
from app.core.config import Settings
from app.core.errors import AppError
from app.db.models import ProcessingJob, Recording
from app.main import create_app
from app.services.storage import SignedUploadDetails, StorageObjectInfo


def _make_recording(
    *,
    user_id: uuid.UUID,
    recording_id: uuid.UUID | None = None,
    status: str = "uploading",
    mime_type: str = "audio/mpeg",
    file_size_bytes: int = 2048,
    filename: str = "lecture.mp3",
) -> Recording:
    rec_id = recording_id or uuid.uuid4()
    now = datetime.now(UTC)
    return Recording(
        id=rec_id,
        user_id=user_id,
        title="Lecture 1",
        storage_path=f"{user_id}/{rec_id}/{filename}",
        original_filename=filename,
        mime_type=mime_type,
        file_size_bytes=file_size_bytes,
        status=status,
        created_at=now,
        updated_at=now,
    )


def _make_job(*, recording_id: uuid.UUID, status: str = "pending") -> ProcessingJob:
    now = datetime.now(UTC)
    return ProcessingJob(
        id=uuid.uuid4(),
        recording_id=recording_id,
        stage="transcription",
        status=status,
        attempts=0,
        max_attempts=3,
        idempotency_key=f"{recording_id}:transcription:1",
        created_at=now,
        updated_at=now,
    )


def _test_settings() -> Settings:
    return Settings(
        _env_file=None,
        ENVIRONMENT="test",
        SUPABASE_URL="https://example.supabase.co",
        SUPABASE_SECRET_KEY="sb_secret_test_only_key",
        MAX_UPLOAD_SIZE_MB=50,
    )


def _make_fake_session_for_recording(
    recording: Recording | None, job: ProcessingJob | None = None
) -> MagicMock:
    session = MagicMock()

    def _add(obj: object) -> None:
        if isinstance(obj, Recording):
            now = datetime.now(UTC)
            if obj.created_at is None:
                obj.created_at = now
            if obj.updated_at is None:
                obj.updated_at = now

    session.add.side_effect = _add
    session.get.side_effect = lambda model, pk: (
        recording
        if model is Recording and recording is not None and recording.id == pk
        else job
        if model is ProcessingJob and job is not None and job.id == pk
        else None
    )
    return session


def test_recordings_require_bearer_auth(clean_env: pytest.MonkeyPatch) -> None:
    app = create_app(_test_settings())
    client = TestClient(app)

    response = client.get("/api/v1/recordings")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_auth_rejects_invalid_jwt_and_handles_auth_outage(
    clean_env: pytest.MonkeyPatch,
) -> None:
    app = create_app(_test_settings())
    mock_supabase = MagicMock()
    mock_supabase.auth.get_user.side_effect = AuthApiError("invalid jwt", 401, None)
    app.dependency_overrides[provide_supabase_client] = lambda: mock_supabase
    app.dependency_overrides[provide_db_session] = lambda: MagicMock()

    client = TestClient(app)
    res = client.get(
        "/api/v1/recordings", headers={"Authorization": "Bearer bad-token-value"}
    )
    assert res.status_code == 401
    assert "bad-token-value" not in res.text

    mock_supabase.auth.get_user.side_effect = AuthRetryableError("upstream down", 503)
    res2 = client.get(
        "/api/v1/recordings", headers={"Authorization": "Bearer valid-shape-token"}
    )
    assert res2.status_code == 503
    assert res2.json()["error"]["code"] == "service_unavailable"


def test_create_recording_success_and_no_secret_leak(
    clean_env: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    user_id = uuid.uuid4()
    app = create_app(_test_settings())
    session = _make_fake_session_for_recording(None)

    mock_storage = MagicMock()
    mock_storage.bucket_name = "recordings"
    mock_storage.create_signed_upload_url.side_effect = lambda path: (
        SignedUploadDetails(
            upload_url=f"https://example.supabase.co/storage/v1/object/upload/sign/recordings/{path}?token=secretUploadTok",
            token="secretUploadTok",
            path=path,
        )
    )

    from app.api.routes.recordings import _build_storage_service

    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(id=user_id)
    app.dependency_overrides[provide_db_session] = lambda: session
    app.dependency_overrides[_build_storage_service] = lambda: mock_storage

    client = TestClient(app)
    with caplog.at_level(logging.INFO):
        res = client.post(
            "/api/v1/recordings",
            json={
                "title": "System Design Lecture",
                "original_filename": "../secret/lecture 1.mp3",
                "mime_type": "audio/mpeg",
                "file_size_bytes": 1024,
            },
        )

    assert res.status_code == 201
    body = res.json()
    rec = body["recording"]
    upload = body["upload"]

    assert rec["status"] == "uploading"
    assert rec["original_filename"] == "lecture_1.mp3"
    assert rec["storage_path"].startswith(f"{user_id}/{rec['id']}/lecture_1.mp3")
    assert upload["bucket"] == "recordings"
    assert upload["path"] == rec["storage_path"]
    assert upload["token"] == "secretUploadTok"
    assert "sb_secret_test_only_key" not in res.text
    assert "secretUploadTok" not in caplog.text
    session.commit.assert_called_once()


def test_create_recording_validation_and_compensating_delete(
    clean_env: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    app = create_app(_test_settings())
    session = MagicMock()
    added: list[Recording] = []

    def _add(obj: object) -> None:
        if isinstance(obj, Recording):
            now = datetime.now(UTC)
            obj.created_at = now
            obj.updated_at = now
            added.append(obj)

    session.add.side_effect = _add
    session.get.side_effect = lambda _m, pk: next(
        (r for r in added if r.id == pk), None
    )

    mock_storage = MagicMock()
    mock_storage.bucket_name = "recordings"
    mock_storage.create_signed_upload_url.side_effect = AppError(
        status_code=503,
        code="storage_unavailable",
        message="Could not generate upload URL.",
    )

    from app.api.routes.recordings import _build_storage_service

    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(id=user_id)
    app.dependency_overrides[provide_db_session] = lambda: session
    app.dependency_overrides[_build_storage_service] = lambda: mock_storage

    client = TestClient(app)

    # Oversized file rejected before DB insert
    res_large = client.post(
        "/api/v1/recordings",
        json={
            "title": "Huge File",
            "original_filename": "huge.mp3",
            "mime_type": "audio/mpeg",
            "file_size_bytes": 60 * 1024 * 1024,
        },
    )
    assert res_large.status_code == 400
    assert res_large.json()["error"]["code"] == "file_too_large"
    assert not added

    # Storage failure triggers compensating DB delete
    res_fail = client.post(
        "/api/v1/recordings",
        json={
            "title": "Valid File",
            "original_filename": "valid.mp3",
            "mime_type": "audio/mpeg",
            "file_size_bytes": 1024,
        },
    )
    assert res_fail.status_code == 503
    assert len(added) == 1
    session.delete.assert_called_once_with(added[0])
    assert session.commit.call_count == 2


def test_list_get_and_cross_user_isolation(clean_env: pytest.MonkeyPatch) -> None:
    user_id = uuid.uuid4()
    rec = _make_recording(user_id=user_id)

    session = MagicMock()
    count_result = MagicMock()
    count_result.scalar_one.return_value = 1
    list_result = MagicMock()
    list_result.scalars.return_value.all.return_value = [rec]
    not_found_result = MagicMock()
    not_found_result.scalar_one_or_none.return_value = None
    found_result = MagicMock()
    found_result.scalar_one_or_none.return_value = rec

    app = create_app(_test_settings())
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(id=user_id)
    app.dependency_overrides[provide_db_session] = lambda: session
    client = TestClient(app)

    session.execute.side_effect = [count_result, list_result]
    res_list = client.get("/api/v1/recordings?limit=10&offset=0")
    assert res_list.status_code == 200
    data = res_list.json()
    assert data["total"] == 1
    assert data["limit"] == 10
    assert data["offset"] == 0
    assert data["items"][0]["id"] == str(rec.id)

    session.execute.side_effect = [found_result]
    res_get = client.get(f"/api/v1/recordings/{rec.id}")
    assert res_get.status_code == 200
    assert res_get.json()["id"] == str(rec.id)

    # Another user's recording or nonexistent ID returns 404
    session.execute.side_effect = [not_found_result]
    res_missing = client.get(f"/api/v1/recordings/{uuid.uuid4()}")
    assert res_missing.status_code == 404
    assert res_missing.json()["error"]["code"] == "recording_not_found"


def test_delete_recording_succeeds_even_if_storage_cleanup_fails(
    clean_env: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    user_id = uuid.uuid4()
    rec = _make_recording(user_id=user_id)
    session = MagicMock()
    found = MagicMock()
    found.scalar_one_or_none.return_value = rec
    session.execute.return_value = found

    mock_storage = MagicMock()
    mock_storage.remove_object.side_effect = AppError(
        status_code=503,
        code="storage_unavailable",
        message="Storage temporarily unavailable.",
    )

    from app.api.routes.recordings import _build_storage_service

    app = create_app(_test_settings())
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(id=user_id)
    app.dependency_overrides[provide_db_session] = lambda: session
    app.dependency_overrides[_build_storage_service] = lambda: mock_storage
    client = TestClient(app)

    with caplog.at_level(logging.WARNING):
        res = client.delete(f"/api/v1/recordings/{rec.id}")

    assert res.status_code == 204
    session.delete.assert_called_once_with(rec)
    session.commit.assert_called_once()
    mock_storage.remove_object.assert_called_once_with(rec.storage_path)
    assert "Orphaned Storage object" in caplog.text


def test_complete_upload_happy_path_and_idempotency(
    clean_env: pytest.MonkeyPatch, monkeypatch: pytest.MonkeyPatch
) -> None:
    user_id = uuid.uuid4()
    rec = _make_recording(user_id=user_id, status="uploading", file_size_bytes=1024)
    job = _make_job(recording_id=rec.id)

    session = MagicMock()
    r1 = MagicMock()
    r1.scalar_one_or_none.return_value = rec
    r2 = MagicMock()
    r2.scalar_one_or_none.return_value = rec
    session.execute.side_effect = [r1, r2]

    mock_storage = MagicMock()
    mock_storage.get_object_info.return_value = StorageObjectInfo(
        size_bytes=2048, content_type="audio/mpeg"
    )

    monkeypatch.setattr(
        "app.services.recordings.enqueue_job",
        lambda *_args, **_kwargs: (job, True),
    )

    from app.api.routes.recordings import _build_storage_service

    app = create_app(_test_settings())
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(id=user_id)
    app.dependency_overrides[provide_db_session] = lambda: session
    app.dependency_overrides[_build_storage_service] = lambda: mock_storage
    client = TestClient(app)

    res = client.post(f"/api/v1/recordings/{rec.id}/complete-upload")
    assert res.status_code == 200
    body = res.json()
    assert body["already_completed"] is False
    assert body["recording"]["status"] == "queued"
    assert body["recording"]["file_size_bytes"] == 2048
    assert body["job"]["stage"] == "transcription"
    assert body["job"]["status"] == "pending"
    session.commit.assert_called_once()

    # Duplicate completion returns existing state without calling Storage again
    mock_storage.get_object_info.reset_mock()
    r_rec = MagicMock()
    r_rec.scalar_one_or_none.return_value = rec
    r_job = MagicMock()
    r_job.scalar_one_or_none.return_value = job
    session.execute.side_effect = [r_rec, r_job]

    res2 = client.post(f"/api/v1/recordings/{rec.id}/complete-upload")
    assert res2.status_code == 200
    body2 = res2.json()
    assert body2["already_completed"] is True
    assert body2["job"]["id"] == str(job.id)
    mock_storage.get_object_info.assert_not_called()


def test_complete_upload_rejects_missing_and_invalid_storage_objects(
    clean_env: pytest.MonkeyPatch,
) -> None:
    user_id = uuid.uuid4()
    rec = _make_recording(user_id=user_id, status="uploading", mime_type="audio/mpeg")
    session = MagicMock()

    mock_storage = MagicMock()
    from app.api.routes.recordings import _build_storage_service

    app = create_app(_test_settings())
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(id=user_id)
    app.dependency_overrides[provide_db_session] = lambda: session
    app.dependency_overrides[_build_storage_service] = lambda: mock_storage
    client = TestClient(app)

    def _prime() -> None:
        res_mock = MagicMock()
        res_mock.scalar_one_or_none.return_value = rec
        session.execute.side_effect = [res_mock]

    # Missing object
    _prime()
    mock_storage.get_object_info.return_value = None
    assert (
        client.post(f"/api/v1/recordings/{rec.id}/complete-upload").status_code == 404
    )
    assert rec.status == "uploading"

    # Zero-byte object
    _prime()
    mock_storage.get_object_info.return_value = StorageObjectInfo(
        size_bytes=0, content_type="audio/mpeg"
    )
    res_zero = client.post(f"/api/v1/recordings/{rec.id}/complete-upload")
    assert res_zero.status_code == 400
    assert res_zero.json()["error"]["code"] == "invalid_audio_file"

    # Oversized object
    _prime()
    mock_storage.get_object_info.return_value = StorageObjectInfo(
        size_bytes=55 * 1024 * 1024, content_type="audio/mpeg"
    )
    res_big = client.post(f"/api/v1/recordings/{rec.id}/complete-upload")
    assert res_big.status_code == 400
    assert res_big.json()["error"]["code"] == "file_too_large"

    # Disallowed content type
    _prime()
    mock_storage.get_object_info.return_value = StorageObjectInfo(
        size_bytes=1024, content_type="application/octet-stream"
    )
    res_type = client.post(f"/api/v1/recordings/{rec.id}/complete-upload")
    assert res_type.status_code == 400
    assert res_type.json()["error"]["code"] == "unsupported_audio_format"

    # Cross-family MIME mismatch (WAV uploaded for MP3 recording)
    _prime()
    mock_storage.get_object_info.return_value = StorageObjectInfo(
        size_bytes=1024, content_type="audio/wav"
    )
    res_mismatch = client.post(f"/api/v1/recordings/{rec.id}/complete-upload")
    assert res_mismatch.status_code == 400
    assert res_mismatch.json()["error"]["code"] == "mime_type_mismatch"

    # Invalid transition from failed
    rec.status = "failed"
    _prime()
    res_failed = client.post(f"/api/v1/recordings/{rec.id}/complete-upload")
    assert res_failed.status_code == 409
    assert res_failed.json()["error"]["code"] == "invalid_state_transition"


def test_get_current_user_accepts_valid_token(clean_env: pytest.MonkeyPatch) -> None:
    user_id = uuid.uuid4()
    app = create_app(_test_settings())
    mock_supabase = MagicMock()
    mock_supabase.auth.get_user.return_value = SimpleNamespace(
        user=SimpleNamespace(
            id=str(user_id), email="alice@example.com", role="authenticated"
        )
    )
    session = MagicMock()
    count_res = MagicMock()
    count_res.scalar_one.return_value = 0
    list_res = MagicMock()
    list_res.scalars.return_value.all.return_value = []
    session.execute.side_effect = [count_res, list_res]

    app.dependency_overrides[provide_supabase_client] = lambda: mock_supabase
    app.dependency_overrides[provide_db_session] = lambda: session
    client = TestClient(app)

    res = client.get(
        "/api/v1/recordings", headers={"Authorization": "Bearer real-looking-jwt"}
    )
    assert res.status_code == 200
    assert res.json() == {"items": [], "total": 0, "limit": 50, "offset": 0}
    mock_supabase.auth.get_user.assert_called_once_with(jwt="real-looking-jwt")
