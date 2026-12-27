"""Domain constants, audio format allowlists, path sanitization, and state machines."""

from __future__ import annotations

import re
import uuid
from pathlib import PurePosixPath
from typing import Literal

from app.core.errors import AppError

RecordingStatus = Literal["uploading", "queued", "processing", "completed", "failed"]
JobStage = Literal["transcription", "chunking", "extraction", "merging", "validation"]
JobStatus = Literal["pending", "running", "completed", "failed"]

RECORDING_STATUSES: frozenset[str] = frozenset(
    {"uploading", "queued", "processing", "completed", "failed"}
)
JOB_STAGES: frozenset[str] = frozenset(
    {"transcription", "chunking", "extraction", "merging", "validation"}
)
JOB_STATUSES: frozenset[str] = frozenset({"pending", "running", "completed", "failed"})

# Explicit valid state transitions aligned with Supabase CHECK constraints.
RECORDING_ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "uploading": frozenset({"queued", "failed"}),
    "queued": frozenset({"processing", "failed"}),
    "processing": frozenset({"queued", "completed", "failed"}),
    "completed": frozenset(),
    "failed": frozenset({"queued"}),
}

JOB_ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "pending": frozenset({"running", "failed"}),
    "running": frozenset({"pending", "completed", "failed"}),
    "completed": frozenset(),
    "failed": frozenset({"pending"}),
}

# Allowed audio MIME types matching supabase/migrations/20261226113803.
MIME_TO_AUDIO_FAMILY: dict[str, str] = {
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/mp4": "m4a",
    "audio/x-m4a": "m4a",
    "audio/m4a": "m4a",
    "audio/aac": "m4a",
}

ALLOWED_AUDIO_MIME_TYPES: frozenset[str] = frozenset(MIME_TO_AUDIO_FAMILY.keys())

EXTENSION_TO_AUDIO_FAMILY: dict[str, str] = {
    ".mp3": "mp3",
    ".wav": "wav",
    ".m4a": "m4a",
}

FAMILY_DEFAULT_EXTENSION: dict[str, str] = {
    "mp3": ".mp3",
    "wav": ".wav",
    "m4a": ".m4a",
}

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_MAX_SANITIZED_STEM_LEN = 120


def normalize_mime_type(raw_mime_type: str) -> str:
    """Normalize a MIME type by stripping parameters and lowercasing."""
    return raw_mime_type.split(";", 1)[0].strip().lower()


def validate_audio_mime_type(raw_mime_type: str) -> str:
    """Validate and normalize an audio MIME type against the bucket allowlist."""
    normalized = normalize_mime_type(raw_mime_type)
    if normalized not in ALLOWED_AUDIO_MIME_TYPES:
        allowed = ", ".join(sorted(ALLOWED_AUDIO_MIME_TYPES))
        raise AppError(
            status_code=400,
            code="unsupported_audio_format",
            message=f"Unsupported audio MIME type '{normalized}'. Allowed types: {allowed}.",
        )
    return normalized


