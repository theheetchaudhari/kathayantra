"""Sarvam AI Saaras V4 Batch Speech-to-Text client, polling, and transcript parser.

Uses the official `sarvamai` Python SDK (`client.speech_to_text_job`) with:
- Model: `saaras:v4` (never deprecated `saaras:v3`)
- Timestamping: `timestamp_granularity` (`segment` or `word`), never legacy `with_timestamps`
- Optional speaker diarization (`with_diarization`)
- Streaming audio upload with the actual MIME type (works around SDK 0.1.52 hardcoding
  `Content-Type: audio/wav` inside `SpeechToTextJob.upload_files`).
"""

from __future__ import annotations

import json
import logging
import math
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import httpx
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError as SarvamApiError

from app.core.config import Settings
from app.core.lifecycle import normalize_mime_type, sanitize_error_message
from app.core.logging import redact_secrets

logger = logging.getLogger(__name__)

MAX_TRANSCRIPT_JSON_BYTES = 50 * 1024 * 1024  # 50 MiB safety cap on downloaded JSON

MIME_TO_SARVAM_CODEC: dict[str, str] = {
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "x-wav",
    "audio/wave": "wave",
    "audio/mp4": "mp4",
    "audio/x-m4a": "x-m4a",
    "audio/m4a": "x-m4a",
    "audio/aac": "aac",
}

_PERMANENT_BATCH_ERROR_KEYWORDS: tuple[str, ...] = (
    "unsupported",
    "invalid",
    "corrupt",
    "decode",
    "codec",
    "format",
    "unauthorized",
    "authentication",
    "api key",
    "subscription",
    "quota",
    "insufficient",
    "payment",
    "too long",
    "too large",
    "duration",
    "empty audio",
    "no audio",
)

_WORD_GROUP_MAX_WORDS = 30
_WORD_GROUP_MAX_DURATION_MS = 15_000
_WORD_GROUP_PAUSE_GAP_MS = 1_000
_SENTENCE_END_CHARS = (".", "!", "?", "।", "॥")


