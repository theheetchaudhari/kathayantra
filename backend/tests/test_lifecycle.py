"""Tests for audio validation, filename/path sanitization, and state machines."""

from __future__ import annotations

import uuid

import pytest

from app.core.errors import AppError
from app.core.lifecycle import (
    assert_job_transition,
    assert_recording_transition,
    build_storage_path,
    normalize_mime_type,
    sanitize_error_message,
    sanitize_filename,
    validate_audio_mime_type,
    validate_storage_path,
)


def test_normalize_and_validate_audio_mime_type() -> None:
    assert normalize_mime_type("Audio/MPEG; charset=binary") == "audio/mpeg"
    assert validate_audio_mime_type("audio/x-m4a") == "audio/x-m4a"
    with pytest.raises(AppError) as exc_info:
        validate_audio_mime_type("video/mp4")
    assert exc_info.value.status_code == 400
    assert exc_info.value.code == "unsupported_audio_format"


def test_sanitize_filename_strips_traversal_and_unsafe_chars() -> None:
    assert (
        sanitize_filename("../../evil/lecture 01 (final)!.mp3", mime_type="audio/mpeg")
        == "lecture_01_final.mp3"
    )
    assert (
        sanitize_filename(r"C:\Users\bob\meeting.wav", mime_type="audio/wav")
        == "meeting.wav"
    )
    assert sanitize_filename("voice_note", mime_type="audio/x-m4a") == "voice_note.m4a"


def test_sanitize_filename_rejects_invalid_and_mismatched_inputs() -> None:
    with pytest.raises(AppError) as exc_info:
        sanitize_filename("   ", mime_type="audio/mpeg")
    assert exc_info.value.code == "invalid_filename"

    with pytest.raises(AppError) as exc_info:
        sanitize_filename("..", mime_type="audio/mpeg")
    assert exc_info.value.code == "invalid_filename"

    with pytest.raises(AppError) as exc_info:
        sanitize_filename("bad\x00name.mp3", mime_type="audio/mpeg")
    assert exc_info.value.code == "invalid_filename"

    with pytest.raises(AppError) as exc_info:
        sanitize_filename("audio.exe", mime_type="audio/mpeg")
    assert exc_info.value.code == "unsupported_audio_format"

    with pytest.raises(AppError) as exc_info:
        sanitize_filename("audio.wav", mime_type="audio/mpeg")
    assert exc_info.value.code == "mime_extension_mismatch"


def test_build_and_validate_storage_path_enforces_ownership_and_layout() -> None:
    user_id = uuid.uuid4()
    other_user_id = uuid.uuid4()
    recording_id = uuid.uuid4()

    path = build_storage_path(
        user_id=user_id, recording_id=recording_id, safe_filename="lecture.mp3"
    )
    assert path == f"{user_id}/{recording_id}/lecture.mp3"

    with pytest.raises(AppError) as exc_info:
        validate_storage_path(
            path, expected_user_id=other_user_id, expected_recording_id=recording_id
        )
    assert exc_info.value.status_code == 403

    for bad_path in (
        f"/{user_id}/{recording_id}/lecture.mp3",
        f"{user_id}/../{recording_id}/lecture.mp3",
        f"{user_id}/{recording_id}/..",
        f"{user_id}\\{recording_id}\\lecture.mp3",
    ):
        with pytest.raises(AppError) as exc_info:
            validate_storage_path(bad_path)
        assert exc_info.value.code == "invalid_storage_path"


def test_state_transition_guards() -> None:
    assert_recording_transition("uploading", "queued")
    assert_recording_transition("queued", "processing")
    assert_recording_transition("processing", "queued")
    assert_recording_transition("processing", "completed")
    assert_recording_transition("failed", "queued")
    assert_recording_transition("completed", "completed")

    with pytest.raises(AppError) as exc_info:
        assert_recording_transition("completed", "queued")
    assert exc_info.value.status_code == 409

    with pytest.raises(AppError) as exc_info:
        assert_recording_transition("uploading", "completed")
    assert exc_info.value.status_code == 409

    assert_job_transition("pending", "running")
    assert_job_transition("running", "pending")
    assert_job_transition("running", "completed")
    assert_job_transition("running", "failed")
    assert_job_transition("failed", "pending")

    with pytest.raises(AppError) as exc_info:
        assert_job_transition("completed", "running")
    assert exc_info.value.status_code == 409


def test_sanitize_error_message_truncates_and_normalizes() -> None:
    assert sanitize_error_message("   ") == "Processing failed."
    assert sanitize_error_message("a\n\tb   c") == "a b c"
    long_msg = "x" * 1200
    cleaned = sanitize_error_message(long_msg, max_length=100)
    assert len(cleaned) == 100
    assert cleaned.endswith("...")