def sanitize_filename(raw_filename: str, *, mime_type: str) -> str:
    """Produce a safe single-segment filename preserving a valid audio extension."""
    cleaned = raw_filename.strip()
    if not cleaned:
        raise AppError(
            status_code=400,
            code="invalid_filename",
            message="Filename must not be empty.",
        )

    # Reject control characters / null bytes and strip any directory prefix.
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise AppError(
            status_code=400,
            code="invalid_filename",
            message="Filename contains invalid control characters.",
        )

    # Normalize backslashes so Windows paths cannot bypass basename extraction.
    basename = PurePosixPath(cleaned.replace("\\", "/")).name
    if not basename or basename in {".", ".."}:
        raise AppError(
            status_code=400,
            code="invalid_filename",
            message="Filename must refer to a valid file.",
        )

    expected_family = MIME_TO_AUDIO_FAMILY[validate_audio_mime_type(mime_type)]
    path_obj = PurePosixPath(basename)
    ext = path_obj.suffix.lower()

    if ext:
        ext_family = EXTENSION_TO_AUDIO_FAMILY.get(ext)
        if ext_family is None:
            raise AppError(
                status_code=400,
                code="unsupported_audio_format",
                message="Only MP3, WAV, and M4A audio files are supported.",
            )
        if ext_family != expected_family:
            raise AppError(
                status_code=400,
                code="mime_extension_mismatch",
                message=(
                    f"File extension '{ext}' does not match declared MIME type "
                    f"'{normalize_mime_type(mime_type)}'."
                ),
            )
        raw_stem = path_obj.stem
    else:
        raw_stem = path_obj.name
        ext = FAMILY_DEFAULT_EXTENSION[expected_family]

    safe_stem = _SAFE_FILENAME_RE.sub("_", raw_stem).strip("._-")
    if not safe_stem:
        safe_stem = "recording"
    safe_stem = safe_stem[:_MAX_SANITIZED_STEM_LEN].rstrip("._-") or "recording"

    safe_name = f"{safe_stem}{ext}"
    if "/" in safe_name or "\\" in safe_name or safe_name in {".", ".."}:
        raise AppError(
            status_code=400,
            code="invalid_filename",
            message="Filename could not be sanitized safely.",
        )
    return safe_name


def build_storage_path(
    *, user_id: uuid.UUID, recording_id: uuid.UUID, safe_filename: str
) -> str:
    """Build and validate the server-controlled {user_id}/{recording_id}/{filename} path."""
    path = f"{user_id}/{recording_id}/{safe_filename}"
    validate_storage_path(
        path, expected_user_id=user_id, expected_recording_id=recording_id
    )
    return path


def validate_storage_path(
    storage_path: str,
    *,
    expected_user_id: uuid.UUID | None = None,
    expected_recording_id: uuid.UUID | None = None,
) -> None:
    """Validate that a storage path has exactly 3 safe segments and matches ownership."""
    if "\\" in storage_path or "\x00" in storage_path or storage_path.startswith("/"):
        raise AppError(
            status_code=400,
            code="invalid_storage_path",
            message="Invalid storage object path.",
        )
    parts = storage_path.split("/")
    if len(parts) != 3:
        raise AppError(
            status_code=400,
            code="invalid_storage_path",
            message="Invalid storage object path layout.",
        )
    user_part, recording_part, filename_part = parts
    if not filename_part.strip() or filename_part in {".", ".."}:
        raise AppError(
            status_code=400,
            code="invalid_storage_path",
            message="Invalid storage object filename.",
        )
    if expected_user_id is not None and user_part != str(expected_user_id):
        raise AppError(
            status_code=403,
            code="forbidden",
            message="Storage object path does not belong to the authenticated user.",
        )
    if expected_recording_id is not None and recording_part != str(
        expected_recording_id
    ):
        raise AppError(
            status_code=400,
            code="invalid_storage_path",
            message="Storage object path does not match the recording.",
        )


def assert_recording_transition(current: str, target: str) -> None:
    """Ensure a recording state transition is permitted."""
    if current == target:
        return
    allowed = RECORDING_ALLOWED_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise AppError(
            status_code=409,
            code="invalid_state_transition",
            message=f"Cannot transition recording from '{current}' to '{target}'.",
        )


def assert_job_transition(current: str, target: str) -> None:
    """Ensure a processing job state transition is permitted."""
    if current == target:
        return
    allowed = JOB_ALLOWED_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise AppError(
            status_code=409,
            code="invalid_state_transition",
            message=f"Cannot transition processing job from '{current}' to '{target}'.",
        )


def sanitize_error_message(message: str, *, max_length: int = 1000) -> str:
    """Normalize and cap stored error messages so they stay bounded and clean."""
    cleaned = " ".join(message.strip().split())
    if not cleaned:
        return "Processing failed."
    if len(cleaned) > max_length:
        return cleaned[: max_length - 3].rstrip() + "..."
    return cleaned