class TranscriptionError(Exception):
    """Sanitized transcription error with explicit retryability semantics."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "transcription_error",
        retryable: bool = True,
        retry_after_seconds: int | None = None,
        clear_remote_job: bool = False,
        status_code: int | None = None,
    ) -> None:
        super().__init__(sanitize_error_message(message))
        self.code = code
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds
        self.clear_remote_job = clear_remote_job
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class TranscriptSegmentData:
    """Validated segment ready for persistence in public.transcript_segments."""

    segment_index: int
    start_ms: int
    end_ms: int
    text: str
    speaker_label: str | None = None
    language: str | None = None


@dataclass(frozen=True, slots=True)
class ParsedTranscription:
    """Validated transcription output and metadata from Sarvam Batch API."""

    sarvam_job_id: str
    model: str
    mode: str
    timestamp_granularity: str
    diarization_enabled: bool
    full_transcript: str
    segments: tuple[TranscriptSegmentData, ...]
    request_id: str | None = None
    detected_language: str | None = None
    language_probability: float | None = None
    audio_duration_seconds: float | None = None
    processing_latency_seconds: float | None = None
    word_count: int | None = None
    empty_transcript: bool = False

    def metadata_dict(self) -> dict[str, Any]:
        """Return safe JSON-serializable metadata for processing_jobs.payload."""
        meta: dict[str, Any] = {
            "provider": "sarvam",
            "model": self.model,
            "mode": self.mode,
            "timestamp_granularity": self.timestamp_granularity,
            "diarization_enabled": self.diarization_enabled,
            "sarvam_job_id": self.sarvam_job_id,
            "request_id": self.request_id,
            "detected_language": self.detected_language,
            "language_probability": self.language_probability,
            "segment_count": len(self.segments),
            "empty_transcript": self.empty_transcript,
        }
        if self.word_count is not None:
            meta["word_count"] = self.word_count
        if self.audio_duration_seconds is not None:
            meta["audio_duration_seconds"] = round(self.audio_duration_seconds, 3)
        if self.processing_latency_seconds is not None:
            meta["processing_latency_seconds"] = round(
                self.processing_latency_seconds, 3
            )
        return meta


def parse_retry_after_seconds(headers: Mapping[str, str] | None) -> int | None:
    """Parse HTTP Retry-After header (delta seconds or HTTP-date) safely."""
    if not headers:
        return None
    raw_value: str | None = None
    for key, value in headers.items():
        if key.lower() == "retry-after":
            raw_value = str(value).strip()
            break
    if not raw_value:
        return None

    try:
        seconds = float(raw_value)
        if math.isfinite(seconds) and seconds > 0:
            return max(1, math.ceil(seconds))
        return None
    except ValueError:
        pass

    try:
        target = parsedate_to_datetime(raw_value)
    except TypeError, ValueError:
        return None
    if target.tzinfo is None:
        target = target.replace(tzinfo=UTC)
    delta = (target - datetime.now(UTC)).total_seconds()
    return max(1, math.ceil(delta)) if delta > 0 else None


def _sanitize_provider_text(text: str, secrets: tuple[str, ...] = ()) -> str:
    return sanitize_error_message(redact_secrets(text, secrets), max_length=500)


def _extract_api_error_detail(body: Any, secrets: tuple[str, ...]) -> str:
    if isinstance(body, dict):
        nested = body.get("error")
        if isinstance(nested, dict):
            msg = nested.get("message") or nested.get("detail") or nested.get("code")
            if msg:
                return _sanitize_provider_text(str(msg), secrets)
        for key in ("message", "detail", "error_message"):
            if body.get(key):
                return _sanitize_provider_text(str(body[key]), secrets)
    if isinstance(body, str) and body.strip():
        return _sanitize_provider_text(body, secrets)
    return "Provider returned an error."


def classify_sarvam_api_error(
    exc: SarvamApiError,
    *,
    operation: str,
    secrets: tuple[str, ...] = (),
) -> TranscriptionError:
    """Classify a Sarvam SDK ApiError into retryable vs permanent TranscriptionError."""
    status = exc.status_code
    retry_after = parse_retry_after_seconds(exc.headers)
    detail = _extract_api_error_detail(exc.body, secrets)

    if status in {401, 403}:
        return TranscriptionError(
            f"Sarvam authentication failed during {operation}. Verify SARVAM_API_KEY.",
            code="sarvam_auth_error",
            retryable=False,
            status_code=status,
        )
    if status == 402:
        return TranscriptionError(
            f"Sarvam quota or payment error during {operation}.",
            code="sarvam_quota_exceeded",
            retryable=False,
            status_code=status,
        )
    if status == 404:
        return TranscriptionError(
            f"Sarvam resource not found during {operation}.",
            code="sarvam_not_found",
            retryable=True,
            clear_remote_job=True,
            status_code=status,
        )
    if status == 429:
        return TranscriptionError(
            f"Sarvam rate limit exceeded during {operation}.",
            code="sarvam_rate_limited",
            retryable=True,
            retry_after_seconds=retry_after,
            status_code=status,
        )
    if status is not None and 500 <= status <= 599:
        return TranscriptionError(
            f"Sarvam service unavailable (HTTP {status}) during {operation}.",
            code="sarvam_server_error",
            retryable=True,
            retry_after_seconds=retry_after,
            status_code=status,
        )
    if status in {400, 413, 415, 422}:
        return TranscriptionError(
            f"Sarvam rejected request during {operation} (HTTP {status}): {detail}",
            code="sarvam_invalid_request",
            retryable=False,
            status_code=status,
        )
    return TranscriptionError(
        f"Sarvam request failed during {operation} (HTTP {status}): {detail}",
        code="sarvam_api_error",
        retryable=status is None or status >= 500,
        status_code=status,
    )


def _to_non_negative_ms(raw: Any, *, field_name: str) -> int:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise TranscriptionError(
            f"Malformed provider response: '{field_name}' must be a number.",
            code="malformed_provider_response",
            retryable=False,
        )
    value = float(raw)
    if not math.isfinite(value) or value < 0:
        raise TranscriptionError(
            f"Malformed provider response: '{field_name}' must be finite and non-negative.",
            code="invalid_timestamps",
            retryable=False,
        )
    return round(value * 1000)


def _validate_ms_range(start_ms: int, end_ms: int, *, context: str) -> None:
    if start_ms < 0 or end_ms < start_ms:
        raise TranscriptionError(
            f"Malformed provider response: invalid timestamp range for {context} "
            f"(start_ms={start_ms}, end_ms={end_ms}).",
            code="invalid_timestamps",
            retryable=False,
        )


def _parse_language_probability(raw: Any) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise TranscriptionError(
            "Malformed provider response: 'language_probability' must be numeric.",
            code="malformed_provider_response",
            retryable=False,
        )
    value = float(raw)
    if not math.isfinite(value) or value < 0.0 or value > 1.0:
        raise TranscriptionError(
            "Malformed provider response: 'language_probability' must be in [0, 1].",
            code="malformed_provider_response",
            retryable=False,
        )
    return round(value, 4)


def _parse_optional_non_negative_float(raw: Any) -> float | None:
    if raw is None or isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    value = float(raw)
    if not math.isfinite(value) or value < 0:
        return None
    return value


def _parse_diarized_entries(
    entries: Any, *, default_language: str | None
) -> list[TranscriptSegmentData]:
    if not isinstance(entries, list):
        raise TranscriptionError(
            "Malformed provider response: 'diarized_transcript.entries' must be a list.",
            code="malformed_provider_response",
            retryable=False,
        )
    segments: list[TranscriptSegmentData] = []
    for idx, entry in enumerate(entries):
        if not isinstance(entry, Mapping):
            raise TranscriptionError(
                f"Malformed provider response: diarized entry {idx} is not an object.",
                code="malformed_provider_response",
                retryable=False,
            )
        text = entry.get("transcript")
        if text is None:
            text = entry.get("text")
        if not isinstance(text, str):
            raise TranscriptionError(
                f"Malformed provider response: diarized entry {idx} missing text.",
                code="malformed_provider_response",
                retryable=False,
            )
        cleaned_text = text.strip()
        if not cleaned_text:
            continue
        start_raw = entry.get("start_time_seconds")
        if start_raw is None:
            start_raw = entry.get("start")
        end_raw = entry.get("end_time_seconds")
        if end_raw is None:
            end_raw = entry.get("end")
        start_ms = _to_non_negative_ms(start_raw, field_name=f"entries[{idx}].start")
        end_ms = _to_non_negative_ms(end_raw, field_name=f"entries[{idx}].end")
        _validate_ms_range(start_ms, end_ms, context=f"entries[{idx}]")

        raw_speaker = entry.get("speaker_id")
        speaker_label = (
            str(raw_speaker).strip()
            if raw_speaker is not None and str(raw_speaker).strip()
            else None
        )
        segments.append(
            TranscriptSegmentData(
                segment_index=len(segments),
                start_ms=start_ms,
                end_ms=end_ms,
                text=cleaned_text,
                speaker_label=speaker_label,
                language=default_language,
            )
        )
    return segments


def _parse_segment_list(
    raw_segments: Any, *, default_language: str | None
) -> list[TranscriptSegmentData]:
    if not isinstance(raw_segments, list):
        raise TranscriptionError(
            "Malformed provider response: 'segments' must be a list.",
            code="malformed_provider_response",
            retryable=False,
        )
    segments: list[TranscriptSegmentData] = []
    for idx, entry in enumerate(raw_segments):
        if not isinstance(entry, Mapping):
            raise TranscriptionError(
                f"Malformed provider response: segment {idx} is not an object.",
                code="malformed_provider_response",
                retryable=False,
            )
        text = entry.get("text")
        if not isinstance(text, str):
            raise TranscriptionError(
                f"Malformed provider response: segment {idx} missing text.",
                code="malformed_provider_response",
                retryable=False,
            )
        cleaned_text = text.strip()
        if not cleaned_text:
            continue
        start_ms = _to_non_negative_ms(
            entry.get("start"), field_name=f"segments[{idx}].start"
        )
        end_ms = _to_non_negative_ms(
            entry.get("end"), field_name=f"segments[{idx}].end"
        )
        _validate_ms_range(start_ms, end_ms, context=f"segments[{idx}]")

        raw_speaker = entry.get("speaker_id")
        speaker_label = (
            str(raw_speaker).strip()
            if raw_speaker is not None and str(raw_speaker).strip()
            else None
        )
        segments.append(
            TranscriptSegmentData(
                segment_index=len(segments),
                start_ms=start_ms,
                end_ms=end_ms,
                text=cleaned_text,
                speaker_label=speaker_label,
                language=default_language,
            )
        )
    return segments


def _group_words_into_segments(
    raw_words: Any, *, default_language: str | None
) -> tuple[list[TranscriptSegmentData], int]:
    """Validate word timestamps and group consecutive words into readable segments."""
    if not isinstance(raw_words, list):
        raise TranscriptionError(
            "Malformed provider response: 'words' must be a list.",
            code="malformed_provider_response",
            retryable=False,
        )

    validated_words: list[tuple[str, int | None, int | None]] = []
    for idx, entry in enumerate(raw_words):
        if not isinstance(entry, Mapping):
            raise TranscriptionError(
                f"Malformed provider response: word {idx} is not an object.",
                code="malformed_provider_response",
                retryable=False,
            )
        text = entry.get("text")
        if not isinstance(text, str):
            raise TranscriptionError(
                f"Malformed provider response: word {idx} missing text.",
                code="malformed_provider_response",
                retryable=False,
            )
        cleaned = text.strip()
        if not cleaned:
            continue

        start_raw = entry.get("start")
        end_raw = entry.get("end")
        start_ms = (
            _to_non_negative_ms(start_raw, field_name=f"words[{idx}].start")
            if start_raw is not None
            else None
        )
        end_ms = (
            _to_non_negative_ms(end_raw, field_name=f"words[{idx}].end")
            if end_raw is not None
            else None
        )
        if start_ms is not None and end_ms is not None:
            _validate_ms_range(start_ms, end_ms, context=f"words[{idx}]")
        validated_words.append((cleaned, start_ms, end_ms))

    if not validated_words:
        return [], 0

    segments: list[TranscriptSegmentData] = []
    group_texts: list[str] = []
    group_start_ms: int | None = None
    group_end_ms: int | None = None

    def _flush() -> None:
        nonlocal group_texts, group_start_ms, group_end_ms
        if not group_texts:
            return
        if group_start_ms is None or group_end_ms is None:
            # Never fabricate timestamps for untimed-only groups.
            group_texts = []
            group_start_ms = None
            group_end_ms = None
            return
        _validate_ms_range(group_start_ms, group_end_ms, context="word_group")
        segments.append(
            TranscriptSegmentData(
                segment_index=len(segments),
                start_ms=group_start_ms,
                end_ms=group_end_ms,
                text=" ".join(group_texts),
                language=default_language,
            )
        )
        group_texts = []
        group_start_ms = None
        group_end_ms = None

    for word_text, start_ms, end_ms in validated_words:
        if (
            group_texts
            and group_end_ms is not None
            and start_ms is not None
            and start_ms - group_end_ms >= _WORD_GROUP_PAUSE_GAP_MS
        ):
            _flush()

        group_texts.append(word_text)
        if start_ms is not None and (
            group_start_ms is None or start_ms < group_start_ms
        ):
            group_start_ms = start_ms
        if end_ms is not None and (group_end_ms is None or end_ms > group_end_ms):
            group_end_ms = end_ms
        elif start_ms is not None and group_end_ms is None:
            group_end_ms = start_ms

        duration_reached = (
            group_start_ms is not None
            and group_end_ms is not None
            and group_end_ms - group_start_ms >= _WORD_GROUP_MAX_DURATION_MS
        )
        if (
            word_text.endswith(_SENTENCE_END_CHARS)
            or len(group_texts) >= _WORD_GROUP_MAX_WORDS
            or duration_reached
        ):
            _flush()

    _flush()
    return segments, len(validated_words)


def parse_sarvam_transcript_payload(
    payload: Any,
    *,
    sarvam_job_id: str,
    model: str,
    mode: str,
    timestamp_granularity: str,
    diarization_enabled: bool,
    requested_language: str | None = None,
) -> ParsedTranscription:
    """Parse and strictly validate a Sarvam Batch API output JSON document."""
    if not isinstance(payload, Mapping):
        raise TranscriptionError(
            "Malformed provider response: output JSON must be an object.",
            code="malformed_provider_response",
            retryable=False,
        )

    has_transcript_key = "transcript" in payload
    has_segments_key = "segments" in payload and payload.get("segments") is not None
    has_words_key = "words" in payload and payload.get("words") is not None
    diarized_obj = payload.get("diarized_transcript")
    has_diarized_key = isinstance(diarized_obj, Mapping) and (
        diarized_obj.get("entries") is not None
    )

    if not any((has_transcript_key, has_segments_key, has_words_key, has_diarized_key)):
        raise TranscriptionError(
            "Malformed provider response: missing transcript and timestamp fields.",
            code="malformed_provider_response",
            retryable=False,
        )

    raw_transcript = payload.get("transcript", "")
    if raw_transcript is None:
        raw_transcript = ""
    if not isinstance(raw_transcript, str):
        raise TranscriptionError(
            "Malformed provider response: 'transcript' must be a string.",
            code="malformed_provider_response",
            retryable=False,
        )
    full_transcript = raw_transcript.strip()

    raw_lang = payload.get("language_code")
    detected_language: str | None = None
    if isinstance(raw_lang, str) and raw_lang.strip():
        cleaned_lang = raw_lang.strip()
        if cleaned_lang.lower() != "unknown":
            detected_language = cleaned_lang
    if detected_language is None and requested_language:
        detected_language = requested_language

    language_probability = _parse_language_probability(
        payload.get("language_probability")
    )
    raw_request_id = payload.get("request_id")
    request_id = (
        str(raw_request_id).strip()
        if isinstance(raw_request_id, str) and raw_request_id.strip()
        else None
    )

    metrics = payload.get("metrics")
    audio_duration_seconds: float | None = None
    processing_latency_seconds: float | None = None
    if isinstance(metrics, Mapping):
        audio_duration_seconds = _parse_optional_non_negative_float(
            metrics.get("audio_duration")
        )
        processing_latency_seconds = _parse_optional_non_negative_float(
            metrics.get("processing_latency")
        )
    if audio_duration_seconds is None:
        audio_duration_seconds = _parse_optional_non_negative_float(
            payload.get("audio_duration")
        )

    word_count: int | None = None
    if diarization_enabled and has_diarized_key:
        assert isinstance(diarized_obj, Mapping)
        segments = _parse_diarized_entries(
            diarized_obj.get("entries"), default_language=detected_language
        )
    elif has_segments_key:
        segments = _parse_segment_list(
            payload.get("segments"), default_language=detected_language
        )
    elif has_words_key:
        segments, word_count = _group_words_into_segments(
            payload.get("words"), default_language=detected_language
        )
    elif has_diarized_key:
        assert isinstance(diarized_obj, Mapping)
        segments = _parse_diarized_entries(
            diarized_obj.get("entries"), default_language=detected_language
        )
    else:
        segments = []

    if full_transcript and not segments:
        raise TranscriptionError(
            "Malformed provider response: non-empty transcript lacks timestamped segments.",
            code="malformed_provider_response",
            retryable=False,
        )

    if not full_transcript and segments:
        full_transcript = " ".join(seg.text for seg in segments)

    # Sort deterministically by (start_ms, end_ms, original index) and re-index.
    segments.sort(key=lambda seg: (seg.start_ms, seg.end_ms, seg.segment_index))
    reindexed = tuple(
        TranscriptSegmentData(
            segment_index=idx,
            start_ms=seg.start_ms,
            end_ms=seg.end_ms,
            text=seg.text,
            speaker_label=seg.speaker_label,
            language=seg.language,
        )
        for idx, seg in enumerate(segments)
    )

    if audio_duration_seconds is None and reindexed:
        audio_duration_seconds = reindexed[-1].end_ms / 1000.0

    empty_transcript = len(reindexed) == 0 and not full_transcript
    return ParsedTranscription(
        sarvam_job_id=sarvam_job_id,
        model=model,
        mode=mode,
        timestamp_granularity=timestamp_granularity,
        diarization_enabled=diarization_enabled,
        full_transcript=full_transcript,
        segments=reindexed,
        request_id=request_id,
        detected_language=detected_language,
        language_probability=language_probability,
        audio_duration_seconds=audio_duration_seconds,
        processing_latency_seconds=processing_latency_seconds,
        word_count=word_count,
        empty_transcript=empty_transcript,
    )


def _is_permanent_batch_failure(message: str | None) -> bool:
    if not message:
        return False
    lowered = message.lower()
    return any(keyword in lowered for keyword in _PERMANENT_BATCH_ERROR_KEYWORDS)


class SarvamTranscriptionService:
    """Wrapper over the official sarvamai SDK for Saaras V4 Batch transcription."""

    def __init__(
        self,
        settings: Settings,
        *,
        sdk_client: SarvamAI | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._settings = settings
        self._sdk_client = sdk_client
        self._http_client = http_client
        self._secrets = tuple(settings.secret_values())

    @property
    def model(self) -> str:
        return self._settings.sarvam_transcription_model

    @property
    def mode(self) -> str:
        return self._settings.sarvam_transcription_mode

    @property
    def timestamp_granularity(self) -> str:
        return self._settings.sarvam_timestamp_granularity

    @property
    def diarization_enabled(self) -> bool:
        return self._settings.sarvam_diarization_enabled

    @property
    def requested_language(self) -> str | None:
        return self._settings.sarvam_language_code

    def _get_client(self) -> SarvamAI:
        if self._sdk_client is not None:
            return self._sdk_client
        try:
            api_key = self._settings.require_sarvam_api_key()
        except ValueError as exc:
            raise TranscriptionError(
                str(exc),
                code="sarvam_not_configured",
                retryable=False,
            ) from None
        self._secrets = tuple(self._settings.secret_values())
        self._sdk_client = SarvamAI(
            api_subscription_key=api_key,
            timeout=self._settings.sarvam_http_timeout_seconds,
        )
        return self._sdk_client

    def create_batch_job(self, *, mime_type: str | None = None) -> str:
        """Initialize a Saaras V4 Batch STT job and return its remote job_id."""
        client = self._get_client()
        kwargs: dict[str, Any] = {
            "model": self._settings.sarvam_transcription_model,
            "mode": self._settings.sarvam_transcription_mode,
            "timestamp_granularity": self._settings.sarvam_timestamp_granularity,
            "with_diarization": self._settings.sarvam_diarization_enabled,
        }
        if self._settings.sarvam_language_code:
            kwargs["language_code"] = self._settings.sarvam_language_code
        else:
            kwargs["language_code"] = "unknown"
        if (
            self._settings.sarvam_diarization_enabled
            and self._settings.sarvam_num_speakers is not None
        ):
            kwargs["num_speakers"] = self._settings.sarvam_num_speakers
        if mime_type:
            codec = MIME_TO_SARVAM_CODEC.get(normalize_mime_type(mime_type))
            if codec:
                kwargs["input_audio_codec"] = codec

        try:
            job = client.speech_to_text_job.create_job(**kwargs)
        except SarvamApiError as exc:
            raise classify_sarvam_api_error(
                exc, operation="create_job", secrets=self._secrets
            ) from None
        except (httpx.HTTPError, OSError) as exc:
            raise TranscriptionError(
                f"Network error while creating Sarvam batch job ({type(exc).__name__}).",
                code="sarvam_network_error",
                retryable=True,
            ) from None

        job_id = getattr(job, "job_id", None)
        if not isinstance(job_id, str) or not job_id.strip():
            raise TranscriptionError(
                "Sarvam returned an invalid batch job response without job_id.",
                code="malformed_provider_response",
                retryable=False,
            )
        return job_id.strip()

    def upload_audio_file(
        self,
        *,
        job_id: str,
        file_path: Path,
        mime_type: str,
    ) -> str:
        """Stream an audio file directly to Sarvam's signed upload URL.

        Uses the recording's real Content-Type header instead of the SDK helper's
        hardcoded `audio/wav`.
        """
        if not file_path.is_file() or file_path.stat().st_size <= 0:
            raise TranscriptionError(
                "Audio file is missing or empty before Sarvam upload.",
                code="invalid_audio_file",
                retryable=False,
            )

        client = self._get_client()
        file_name = file_path.name
        try:
            upload_links = client.speech_to_text_job.get_upload_links(
                job_id=job_id, files=[file_name]
            )
        except SarvamApiError as exc:
            raise classify_sarvam_api_error(
                exc, operation="get_upload_links", secrets=self._secrets
            ) from None
        except (httpx.HTTPError, OSError) as exc:
            raise TranscriptionError(
                f"Network error while requesting Sarvam upload URL ({type(exc).__name__}).",
                code="sarvam_network_error",
                retryable=True,
            ) from None

        url_details = (upload_links.upload_urls or {}).get(file_name)
        upload_url = getattr(url_details, "file_url", None)
        if not isinstance(upload_url, str) or not upload_url.startswith(
            ("http://", "https://")
        ):
            raise TranscriptionError(
                "Sarvam returned an incomplete upload URL response.",
                code="malformed_provider_response",
                retryable=True,
            )

        normalized_mime = normalize_mime_type(mime_type)
        timeout = httpx.Timeout(
            self._settings.sarvam_upload_timeout_seconds,
            connect=min(15.0, self._settings.sarvam_upload_timeout_seconds),
        )
        owns_client = self._http_client is None
        http_client = (
            self._http_client
            if self._http_client is not None
            else httpx.Client(timeout=timeout, follow_redirects=True)
        )
        try:
            with file_path.open("rb") as audio_handle:
                response = http_client.put(
                    upload_url,
                    content=audio_handle,
                    headers={"Content-Type": normalized_mime},
                    timeout=timeout,
                )
        except (httpx.HTTPError, OSError) as exc:
            raise TranscriptionError(
                f"Network error while uploading audio to Sarvam ({type(exc).__name__}).",
                code="sarvam_upload_network_error",
                retryable=True,
            ) from None
        finally:
            if owns_client:
                http_client.close()

        if 200 <= response.status_code < 300:
            return file_name

        retry_after = parse_retry_after_seconds(response.headers)
        if response.status_code == 429:
            raise TranscriptionError(
                "Rate limited while uploading audio to Sarvam storage.",
                code="sarvam_upload_rate_limited",
                retryable=True,
                retry_after_seconds=retry_after,
                status_code=429,
            )
        if response.status_code >= 500:
            raise TranscriptionError(
                f"Sarvam storage upload failed with HTTP {response.status_code}.",
                code="sarvam_upload_server_error",
                retryable=True,
                status_code=response.status_code,
            )
        raise TranscriptionError(
            f"Sarvam storage upload rejected with HTTP {response.status_code}.",
            code="sarvam_upload_rejected",
            retryable=False,
            clear_remote_job=True,
            status_code=response.status_code,
        )

    def start_batch_job(self, job_id: str) -> Any:
        """Start processing a previously uploaded Sarvam batch job."""
        client = self._get_client()
        try:
            return client.speech_to_text_job.start(job_id=job_id)
        except SarvamApiError as exc:
            raise classify_sarvam_api_error(
                exc, operation="start", secrets=self._secrets
            ) from None
        except (httpx.HTTPError, OSError) as exc:
            raise TranscriptionError(
                f"Network error while starting Sarvam batch job ({type(exc).__name__}).",
                code="sarvam_network_error",
                retryable=True,
            ) from None

    def get_job_status(self, job_id: str) -> Any:
        """Fetch current status of a Sarvam batch job."""
        client = self._get_client()
        try:
            return client.speech_to_text_job.get_status(job_id)
        except SarvamApiError as exc:
            raise classify_sarvam_api_error(
                exc, operation="get_status", secrets=self._secrets
            ) from None
        except (httpx.HTTPError, OSError) as exc:
            raise TranscriptionError(
                f"Network error while checking Sarvam job status ({type(exc).__name__}).",
                code="sarvam_network_error",
                retryable=True,
            ) from None

    def raise_for_failed_status(self, status_response: Any) -> None:
        details: list[str] = []
        top_error = getattr(status_response, "error_message", None)
        if isinstance(top_error, str) and top_error.strip():
            details.append(_sanitize_provider_text(top_error, self._secrets))
        for item in getattr(status_response, "job_details", None) or []:
            item_err = getattr(item, "error_message", None)
            if isinstance(item_err, str) and item_err.strip():
                details.append(_sanitize_provider_text(item_err, self._secrets))
        combined = " | ".join(details) if details else "Batch transcription failed."
        permanent = _is_permanent_batch_failure(combined)
        raise TranscriptionError(
            f"Sarvam batch job failed: {combined}",
            code="sarvam_batch_failed",
            retryable=not permanent,
            clear_remote_job=not permanent,
        )

    def poll_until_complete(
        self,
        job_id: str,
        *,
        poll_interval_seconds: float | None = None,
        poll_timeout_seconds: float | None = None,
        on_tick: Callable[[], None] | None = None,
        stop_event: threading.Event | None = None,
    ) -> Any:
        """Poll a Sarvam batch job until Completed, Failed, timeout, or stop."""
        interval = (
            self._settings.sarvam_poll_interval_seconds
            if poll_interval_seconds is None
            else poll_interval_seconds
        )
        timeout = (
            self._settings.sarvam_poll_timeout_seconds
            if poll_timeout_seconds is None
            else poll_timeout_seconds
        )
        deadline = time.monotonic() + timeout

        while True:
            if on_tick is not None:
                on_tick()
            if stop_event is not None and stop_event.is_set():
                raise TranscriptionError(
                    "Worker shutdown requested while polling Sarvam batch job.",
                    code="worker_shutdown",
                    retryable=True,
                )

            status = self.get_job_status(job_id)
            raw_state = getattr(status, "job_state", None)
            state = str(raw_state).strip().lower() if raw_state is not None else ""

            if state == "completed":
                return status
            if state == "failed":
                self.raise_for_failed_status(status)

            if time.monotonic() >= deadline:
                raise TranscriptionError(
                    f"Sarvam batch job did not complete within {int(timeout)} seconds.",
                    code="sarvam_poll_timeout",
                    retryable=True,
                )

            if stop_event is not None:
                stop_event.wait(interval)
            else:
                time.sleep(interval)

    def download_and_parse_output(
        self,
        *,
        job_id: str,
        status_response: Any,
    ) -> ParsedTranscription:
        """Download the completed Sarvam batch JSON output and validate it."""
        job_details = getattr(status_response, "job_details", None) or []
        output_file: str | None = None
        failed_detail: str | None = None

        for detail in job_details:
            state = str(getattr(detail, "state", "") or "").strip().lower()
            outputs = getattr(detail, "outputs", None) or []
            if state == "success" and outputs:
                candidate = getattr(outputs[0], "file_name", None)
                if isinstance(candidate, str) and candidate.strip():
                    output_file = candidate.strip()
                    break
            elif state and state != "success":
                err = getattr(detail, "error_message", None)
                if isinstance(err, str) and err.strip():
                    failed_detail = _sanitize_provider_text(err, self._secrets)

        if output_file is None:
            if failed_detail:
                permanent = _is_permanent_batch_failure(failed_detail)
                raise TranscriptionError(
                    f"Sarvam failed to transcribe file: {failed_detail}",
                    code="sarvam_batch_failed",
                    retryable=not permanent,
                    clear_remote_job=not permanent,
                )
            raise TranscriptionError(
                "Sarvam batch job completed without an output file.",
                code="malformed_provider_response",
                retryable=False,
            )

        client = self._get_client()
        try:
            download_links = client.speech_to_text_job.get_download_links(
                job_id=job_id, files=[output_file]
            )
        except SarvamApiError as exc:
            raise classify_sarvam_api_error(
                exc, operation="get_download_links", secrets=self._secrets
            ) from None
        except (httpx.HTTPError, OSError) as exc:
            raise TranscriptionError(
                f"Network error while requesting Sarvam download URL ({type(exc).__name__}).",
                code="sarvam_network_error",
                retryable=True,
            ) from None

        url_details = (download_links.download_urls or {}).get(output_file)
        download_url = getattr(url_details, "file_url", None)
        if not isinstance(download_url, str) or not download_url.startswith(
            ("http://", "https://")
        ):
            raise TranscriptionError(
                "Sarvam returned an incomplete download URL response.",
                code="malformed_provider_response",
                retryable=True,
            )

        timeout = httpx.Timeout(
            self._settings.sarvam_download_timeout_seconds,
            connect=min(15.0, self._settings.sarvam_download_timeout_seconds),
        )
        owns_client = self._http_client is None
        http_client = (
            self._http_client
            if self._http_client is not None
            else httpx.Client(timeout=timeout, follow_redirects=True)
        )
        try:
            with http_client.stream("GET", download_url, timeout=timeout) as response:
                if response.status_code == 429:
                    raise TranscriptionError(
                        "Rate limited while downloading Sarvam transcript output.",
                        code="sarvam_download_rate_limited",
                        retryable=True,
                        retry_after_seconds=parse_retry_after_seconds(response.headers),
                        status_code=429,
                    )
                if response.status_code >= 500:
                    raise TranscriptionError(
                        f"Sarvam output download failed with HTTP {response.status_code}.",
                        code="sarvam_download_server_error",
                        retryable=True,
                        status_code=response.status_code,
                    )
                if response.status_code >= 400:
                    raise TranscriptionError(
                        f"Sarvam output download rejected with HTTP {response.status_code}.",
                        code="sarvam_download_rejected",
                        retryable=False,
                        status_code=response.status_code,
                    )

                chunks: list[bytes] = []
                total_bytes = 0
                for chunk in response.iter_bytes(chunk_size=65_536):
                    if not chunk:
                        continue
                    total_bytes += len(chunk)
                    if total_bytes > MAX_TRANSCRIPT_JSON_BYTES:
                        raise TranscriptionError(
                            "Sarvam transcript output exceeds maximum supported size.",
                            code="malformed_provider_response",
                            retryable=False,
                        )
                    chunks.append(chunk)
        except TranscriptionError:
            raise
        except (httpx.HTTPError, OSError) as exc:
            raise TranscriptionError(
                f"Network error while downloading Sarvam output ({type(exc).__name__}).",
                code="sarvam_download_network_error",
                retryable=True,
            ) from None
        finally:
            if owns_client:
                http_client.close()

        raw_bytes = b"".join(chunks)
        if not raw_bytes:
            raise TranscriptionError(
                "Sarvam returned an empty transcript output file.",
                code="malformed_provider_response",
                retryable=False,
            )

        try:
            payload = json.loads(raw_bytes.decode("utf-8"))
        except UnicodeDecodeError, json.JSONDecodeError:
            raise TranscriptionError(
                "Sarvam returned malformed UTF-8 or JSON transcript output.",
                code="malformed_provider_response",
                retryable=False,
            ) from None

        return parse_sarvam_transcript_payload(
            payload,
            sarvam_job_id=job_id,
            model=self._settings.sarvam_transcription_model,
            mode=self._settings.sarvam_transcription_mode,
            timestamp_granularity=self._settings.sarvam_timestamp_granularity,
            diarization_enabled=self._settings.sarvam_diarization_enabled,
            requested_language=self._settings.sarvam_language_code,
        )
