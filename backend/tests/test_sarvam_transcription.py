"""Unit tests for Sarvam Saaras V4 Batch client, error classification, and parser."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from pydantic import ValidationError
from sarvamai.core.api_error import ApiError as SarvamApiError

from app.core.config import Settings
from app.core.logging import redact_secrets
from app.services.sarvam_transcription import (
    SarvamTranscriptionService,
    TranscriptionError,
    classify_sarvam_api_error,
    parse_retry_after_seconds,
    parse_sarvam_transcript_payload,
)


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "sarvam_api_key": "sk_test_super_secret_12345",
        "sarvam_transcription_model": "saaras:v4",
        "sarvam_transcription_mode": "transcribe",
        "sarvam_timestamp_granularity": "segment",
        "sarvam_poll_interval_seconds": 0.1,
        "sarvam_poll_timeout_seconds": 5.0,
    }
    base.update(overrides)
    return Settings(**base)


def _mock_status(
    state: str,
    *,
    output_file: str = "0.json",
    detail_state: str = "Success",
    error_message: str | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        job_state=state,
        error_message=error_message,
        job_details=[
            SimpleNamespace(
                state=detail_state,
                inputs=[SimpleNamespace(file_name="lecture.mp3")],
                outputs=[SimpleNamespace(file_name=output_file)]
                if detail_state == "Success"
                else [],
                error_message=error_message,
            )
        ],
    )


def test_settings_validation_rejects_deprecated_v3_and_invalid_combos(
    clean_env: pytest.MonkeyPatch,
) -> None:
    _ = clean_env
    with pytest.raises(ValidationError, match="saaras:v3"):
        Settings(sarvam_transcription_model="saaras:v3")

    with pytest.raises(ValidationError, match="word"):
        Settings(
            sarvam_transcription_mode="translate",
            sarvam_timestamp_granularity="word",
        )

    with pytest.raises(ValidationError, match="SARVAM_LANGUAGE_CODE"):
        Settings(sarvam_language_code="xx-YY")

    cfg = Settings(sarvam_language_code="auto")
    assert cfg.sarvam_language_code is None
    assert "sk_test" not in repr(_settings())
    assert "sarvam_api_key" not in _settings().safe_summary()


def test_log_redaction_masks_sarvam_api_key_headers_and_prefix() -> None:
    secret = "sk_live_abcdef1234567890"
    sample = (
        f"headers api-subscription-key: {secret} x-api-key={secret} "
        f"raw={secret} other=sk_9876543210abcd"
    )
    redacted = redact_secrets(sample, (secret,))
    assert secret not in redacted
    assert "sk_9876543210abcd" not in redacted
    assert "[REDACTED]" in redacted


def test_missing_api_key_fails_cleanly_without_breaking_startup(
    clean_env: pytest.MonkeyPatch,
) -> None:
    _ = clean_env
    cfg = Settings(sarvam_api_key=None)
    assert cfg.validate_startup(strict=False) is not None
    service = SarvamTranscriptionService(cfg)
    with pytest.raises(TranscriptionError) as exc_info:
        service.create_batch_job(mime_type="audio/mpeg")
    assert exc_info.value.retryable is False
    assert exc_info.value.code == "sarvam_not_configured"


def test_create_batch_job_uses_saaras_v4_and_never_legacy_with_timestamps() -> None:
    sdk = MagicMock()
    sdk.speech_to_text_job.create_job.return_value = SimpleNamespace(job_id="job-12345")
    service = SarvamTranscriptionService(
        _settings(sarvam_diarization_enabled=True, sarvam_num_speakers=2),
        sdk_client=sdk,
    )

    job_id = service.create_batch_job(mime_type="audio/mpeg")
    assert job_id == "job-12345"
    kwargs = sdk.speech_to_text_job.create_job.call_args.kwargs
    assert kwargs["model"] == "saaras:v4"
    assert kwargs["mode"] == "transcribe"
    assert kwargs["timestamp_granularity"] == "segment"
    assert kwargs["language_code"] == "unknown"
    assert kwargs["with_diarization"] is True
    assert kwargs["num_speakers"] == 2
    assert kwargs["input_audio_codec"] == "mp3"
    assert "with_timestamps" not in kwargs


def test_upload_audio_file_streams_with_actual_mime_type(tmp_path: Path) -> None:
    audio_file = tmp_path / "talk.mp3"
    audio_bytes = b"ID3fake-mp3-content-12345"
    audio_file.write_bytes(audio_bytes)

    sdk = MagicMock()
    sdk.speech_to_text_job.get_upload_links.return_value = SimpleNamespace(
        upload_urls={
            "talk.mp3": SimpleNamespace(
                file_url="https://storage.sarvam.local/upload?sig=secret"
            )
        }
    )

    captured: dict[str, object] = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["content_type"] = request.headers.get("Content-Type")
        captured["body"] = request.read()
        return httpx.Response(201)

    with httpx.Client(transport=httpx.MockTransport(_handler)) as http_client:
        service = SarvamTranscriptionService(
            _settings(), sdk_client=sdk, http_client=http_client
        )
        uploaded_name = service.upload_audio_file(
            job_id="job-12345", file_path=audio_file, mime_type="audio/mpeg"
        )

    assert uploaded_name == "talk.mp3"
    assert captured["method"] == "PUT"
    assert captured["content_type"] == "audio/mpeg"
    assert captured["body"] == audio_bytes


def test_upload_audio_file_rejects_missing_or_empty_file(tmp_path: Path) -> None:
    empty_file = tmp_path / "empty.wav"
    empty_file.write_bytes(b"")
    service = SarvamTranscriptionService(_settings(), sdk_client=MagicMock())

    with pytest.raises(TranscriptionError) as exc_info:
        service.upload_audio_file(
            job_id="job-1", file_path=empty_file, mime_type="audio/wav"
        )
    assert exc_info.value.retryable is False
    assert exc_info.value.code == "invalid_audio_file"


def test_start_poll_and_download_full_unicode_segments() -> None:
    sdk = MagicMock()
    sdk.speech_to_text_job.start.return_value = _mock_status("Running")
    sdk.speech_to_text_job.get_status.side_effect = [
        _mock_status("Running"),
        _mock_status("Completed"),
    ]
    sdk.speech_to_text_job.get_download_links.return_value = SimpleNamespace(
        download_urls={
            "0.json": SimpleNamespace(
                file_url="https://storage.sarvam.local/output/0.json?sig=secret"
            )
        }
    )

    payload = {
        "request_id": "req-abc-123",
        "language_code": "hi-IN",
        "language_probability": 0.9642,
        "transcript": "नमस्ते दोस्तों, आज हम architecture discuss करेंगे। मराठीत स्वागत आहे!",
        "metrics": {"audio_duration": 12.4, "processing_latency": 3.1},
        "segments": [
            {
                "text": "नमस्ते दोस्तों, आज हम architecture discuss करेंगे।",
                "start": 0.0,
                "end": 6.25,
            },
            {
                "text": "मराठीत स्वागत आहे!",
                "start": 6.5,
                "end": 12.4,
            },
        ],
    }
    raw_json = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def _download_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=raw_json)

    with httpx.Client(transport=httpx.MockTransport(_download_handler)) as http_client:
        service = SarvamTranscriptionService(
            _settings(sarvam_poll_interval_seconds=0.1),
            sdk_client=sdk,
            http_client=http_client,
        )
        service.start_batch_job("job-xyz")
        status = service.poll_until_complete("job-xyz", poll_interval_seconds=0.01)
        parsed = service.download_and_parse_output(
            job_id="job-xyz", status_response=status
        )

    assert parsed.request_id == "req-abc-123"
    assert parsed.sarvam_job_id == "job-xyz"
    assert parsed.detected_language == "hi-IN"
    assert parsed.language_probability == 0.9642
    assert parsed.audio_duration_seconds == 12.4
    assert parsed.processing_latency_seconds == 3.1
    assert parsed.empty_transcript is False
    assert len(parsed.segments) == 2
    assert parsed.segments[0].text == "नमस्ते दोस्तों, आज हम architecture discuss करेंगे।"
    assert parsed.segments[0].start_ms == 0
    assert parsed.segments[0].end_ms == 6250
    assert parsed.segments[1].text == "मराठीत स्वागत आहे!"
    assert parsed.segments[1].start_ms == 6500
    assert parsed.segments[1].end_ms == 12400


def test_parse_word_timestamps_groups_sentences_and_pauses() -> None:
    payload = {
        "language_code": "en-IN",
        "transcript": "Hello world. Next topic starts here.",
        "words": [
            {"text": "Hello", "start": 0.1, "end": 0.4},
            {"text": "world.", "start": 0.5, "end": 0.9},
            {"text": "Next", "start": 1.2, "end": 1.4},
            {"text": "topic", "start": 1.5, "end": 1.8},
            {"text": "starts", "start": 3.2, "end": 3.5},
            {"text": "here.", "start": 3.6, "end": 4.0},
        ],
    }
    parsed = parse_sarvam_transcript_payload(
        payload,
        sarvam_job_id="job-w1",
        model="saaras:v4",
        mode="transcribe",
        timestamp_granularity="word",
        diarization_enabled=False,
    )
    assert parsed.word_count == 6
    assert len(parsed.segments) == 3
    assert parsed.segments[0].text == "Hello world."
    assert (parsed.segments[0].start_ms, parsed.segments[0].end_ms) == (100, 900)
    assert parsed.segments[1].text == "Next topic"
    assert (parsed.segments[1].start_ms, parsed.segments[1].end_ms) == (1200, 1800)
    assert parsed.segments[2].text == "starts here."
    assert (parsed.segments[2].start_ms, parsed.segments[2].end_ms) == (3200, 4000)


def test_parse_diarized_transcript_preserves_speaker_labels() -> None:
    payload = {
        "request_id": "req-diar-1",
        "language_code": "mr-IN",
        "transcript": "हो नक्की. आपण सुरू करूया.",
        "diarized_transcript": {
            "entries": [
                {
                    "speaker_id": "speaker_0",
                    "transcript": "हो नक्की.",
                    "start_time_seconds": 0.0,
                    "end_time_seconds": 1.5,
                },
                {
                    "speaker_id": "speaker_1",
                    "transcript": "आपण सुरू करूया.",
                    "start_time_seconds": 1.8,
                    "end_time_seconds": 3.2,
                },
            ]
        },
    }
    parsed = parse_sarvam_transcript_payload(
        payload,
        sarvam_job_id="job-d1",
        model="saaras:v4",
        mode="codemix",
        timestamp_granularity="segment",
        diarization_enabled=True,
    )
    assert len(parsed.segments) == 2
    assert parsed.segments[0].speaker_label == "speaker_0"
    assert parsed.segments[0].language == "mr-IN"
    assert parsed.segments[1].speaker_label == "speaker_1"
    assert (parsed.segments[1].start_ms, parsed.segments[1].end_ms) == (1800, 3200)


def test_parse_empty_transcript_and_reject_malformed_or_invalid_timestamps() -> None:
    empty = parse_sarvam_transcript_payload(
        {"transcript": "   ", "segments": []},
        sarvam_job_id="job-empty",
        model="saaras:v4",
        mode="transcribe",
        timestamp_granularity="segment",
        diarization_enabled=False,
    )
    assert empty.empty_transcript is True
    assert empty.segments == ()

    with pytest.raises(TranscriptionError, match="missing transcript"):
        parse_sarvam_transcript_payload(
            {"unexpected": 1},
            sarvam_job_id="job-bad",
            model="saaras:v4",
            mode="transcribe",
            timestamp_granularity="segment",
            diarization_enabled=False,
        )

    with pytest.raises(TranscriptionError, match="lacks timestamped segments"):
        parse_sarvam_transcript_payload(
            {"transcript": "Hello without timestamps"},
            sarvam_job_id="job-notime",
            model="saaras:v4",
            mode="transcribe",
            timestamp_granularity="segment",
            diarization_enabled=False,
        )

    with pytest.raises(TranscriptionError, match="invalid timestamp range"):
        parse_sarvam_transcript_payload(
            {"segments": [{"text": "bad", "start": 5.0, "end": 2.0}]},
            sarvam_job_id="job-rev",
            model="saaras:v4",
            mode="transcribe",
            timestamp_granularity="segment",
            diarization_enabled=False,
        )

    with pytest.raises(TranscriptionError, match="non-negative"):
        parse_sarvam_transcript_payload(
            {"segments": [{"text": "neg", "start": -0.5, "end": 1.0}]},
            sarvam_job_id="job-neg",
            model="saaras:v4",
            mode="transcribe",
            timestamp_granularity="segment",
            diarization_enabled=False,
        )


def test_error_classification_and_retry_after() -> None:
    secret = "sk_live_secret_token_999"
    assert parse_retry_after_seconds({"Retry-After": "12"}) == 12
    assert parse_retry_after_seconds({"retry-after": "0"}) is None

    auth_err = classify_sarvam_api_error(
        SarvamApiError(status_code=401, body={"message": f"bad key {secret}"}),
        operation="create_job",
        secrets=(secret,),
    )
    assert auth_err.retryable is False
    assert secret not in str(auth_err)

    quota_err = classify_sarvam_api_error(
        SarvamApiError(status_code=402, body={"message": "quota exhausted"}),
        operation="create_job",
    )
    assert quota_err.retryable is False
    assert quota_err.code == "sarvam_quota_exceeded"

    rate_err = classify_sarvam_api_error(
        SarvamApiError(
            status_code=429,
            headers={"Retry-After": "45"},
            body={"message": "slow down"},
        ),
        operation="get_status",
    )
    assert rate_err.retryable is True
    assert rate_err.retry_after_seconds == 45

    server_err = classify_sarvam_api_error(
        SarvamApiError(status_code=503, body="upstream down"),
        operation="start",
    )
    assert server_err.retryable is True

    not_found_err = classify_sarvam_api_error(
        SarvamApiError(status_code=404, body="missing job"),
        operation="get_status",
    )
    assert not_found_err.retryable is True
    assert not_found_err.clear_remote_job is True

    bad_req = classify_sarvam_api_error(
        SarvamApiError(status_code=400, body={"message": "invalid codec"}),
        operation="create_job",
    )
    assert bad_req.retryable is False


def test_poll_timeout_and_stop_event() -> None:
    sdk = MagicMock()
    sdk.speech_to_text_job.get_status.return_value = _mock_status("Running")
    service = SarvamTranscriptionService(_settings(), sdk_client=sdk)

    with pytest.raises(TranscriptionError) as timeout_exc:
        service.poll_until_complete(
            "job-slow", poll_interval_seconds=0.01, poll_timeout_seconds=0.02
        )
    assert timeout_exc.value.retryable is True
    assert timeout_exc.value.code == "sarvam_poll_timeout"

    stop_event = threading.Event()
    stop_event.set()
    with pytest.raises(TranscriptionError) as stop_exc:
        service.poll_until_complete("job-stop", stop_event=stop_event)
    assert stop_exc.value.retryable is True
    assert stop_exc.value.code == "worker_shutdown"


def test_network_timeout_and_malformed_json_download_handling() -> None:
    sdk = MagicMock()
    sdk.speech_to_text_job.create_job.side_effect = httpx.ReadTimeout("timed out")
    service = SarvamTranscriptionService(_settings(), sdk_client=sdk)

    with pytest.raises(TranscriptionError) as net_exc:
        service.create_batch_job(mime_type="audio/mpeg")
    assert net_exc.value.retryable is True
    assert net_exc.value.code == "sarvam_network_error"

    sdk.speech_to_text_job.get_download_links.return_value = SimpleNamespace(
        download_urls={
            "0.json": SimpleNamespace(
                file_url="https://storage.sarvam.local/output/0.json?sig=secret"
            )
        }
    )
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(200, content=b"{not-valid-json")
        )
    ) as http_client:
        bad_service = SarvamTranscriptionService(
            _settings(), sdk_client=sdk, http_client=http_client
        )
        with pytest.raises(TranscriptionError) as json_exc:
            bad_service.download_and_parse_output(
                job_id="job-bad-json", status_response=_mock_status("Completed")
            )
    assert json_exc.value.retryable is False
    assert json_exc.value.code == "malformed_provider_response"

    with pytest.raises(TranscriptionError, match="language_probability"):
        parse_sarvam_transcript_payload(
            {"transcript": "", "segments": [], "language_probability": 1.5},
            sarvam_job_id="job-prob",
            model="saaras:v4",
            mode="transcribe",
            timestamp_granularity="segment",
            diarization_enabled=False,
        )
