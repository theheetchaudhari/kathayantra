"""Comprehensive unit and API tests for Phase 7 read, audio-url, status, and retry endpoints."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.auth import AuthenticatedUser, get_current_user
from app.api.dependencies import provide_db_session, provide_supabase_client
from app.core.config import Settings
from app.db.models import (
    EvidenceLink,
    KnowledgeItem,
    ProcessingJob,
    Recording,
    Topic,
    TranscriptSegment,
)
from app.main import create_app
from app.services.storage import SignedDownloadDetails, SupabaseStorageService


def _test_settings() -> Settings:
    return Settings(
        _env_file=None,
        ENVIRONMENT="test",
        SUPABASE_URL="https://example.supabase.co",
        SUPABASE_SECRET_KEY="sb_secret_test_only_key",
        SIGNED_AUDIO_URL_EXPIRES_SECONDS=240,
    )


def _make_recording(
    *,
    user_id: uuid.UUID,
    status: str = "completed",
    overview: str | None = "Session overview",
    detected_language: str | None = "hi-IN",
    error_message: str | None = None,
) -> Recording:
    rec_id = uuid.uuid4()
    now = datetime.now(UTC)
    return Recording(
        id=rec_id,
        user_id=user_id,
        title="Phase 7 Recording",
        overview=overview,
        storage_path=f"{user_id}/{rec_id}/sample.mp3",
        original_filename="sample.mp3",
        mime_type="audio/mpeg",
        file_size_bytes=4096,
        duration_seconds=120,
        detected_language=detected_language,
        status=status,
        error_message=error_message,
        created_at=now,
        updated_at=now,
    )


def _make_job(
    *,
    recording_id: uuid.UUID,
    stage: str,
    status: str,
    attempts: int = 1,
    max_attempts: int = 3,
    payload: dict | None = None,
    locked_by: str | None = None,
    error_message: str | None = None,
    prompt_version: str | None = None,
    model_name: str | None = None,
) -> ProcessingJob:
    now = datetime.now(UTC)
    return ProcessingJob(
        id=uuid.uuid4(),
        recording_id=recording_id,
        stage=stage,
        status=status,
        attempts=attempts,
        max_attempts=max_attempts,
        locked_at=now if locked_by else None,
        locked_by=locked_by,
        next_retry_at=now + timedelta(seconds=30)
        if status == "pending" and attempts > 0
        else None,
        idempotency_key=f"{recording_id}:{stage}:1",
        prompt_version=prompt_version,
        model_name=model_name,
        payload=payload,
        error_message=error_message,
        started_at=now if status != "pending" else None,
        completed_at=now if status in {"completed", "failed"} else None,
        created_at=now,
        updated_at=now,
    )


def _make_exec_result(scalar=None, scalars_list=None, all_rows=None) -> MagicMock:
    result = MagicMock()
    result.scalar_one_or_none.return_value = scalar
    result.scalar_one.return_value = scalar
    scalars_mock = MagicMock()
    scalars_mock.all.return_value = scalars_list if scalars_list is not None else []
    result.scalars.return_value = scalars_mock
    result.all.return_value = all_rows if all_rows is not None else []
    return result


def _create_client(
    *,
    user_id: uuid.UUID,
    session: MagicMock,
    supabase_client: MagicMock | None = None,
) -> TestClient:
    app = create_app(_test_settings())
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=user_id, email="user@example.com", role="authenticated"
    )
    app.dependency_overrides[provide_db_session] = lambda: session
    app.dependency_overrides[provide_supabase_client] = lambda: (
        supabase_client or MagicMock()
    )
    return TestClient(app)


@pytest.mark.parametrize(
    ("method", "path_template"),
    [
        ("GET", "/api/v1/recordings/{id}/audio-url"),
        ("GET", "/api/v1/recordings/{id}/status"),
        ("POST", "/api/v1/recordings/{id}/retry"),
        ("GET", "/api/v1/recordings/{id}/transcript"),
        ("GET", "/api/v1/recordings/{id}/knowledge"),
    ],
)
def test_phase7_endpoints_require_auth(method: str, path_template: str) -> None:
    app = create_app(_test_settings())
    client = TestClient(app)
    path = path_template.format(id=uuid.uuid4())
    response = client.request(method, path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


@pytest.mark.parametrize(
    ("method", "path_template"),
    [
        ("GET", "/api/v1/recordings/{id}/audio-url"),
        ("GET", "/api/v1/recordings/{id}/status"),
        ("POST", "/api/v1/recordings/{id}/retry"),
        ("GET", "/api/v1/recordings/{id}/transcript"),
        ("GET", "/api/v1/recordings/{id}/knowledge"),
    ],
)
def test_phase7_endpoints_return_404_for_missing_or_non_owned(
    method: str, path_template: str
) -> None:
    session = MagicMock()
    session.execute.return_value = _make_exec_result(scalar=None)
    client = _create_client(user_id=uuid.uuid4(), session=session)

    path = path_template.format(id=uuid.uuid4())
    response = client.request(method, path)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "recording_not_found"


def test_storage_create_signed_download_url_and_no_url_logging(
    caplog: pytest.LogCaptureFixture,
) -> None:
    user_id = uuid.uuid4()
    rec_id = uuid.uuid4()
    path = f"{user_id}/{rec_id}/clip.mp3"
    secret_url = "https://example.supabase.co/storage/v1/object/sign/recordings/clip.mp3?token=super-secret-sig-123"

    mock_client = MagicMock()
    bucket = mock_client.storage.from_.return_value
    bucket.create_signed_url.return_value = {"signedUrl": secret_url}

    service = SupabaseStorageService(mock_client, bucket_name="recordings")
    with caplog.at_level(logging.DEBUG):
        details = service.create_signed_download_url(path, 180)

    assert isinstance(details, SignedDownloadDetails)
    assert details.signed_url == secret_url
    assert details.expires_in_seconds == 180
    assert details.expires_at > datetime.now(UTC)
    assert "super-secret-sig-123" not in caplog.text
    bucket.create_signed_url.assert_called_once_with(path, expires_in=180)


def test_storage_create_signed_download_url_rejects_invalid_expiry() -> None:
    service = SupabaseStorageService(MagicMock(), bucket_name="recordings")
    with pytest.raises(ValueError, match="expires_in_seconds"):
        service.create_signed_download_url(f"{uuid.uuid4()}/{uuid.uuid4()}/a.mp3", 0)


def test_audio_url_endpoint_success_and_does_not_leak_path_or_url(
    caplog: pytest.LogCaptureFixture,
) -> None:
    user_id = uuid.uuid4()
    recording = _make_recording(user_id=user_id, status="completed")
    session = MagicMock()
    session.execute.return_value = _make_exec_result(scalar=recording)

    secret_signed_url = "https://example.supabase.co/storage/v1/object/sign/recordings/x.mp3?token=topsecret999"
    mock_supabase = MagicMock()
    mock_supabase.storage.from_.return_value.create_signed_url.return_value = {
        "signed_url": secret_signed_url
    }

    client = _create_client(
        user_id=user_id, session=session, supabase_client=mock_supabase
    )
    with caplog.at_level(logging.DEBUG):
        res = client.get(f"/api/v1/recordings/{recording.id}/audio-url")

    assert res.status_code == 200
    body = res.json()
    assert body["recording_id"] == str(recording.id)
    assert body["url"] == secret_signed_url
    assert body["expires_in_seconds"] == 240
    assert "expires_at" in body
    assert "storage_path" not in body
    assert "topsecret999" not in caplog.text
    assert recording.storage_path not in caplog.text
    session.rollback.assert_called_once()


def test_audio_url_rejects_uploading_recording() -> None:
    user_id = uuid.uuid4()
    recording = _make_recording(user_id=user_id, status="uploading")
    session = MagicMock()
    session.execute.return_value = _make_exec_result(scalar=recording)

    client = _create_client(user_id=user_id, session=session)
    res = client.get(f"/api/v1/recordings/{recording.id}/audio-url")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "audio_not_ready"


def test_status_endpoint_orders_stages_and_hides_internal_fields() -> None:
    user_id = uuid.uuid4()
    recording = _make_recording(
        user_id=user_id, status="failed", error_message="LLM timeout"
    )

    # Return jobs out of order intentionally to assert canonical sorting.
    jobs = [
        _make_job(
            recording_id=recording.id,
            stage="extraction",
            status="failed",
            attempts=3,
            max_attempts=3,
            payload={"chunk_results": {"0": {"secret_internal": True}}},
            locked_by="worker-host-internal",
            error_message="LLM timeout",
        ),
        _make_job(
            recording_id=recording.id,
            stage="transcription",
            status="completed",
            payload={"sarvam_job_id": "srv-123"},
        ),
        _make_job(
            recording_id=recording.id,
            stage="chunking",
            status="completed",
            payload={"chunks": []},
        ),
    ]
    session = MagicMock()
    session.execute.side_effect = [
        _make_exec_result(scalar=recording),
        _make_exec_result(scalars_list=jobs),
    ]

    client = _create_client(user_id=user_id, session=session)
    res = client.get(f"/api/v1/recordings/{recording.id}/status")

    assert res.status_code == 200
    body = res.json()
    assert body["recording_id"] == str(recording.id)
    assert body["status"] == "failed"
    assert body["current_stage"] == "extraction"
    assert body["completed_stages"] == 2
    assert body["total_stages"] == 5
    assert body["progress_percent"] == 40
    assert body["can_retry"] is True
    assert body["retryable_stage"] == "extraction"

    stage_names = [s["stage"] for s in body["stages"]]
    assert stage_names == [
        "transcription",
        "chunking",
        "extraction",
        "merging",
        "validation",
    ]
    statuses = [s["status"] for s in body["stages"]]
    assert statuses == [
        "completed",
        "completed",
        "failed",
        "not_started",
        "not_started",
    ]

    raw_text = res.text
    assert "payload" not in raw_text
    assert "locked_by" not in raw_text
    assert "locked_at" not in raw_text
    assert "idempotency_key" not in raw_text
    assert "worker-host-internal" not in raw_text
    assert "srv-123" not in raw_text
    assert "secret_internal" not in raw_text


def test_status_endpoint_completed_empty_transcript_reports_100_percent() -> None:
    user_id = uuid.uuid4()
    recording = _make_recording(user_id=user_id, status="completed")
    jobs = [
        _make_job(recording_id=recording.id, stage="transcription", status="completed"),
        _make_job(recording_id=recording.id, stage="chunking", status="completed"),
    ]
    session = MagicMock()
    session.execute.side_effect = [
        _make_exec_result(scalar=recording),
        _make_exec_result(scalars_list=jobs),
    ]

    client = _create_client(user_id=user_id, session=session)
    res = client.get(f"/api/v1/recordings/{recording.id}/status")
    assert res.status_code == 200
    body = res.json()
    assert body["progress_percent"] == 100
    assert body["current_stage"] is None
    assert body["can_retry"] is False
    assert body["retryable_stage"] is None


def test_retry_resets_only_failed_stage_and_preserves_cached_payloads() -> None:
    user_id = uuid.uuid4()
    recording = _make_recording(
        user_id=user_id, status="failed", error_message="Rate limit"
    )
    tx_job = _make_job(
        recording_id=recording.id,
        stage="transcription",
        status="completed",
        payload={"sarvam_job_id": "srv-keep"},
    )
    chunk_job = _make_job(
        recording_id=recording.id,
        stage="chunking",
        status="completed",
        payload={"chunks": [{"chunk_index": 0}]},
    )
    cached_extraction = {
        "chunk_results": {"0": {"output": {"chunk_overview": "cached"}}}
    }
    ext_job = _make_job(
        recording_id=recording.id,
        stage="extraction",
        status="failed",
        attempts=3,
        max_attempts=3,
        payload=cached_extraction,
        locked_by="old-worker",
        error_message="Rate limit",
        prompt_version="knowledge-extraction-v1",
        model_name="sarvam-105b",
    )
    ext_job_idempotency = ext_job.idempotency_key

    session = MagicMock()
    session.execute.side_effect = [
        _make_exec_result(scalar=recording),
        _make_exec_result(scalars_list=[chunk_job, ext_job, tx_job]),
    ]

    client = _create_client(user_id=user_id, session=session)
    res = client.post(f"/api/v1/recordings/{recording.id}/retry")

    assert res.status_code == 200
    body = res.json()
    assert body["retried_stage"] == "extraction"
    assert body["recording"]["status"] == "queued"
    assert body["recording"]["error_message"] is None
    assert body["job"]["stage"] == "extraction"
    assert body["job"]["status"] == "pending"
    assert body["job"]["attempts"] == 0
    assert body["job"]["error_message"] is None

    # Failed job fields reset cleanly while caches stay intact
    assert ext_job.payload == cached_extraction
    assert ext_job.idempotency_key == ext_job_idempotency
    assert ext_job.prompt_version == "knowledge-extraction-v1"
    assert ext_job.model_name == "sarvam-105b"
    assert ext_job.locked_by is None
    assert ext_job.locked_at is None
    assert ext_job.next_retry_at is None
    assert ext_job.completed_at is None

    # Earlier completed stages untouched
    assert tx_job.status == "completed"
    assert tx_job.payload == {"sarvam_job_id": "srv-keep"}
    assert chunk_job.status == "completed"
    session.commit.assert_called_once()


def test_retry_rejects_invalid_states_with_409() -> None:
    user_id = uuid.uuid4()
    completed_rec = _make_recording(user_id=user_id, status="completed")
    session = MagicMock()
    session.execute.return_value = _make_exec_result(scalar=completed_rec)

    client = _create_client(user_id=user_id, session=session)
    res = client.post(f"/api/v1/recordings/{completed_rec.id}/retry")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "invalid_state_transition"

    # Reject retrying a completed stage on a failed recording
    failed_rec = _make_recording(user_id=user_id, status="failed")
    tx_job = _make_job(
        recording_id=failed_rec.id, stage="transcription", status="completed"
    )
    chunk_job = _make_job(recording_id=failed_rec.id, stage="chunking", status="failed")
    session2 = MagicMock()
    session2.execute.side_effect = [
        _make_exec_result(scalar=failed_rec),
        _make_exec_result(scalars_list=[chunk_job, tx_job]),
    ]
    client2 = _create_client(user_id=user_id, session=session2)
    res2 = client2.post(
        f"/api/v1/recordings/{failed_rec.id}/retry",
        json={"stage": "transcription"},
    )
    assert res2.status_code == 409
    assert res2.json()["error"]["code"] == "invalid_state_transition"

    # Reject when a stage is currently running
    running_job = _make_job(
        recording_id=failed_rec.id,
        stage="extraction",
        status="running",
        locked_by="w1",
    )
    session3 = MagicMock()
    session3.execute.side_effect = [
        _make_exec_result(scalar=failed_rec),
        _make_exec_result(scalars_list=[chunk_job, running_job, tx_job]),
    ]
    client3 = _create_client(user_id=user_id, session=session3)
    res3 = client3.post(f"/api/v1/recordings/{failed_rec.id}/retry")
    assert res3.status_code == 409
    assert res3.json()["error"]["code"] == "retry_conflict"


def test_transcript_endpoint_pagination_boundaries_and_unicode() -> None:
    user_id = uuid.uuid4()
    recording = _make_recording(user_id=user_id, status="completed")
    now = datetime.now(UTC)
    seg0 = TranscriptSegment(
        id=uuid.uuid4(),
        recording_id=recording.id,
        segment_index=0,
        speaker_label="speaker_0",
        start_ms=0,
        end_ms=3200,
        text="नमस्ते, आज हम सिस्टम डिज़ाइन पर चर्चा करेंगे।",
        language="hi-IN",
        created_at=now,
    )
    seg1 = TranscriptSegment(
        id=uuid.uuid4(),
        recording_id=recording.id,
        segment_index=1,
        speaker_label="speaker_1",
        start_ms=3200,
        end_ms=7100,
        text="हम PostgreSQL queue का उपयोग करेंगे।",
        language="hi-IN",
        created_at=now,
    )

    session = MagicMock()
    session.execute.side_effect = [
        _make_exec_result(scalar=recording),
        _make_exec_result(scalar=2),
        _make_exec_result(scalars_list=[seg0, seg1]),
    ]
    client = _create_client(user_id=user_id, session=session)
    res = client.get(f"/api/v1/recordings/{recording.id}/transcript?limit=50&offset=0")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 2
    assert body["limit"] == 50
    assert body["offset"] == 0
    assert [item["segment_index"] for item in body["items"]] == [0, 1]
    assert body["items"][0]["text"] == seg0.text
    assert body["items"][0]["start_ms"] == 0
    assert body["items"][0]["end_ms"] == 3200
    assert body["items"][0]["speaker_label"] == "speaker_0"
    assert body["items"][0]["language"] == "hi-IN"

    # Invalid pagination bounds -> 422
    assert (
        client.get(f"/api/v1/recordings/{recording.id}/transcript?limit=0").status_code
        == 422
    )
    assert (
        client.get(
            f"/api/v1/recordings/{recording.id}/transcript?limit=201"
        ).status_code
        == 422
    )
    assert (
        client.get(
            f"/api/v1/recordings/{recording.id}/transcript?offset=-1"
        ).status_code
        == 422
    )


def test_knowledge_endpoint_hierarchy_evidence_and_cross_recording_filter() -> None:
    user_id = uuid.uuid4()
    other_rec_id = uuid.uuid4()
    recording = _make_recording(
        user_id=user_id,
        status="completed",
        overview="Architecture review covering queues and storage.",
        detected_language="en-IN",
    )
    now = datetime.now(UTC)

    root_topic = Topic(
        id=uuid.uuid4(),
        recording_id=recording.id,
        parent_topic_id=None,
        title="Backend Architecture",
        summary="Core backend design.",
        order_index=0,
        created_at=now,
    )
    child_topic = Topic(
        id=uuid.uuid4(),
        recording_id=recording.id,
        parent_topic_id=root_topic.id,
        title="Job Queue",
        summary="PostgreSQL queue.",
        order_index=0,
        created_at=now,
    )
    seg_a = TranscriptSegment(
        id=uuid.uuid4(),
        recording_id=recording.id,
        segment_index=0,
        speaker_label="spk_0",
        start_ms=1000,
        end_ms=4000,
        text="We decided to use PostgreSQL SKIP LOCKED.",
        language="en-IN",
        created_at=now,
    )
    seg_other = TranscriptSegment(
        id=uuid.uuid4(),
        recording_id=other_rec_id,
        segment_index=99,
        speaker_label="spk_x",
        start_ms=999000,
        end_ms=1000000,
        text="Unrelated tenant recording segment.",
        language="en-IN",
        created_at=now,
    )
    decision_item = KnowledgeItem(
        id=uuid.uuid4(),
        recording_id=recording.id,
        topic_id=child_topic.id,
        item_type="decision",
        content="Use PostgreSQL SKIP LOCKED instead of Redis.",
        confidence=Decimal("0.925"),
        created_at=now,
    )
    unassigned_item = KnowledgeItem(
        id=uuid.uuid4(),
        recording_id=recording.id,
        topic_id=None,
        item_type="action_item",
        content="Document retry semantics.",
        confidence=Decimal("0.800"),
        created_at=now,
    )
    link_topic = EvidenceLink(
        id=uuid.uuid4(),
        recording_id=recording.id,
        topic_id=root_topic.id,
        knowledge_item_id=None,
        transcript_segment_id=seg_a.id,
        created_at=now,
    )
    link_decision = EvidenceLink(
        id=uuid.uuid4(),
        recording_id=recording.id,
        topic_id=None,
        knowledge_item_id=decision_item.id,
        transcript_segment_id=seg_a.id,
        created_at=now,
    )
    link_duplicate = EvidenceLink(
        id=uuid.uuid4(),
        recording_id=recording.id,
        topic_id=None,
        knowledge_item_id=decision_item.id,
        transcript_segment_id=seg_a.id,
        created_at=now,
    )
    link_foreign = EvidenceLink(
        id=uuid.uuid4(),
        recording_id=recording.id,
        topic_id=None,
        knowledge_item_id=decision_item.id,
        transcript_segment_id=seg_other.id,
        created_at=now,
    )

    session = MagicMock()
    session.execute.side_effect = [
        _make_exec_result(scalar=recording),
        _make_exec_result(scalars_list=[root_topic, child_topic]),
        _make_exec_result(scalars_list=[decision_item, unassigned_item]),
        _make_exec_result(
            all_rows=[
                (link_topic, seg_a),
                (link_decision, seg_a),
                (link_duplicate, seg_a),
                (link_foreign, seg_other),
            ]
        ),
    ]

    client = _create_client(user_id=user_id, session=session)
    res = client.get(f"/api/v1/recordings/{recording.id}/knowledge")

    assert res.status_code == 200
    body = res.json()
    assert body["recording_id"] == str(recording.id)
    assert body["overview"] == recording.overview
    assert len(body["topics"]) == 1
    assert body["topics"][0]["title"] == "Backend Architecture"
    assert len(body["topics"][0]["evidence"]) == 1
    assert len(body["topics"][0]["children"]) == 1
    child_payload = body["topics"][0]["children"][0]
    assert child_payload["title"] == "Job Queue"
    assert len(child_payload["knowledge_items"]) == 1
    dec = child_payload["knowledge_items"][0]
    assert dec["item_type"] == "decision"
    assert dec["confidence"] == pytest.approx(0.925)
    # Duplicate and foreign-recording segment links filtered out
    assert len(dec["evidence"]) == 1
    assert dec["evidence"][0]["transcript_segment_id"] == str(seg_a.id)
    assert dec["evidence"][0]["start_ms"] == 1000
    assert dec["evidence"][0]["end_ms"] == 4000
    assert dec["evidence"][0]["speaker_label"] == "spk_0"
    assert len(body["unassigned_items"]) == 1
    assert body["unassigned_items"][0]["item_type"] == "action_item"
    assert body["counts"] == {
        "topics": 2,
        "knowledge_items": 2,
        "fact": 0,
        "decision": 1,
        "question": 0,
        "action_item": 1,
        "evidence_links": 2,
    }
    # Exactly 4 queries total: recording, topics, items, joined evidence+segments (no N+1)
    assert session.execute.call_count == 4


def test_audio_url_propagates_storage_not_found() -> None:
    from storage3.exceptions import StorageApiError

    user_id = uuid.uuid4()
    recording = _make_recording(user_id=user_id, status="completed")
    session = MagicMock()
    session.execute.return_value = _make_exec_result(scalar=recording)

    mock_supabase = MagicMock()
    mock_supabase.storage.from_.return_value.create_signed_url.side_effect = (
        StorageApiError("Object not found", "not_found", 404)
    )
    client = _create_client(
        user_id=user_id, session=session, supabase_client=mock_supabase
    )
    res = client.get(f"/api/v1/recordings/{recording.id}/audio-url")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "storage_object_not_found"
