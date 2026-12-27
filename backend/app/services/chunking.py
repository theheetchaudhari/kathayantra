"""Deterministic, token-budget-aware transcript chunking with contextual overlap."""

from __future__ import annotations

import math
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.db.models import TranscriptSegment

# Approximate formatting overhead per rendered segment line (UUID, index, speaker, time).
_SEGMENT_METADATA_OVERHEAD_TOKENS = 28


@dataclass(frozen=True, slots=True)
class SegmentSnapshot:
    """Immutable snapshot of a persisted public.transcript_segments row."""

    id: uuid.UUID
    segment_index: int
    start_ms: int
    end_ms: int
    text: str
    speaker_label: str | None = None
    language: str | None = None

    @classmethod
    def from_orm(cls, segment: TranscriptSegment) -> SegmentSnapshot:
        return cls(
            id=segment.id,
            segment_index=segment.segment_index,
            start_ms=segment.start_ms,
            end_ms=segment.end_ms,
            text=segment.text,
            speaker_label=segment.speaker_label,
            language=segment.language,
        )


@dataclass(frozen=True, slots=True)
class TranscriptChunk:
    """A contiguous transcript chunk referencing authoritative segment UUIDs."""

    chunk_index: int
    core_segment_ids: tuple[str, ...]
    overlap_segment_ids: tuple[str, ...]
    start_segment_index: int
    end_segment_index: int
    start_ms: int
    end_ms: int
    estimated_tokens: int

    @property
    def all_segment_ids(self) -> tuple[str, ...]:
        """Return ordered overlap segment IDs followed by core segment IDs."""
        return self.overlap_segment_ids + self.core_segment_ids

    def to_payload_dict(self) -> dict[str, Any]:
        return {
            "chunk_index": self.chunk_index,
            "core_segment_ids": list(self.core_segment_ids),
            "overlap_segment_ids": list(self.overlap_segment_ids),
            "start_segment_index": self.start_segment_index,
            "end_segment_index": self.end_segment_index,
            "start_ms": self.start_ms,
            "end_ms": self.end_ms,
            "estimated_tokens": self.estimated_tokens,
        }

    @classmethod
    def from_payload_dict(cls, data: Mapping[str, Any]) -> TranscriptChunk:
        core_raw = data.get("core_segment_ids")
        overlap_raw = data.get("overlap_segment_ids", ())
        if not isinstance(core_raw, list) or not all(
            isinstance(x, str) and x.strip() for x in core_raw
        ):
            raise ValueError("Chunk payload is missing valid core_segment_ids.")
        if not isinstance(overlap_raw, (list, tuple)) or not all(
            isinstance(x, str) and x.strip() for x in overlap_raw
        ):
            raise ValueError("Chunk payload contains invalid overlap_segment_ids.")

        return cls(
            chunk_index=int(data["chunk_index"]),
            core_segment_ids=tuple(core_raw),
            overlap_segment_ids=tuple(overlap_raw),
            start_segment_index=int(data["start_segment_index"]),
            end_segment_index=int(data["end_segment_index"]),
            start_ms=int(data["start_ms"]),
            end_ms=int(data["end_ms"]),
            estimated_tokens=int(data["estimated_tokens"]),
        )


def estimate_text_tokens(text: str) -> int:
    """Estimate token count conservatively across English and Indic scripts.

    ASCII text averages ~4 chars/token; Indic/Unicode scripts typically use
    significantly more tokens per character, so non-ASCII chars are weighted
    more heavily to stay safely within context limits.
    """
    if not text:
        return 0
    ascii_chars = 0
    non_ascii_chars = 0
    for ch in text:
        if ch.isspace():
            continue
        if ord(ch) < 128:
            ascii_chars += 1
        else:
            non_ascii_chars += 1
    estimated = (ascii_chars / 4.0) + (non_ascii_chars / 1.5)
    return max(1, math.ceil(estimated))


def estimate_segment_tokens(segment: SegmentSnapshot) -> int:
    """Estimate total tokens for one formatted transcript segment line."""
    return estimate_text_tokens(segment.text) + _SEGMENT_METADATA_OVERHEAD_TOKENS


