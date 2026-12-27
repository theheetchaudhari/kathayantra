"""Unit tests for deterministic transcript chunking and prompt rendering."""

from __future__ import annotations

import itertools
import uuid

import pytest

from app.services.chunking import (
    SegmentSnapshot,
    TranscriptChunk,
    build_transcript_chunks,
    estimate_text_tokens,
    format_chunk_for_prompt,
    format_chunk_for_prompt_with_aliases,
    format_timestamp_ms,
    resolve_segment_aliases,
)


def _seg(
    idx: int, text: str, *, start_ms: int | None = None, speaker: str | None = None
) -> SegmentSnapshot:
    start = idx * 5000 if start_ms is None else start_ms
    return SegmentSnapshot(
        id=uuid.uuid4(),
        segment_index=idx,
        start_ms=start,
        end_ms=start + 4000,
        text=text,
        speaker_label=speaker,
        language="en-IN",
    )


def test_estimate_text_tokens_weights_indic_higher_than_ascii() -> None:
    ascii_text = "hello world " * 5
    indic_text = "नमस्ते दुनिया " * 5
    assert estimate_text_tokens("") == 0
    assert estimate_text_tokens(indic_text) > estimate_text_tokens(ascii_text)


def test_format_timestamp_ms() -> None:
    assert format_timestamp_ms(0) == "00:00"
    assert format_timestamp_ms(65_000) == "01:05"
    assert format_timestamp_ms(3_661_000) == "01:01:01"


def test_build_transcript_chunks_empty_and_validation() -> None:
    assert build_transcript_chunks([]) == ()
    with pytest.raises(ValueError, match="max_tokens"):
        build_transcript_chunks([], max_tokens=0)
    with pytest.raises(ValueError, match="overlap_tokens"):
        build_transcript_chunks([], max_tokens=100, overlap_tokens=100)


def test_build_transcript_chunks_single_chunk_no_overlap() -> None:
    segments = [_seg(1, "Second line."), _seg(0, "First line.")]
    chunks = build_transcript_chunks(segments, max_tokens=500, overlap_tokens=50)
    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.chunk_index == 0
    assert chunk.overlap_segment_ids == ()
    # Sorted deterministically by segment_index even if input was unsorted
    assert chunk.core_segment_ids == (str(segments[1].id), str(segments[0].id))
    assert chunk.start_segment_index == 0
    assert chunk.end_segment_index == 1


def test_build_transcript_chunks_multi_chunk_covers_every_segment_once_with_overlap() -> (
    None
):
    segments = [
        _seg(i, f"Discussion point number {i} covering API design and testing details.")
        for i in range(12)
    ]
    chunks = build_transcript_chunks(segments, max_tokens=160, overlap_tokens=55)
    assert len(chunks) >= 3

    # Every segment must appear in core_segment_ids of EXACTLY ONE chunk.
    all_core = [sid for c in chunks for sid in c.core_segment_ids]
    assert len(all_core) == len(segments)
    assert all_core == [str(s.id) for s in segments]

    # Subsequent chunks carry preceding overlap from the prior chunk.
    assert chunks[0].overlap_segment_ids == ()
    assert any(len(c.overlap_segment_ids) > 0 for c in chunks[1:])
    for prev, curr in itertools.pairwise(chunks):
        if curr.overlap_segment_ids:
            assert set(curr.overlap_segment_ids).issubset(set(prev.core_segment_ids))

    # Payload round-trip preserves exact structure.
    round_tripped = TranscriptChunk.from_payload_dict(chunks[1].to_payload_dict())
    assert round_tripped == chunks[1]


def test_build_transcript_chunks_handles_oversized_single_segment() -> None:
    huge = _seg(0, "word " * 800)
    tail = _seg(1, "Short closing remark.")
    chunks = build_transcript_chunks([huge, tail], max_tokens=150, overlap_tokens=30)
    assert len(chunks) == 2
    assert chunks[0].core_segment_ids == (str(huge.id),)
    assert chunks[1].core_segment_ids == (str(tail.id),)
    # Huge segment exceeds overlap budget, so overlap stays cleanly empty.
    assert chunks[1].overlap_segment_ids == ()


def test_format_chunk_for_prompt_tags_overlap_and_rejects_foreign_segment() -> None:
    s0 = _seg(0, "Previous context.", speaker="SPEAKER_00")
    s1 = _seg(1, "Main decision made.", speaker="SPEAKER_01")
    chunk = TranscriptChunk(
        chunk_index=1,
        overlap_segment_ids=(str(s0.id),),
        core_segment_ids=(str(s1.id),),
        start_segment_index=0,
        end_segment_index=1,
        start_ms=0,
        end_ms=9000,
        estimated_tokens=80,
    )
    rendered = format_chunk_for_prompt(chunk, {str(s0.id): s0, str(s1.id): s1})
    assert f"[CONTEXT_OVERLAP segment_id={s0.id} idx=0" in rendered
    assert "speaker=SPEAKER_00" in rendered
    assert f"[SEGMENT segment_id={s1.id} idx=1" in rendered
    assert "speaker=SPEAKER_01" in rendered

    with pytest.raises(ValueError, match="not found"):
        format_chunk_for_prompt(chunk, {str(s1.id): s1})


def test_format_chunk_with_aliases_and_resolve_roundtrip() -> None:
    from app.services.knowledge_prompts import (
        ChunkExtractionPayload,
        ExtractedItemCandidate,
        ExtractedTopicCandidate,
    )

    s0 = _seg(0, "Overlap line.", speaker="SPEAKER_00")
    s1 = _seg(1, "Decision line.", speaker="SPEAKER_01")
    chunk = TranscriptChunk(
        chunk_index=1,
        overlap_segment_ids=(str(s0.id),),
        core_segment_ids=(str(s1.id),),
        start_segment_index=0,
        end_segment_index=1,
        start_ms=0,
        end_ms=9000,
        estimated_tokens=80,
    )
    rendered, alias_map = format_chunk_for_prompt_with_aliases(
        chunk, {str(s0.id): s0, str(s1.id): s1}
    )
    assert "[CONTEXT_OVERLAP segment_id=S0" in rendered
    assert "[SEGMENT segment_id=S1" in rendered
    assert alias_map == {"S0": str(s0.id), "S1": str(s1.id)}

    payload = ChunkExtractionPayload(
        chunk_overview="Overview",
        topics=[
            ExtractedTopicCandidate(
                temp_id="c1_t1",
                title="Topic",
                evidence_segment_ids=["S0", "S99"],
            )
        ],
        knowledge_items=[
            ExtractedItemCandidate(
                item_type="decision",
                topic_temp_id="c1_t1",
                content="Decision",
                evidence_segment_ids=["s1", "bogus"],
            )
        ],
    )
    resolved = resolve_segment_aliases(payload, alias_map)
    assert resolved.topics[0].evidence_segment_ids == [str(s0.id), "S99"]
    assert resolved.knowledge_items[0].evidence_segment_ids == [str(s1.id), "bogus"]
    # Original object is not mutated.
    assert payload.topics[0].evidence_segment_ids == ["S0", "S99"]