def format_timestamp_ms(ms: int) -> str:
    """Format milliseconds as MM:SS or HH:MM:SS for read-only LLM context."""
    total_seconds = max(0, ms // 1000)
    hours, rem = divmod(total_seconds, 3600)
    minutes, seconds = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def build_transcript_chunks(
    segments: Sequence[SegmentSnapshot],
    *,
    max_tokens: int = 3000,
    overlap_tokens: int = 300,
) -> tuple[TranscriptChunk, ...]:
    """Split ordered transcript segments into token-budgeted chunks with overlap.

    Guarantees:
    - Segments are ordered deterministically by `(segment_index, start_ms, str(id))`.
    - Segment boundaries are never cut mid-segment.
    - Every segment belongs to `core_segment_ids` of exactly ONE chunk.
    - Preceding context segments up to `overlap_tokens` are attached as
      `overlap_segment_ids` on subsequent chunks.
    - Oversized single segments still form a valid single-segment chunk.
    """
    if max_tokens <= 0:
        raise ValueError("max_tokens must be > 0.")
    if overlap_tokens < 0 or overlap_tokens >= max_tokens:
        raise ValueError(
            "overlap_tokens must satisfy 0 <= overlap_tokens < max_tokens."
        )

    if not segments:
        return ()

    ordered = sorted(segments, key=lambda s: (s.segment_index, s.start_ms, str(s.id)))
    token_counts = [estimate_segment_tokens(seg) for seg in ordered]

    # Step 1: Partition into non-overlapping core slices respecting max_tokens.
    core_slices: list[tuple[int, int]] = []
    start = 0
    total = len(ordered)
    while start < total:
        # Reserve overlap budget for chunks after the first so total prompt stays <= max_tokens.
        budget = max_tokens if not core_slices else max(1, max_tokens - overlap_tokens)
        used = 0
        end = start
        while end < total:
            seg_tokens = token_counts[end]
            if end > start and used + seg_tokens > budget:
                break
            used += seg_tokens
            end += 1
        core_slices.append((start, end))
        start = end

    # Step 2: Attach trailing overlap segments from the immediately preceding chunk.
    chunks: list[TranscriptChunk] = []
    for chunk_index, (core_start, core_end) in enumerate(core_slices):
        overlap_indices: list[int] = []
        overlap_used = 0
        if chunk_index > 0 and overlap_tokens > 0:
            prev_core_start, prev_core_end = core_slices[chunk_index - 1]
            cursor = prev_core_end - 1
            while cursor >= prev_core_start:
                seg_tokens = token_counts[cursor]
                if overlap_used + seg_tokens > overlap_tokens:
                    break
                overlap_indices.append(cursor)
                overlap_used += seg_tokens
                cursor -= 1
            overlap_indices.reverse()

        core_segs = ordered[core_start:core_end]
        overlap_segs = [ordered[idx] for idx in overlap_indices]
        core_tokens = sum(token_counts[idx] for idx in range(core_start, core_end))

        first_seg = overlap_segs[0] if overlap_segs else core_segs[0]
        last_seg = core_segs[-1]

        chunks.append(
            TranscriptChunk(
                chunk_index=chunk_index,
                core_segment_ids=tuple(str(seg.id) for seg in core_segs),
                overlap_segment_ids=tuple(str(seg.id) for seg in overlap_segs),
                start_segment_index=first_seg.segment_index,
                end_segment_index=last_seg.segment_index,
                start_ms=first_seg.start_ms,
                end_ms=last_seg.end_ms,
                estimated_tokens=overlap_used + core_tokens,
            )
        )

    return tuple(chunks)


def format_chunk_for_prompt_with_aliases(
    chunk: TranscriptChunk,
    segments_by_id: Mapping[str, SegmentSnapshot],
) -> tuple[str, dict[str, str]]:
    """Render a chunk using compact segment aliases (`S0`, `S1`, ...) and return the map.

    Using short aliases instead of raw 36-character UUIDs reduces prompt tokens and
    prevents LLM character-transposition errors when citing `evidence_segment_ids`.
    """
    lines: list[str] = []
    alias_to_uuid: dict[str, str] = {}

    def _render_line(alias: str, segment: SegmentSnapshot, *, is_overlap: bool) -> str:
        role_tag = "CONTEXT_OVERLAP" if is_overlap else "SEGMENT"
        speaker = segment.speaker_label or "unknown"
        start_ts = format_timestamp_ms(segment.start_ms)
        end_ts = format_timestamp_ms(segment.end_ms)
        lang_part = f" lang={segment.language}" if segment.language else ""
        return (
            f"[{role_tag} segment_id={alias} idx={segment.segment_index} "
            f"time={start_ts}-{end_ts} speaker={speaker}{lang_part}] {segment.text}"
        )

    counter = 0
    for seg_id in chunk.overlap_segment_ids:
        seg = segments_by_id.get(seg_id)
        if seg is None:
            raise ValueError(
                f"Overlap segment ID '{seg_id}' not found in recording transcript."
            )
        alias = f"S{counter}"
        counter += 1
        alias_to_uuid[alias] = str(seg.id)
        lines.append(_render_line(alias, seg, is_overlap=True))

    for seg_id in chunk.core_segment_ids:
        seg = segments_by_id.get(seg_id)
        if seg is None:
            raise ValueError(
                f"Core segment ID '{seg_id}' not found in recording transcript."
            )
        alias = f"S{counter}"
        counter += 1
        alias_to_uuid[alias] = str(seg.id)
        lines.append(_render_line(alias, seg, is_overlap=False))

    return "\n".join(lines), alias_to_uuid


def resolve_segment_aliases(
    payload: Any,
    alias_to_uuid: Mapping[str, str],
) -> Any:
    """Resolve short aliases (`S0`, `S1`, ...) back to canonical segment UUIDs.

    Any unrecognized string is preserved as-is so downstream deterministic
    validation drops and counts it explicitly.
    """
    alias_lower = {k.lower(): v for k, v in alias_to_uuid.items()}

    def _map_id(raw_id: str) -> str:
        cleaned = raw_id.strip()
        return alias_lower.get(cleaned.lower(), cleaned)

    resolved = payload.model_copy(deep=True)
    for topic in resolved.topics:
        topic.evidence_segment_ids = [
            _map_id(seg_id) for seg_id in topic.evidence_segment_ids
        ]
    for item in resolved.knowledge_items:
        item.evidence_segment_ids = [
            _map_id(seg_id) for seg_id in item.evidence_segment_ids
        ]
    return resolved


def format_chunk_for_prompt(
    chunk: TranscriptChunk,
    segments_by_id: Mapping[str, SegmentSnapshot],
) -> str:
    """Render a chunk's segments into a structured, ID-tagged prompt block."""
    lines: list[str] = []

    def _render_line(segment: SegmentSnapshot, *, is_overlap: bool) -> str:
        role_tag = "CONTEXT_OVERLAP" if is_overlap else "SEGMENT"
        speaker = segment.speaker_label or "unknown"
        start_ts = format_timestamp_ms(segment.start_ms)
        end_ts = format_timestamp_ms(segment.end_ms)
        lang_part = f" lang={segment.language}" if segment.language else ""
        return (
            f"[{role_tag} segment_id={segment.id} idx={segment.segment_index} "
            f"time={start_ts}-{end_ts} speaker={speaker}{lang_part}] {segment.text}"
        )

    for seg_id in chunk.overlap_segment_ids:
        seg = segments_by_id.get(seg_id)
        if seg is None:
            raise ValueError(
                f"Overlap segment ID '{seg_id}' not found in recording transcript."
            )
        lines.append(_render_line(seg, is_overlap=True))

    for seg_id in chunk.core_segment_ids:
        seg = segments_by_id.get(seg_id)
        if seg is None:
            raise ValueError(
                f"Core segment ID '{seg_id}' not found in recording transcript."
            )
        lines.append(_render_line(seg, is_overlap=False))

    return "\n".join(lines)
