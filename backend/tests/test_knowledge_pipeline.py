"""Unit tests for deterministic evidence validation and Phase 6 worker handlers."""

from __future__ import annotations

import threading
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

from app.core.config import Settings
from app.db.models import ProcessingJob, Recording, TranscriptSegment
from app.services.chunking import SegmentSnapshot
from app.services.knowledge import (
    KnowledgeLeaseLostError,
    validate_and_normalize_knowledge,
)
from app.services.knowledge_prompts import (
    EXTRACTION_PROMPT_VERSION,
    MERGE_PROMPT_VERSION,
    ChunkExtractionPayload,
    ExtractedItemCandidate,
    ExtractedTopicCandidate,
    MergedKnowledgePayload,
)
from app.services.sarvam_knowledge import KnowledgeCallResult, KnowledgeGenerationError
from app.worker.handlers import JobContext, JobExecutionResult, JobHandlerError
from app.worker.knowledge_handlers import (
    ChunkingJobHandler,
    ExtractionJobHandler,
    MergingJobHandler,
    ValidationJobHandler,
)


def _make_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "sarvam_api_key": "sk_test_phase6_secret",
        "sarvam_knowledge_model": "sarvam-105b",
        "knowledge_chunk_max_tokens": 300,
        "knowledge_chunk_overlap_tokens": 50,
    }
    base.update(overrides)
    return Settings(**base)


def _make_context(
    rec_id: uuid.UUID, job_id: uuid.UUID, patched: list[dict[str, object]] | None = None
) -> JobContext:
    return JobContext(
        worker_id="worker-p6",
        job_id=job_id,
        recording_id=rec_id,
        attempt=1,
        stop_event=threading.Event(),
        _payload_patch_fn=(
            (lambda patch, _rm, _m: patched.append(patch) or True)
            if patched is not None
            else (lambda _p, _rm, _m: True)
        ),
    )


def _make_orm_segments(rec_id: uuid.UUID, count: int = 3) -> list[TranscriptSegment]:
    rows: list[TranscriptSegment] = []
    for i in range(count):
        rows.append(
            TranscriptSegment(
                id=uuid.uuid4(),
                recording_id=rec_id,
                segment_index=i,
                speaker_label=f"SPEAKER_0{i % 2}",
                start_ms=i * 5000,
                end_ms=i * 5000 + 4000,
                text=f"Segment {i} discussing concrete roadmap item and decision {i}.",
                language="en-IN",
            )
        )
    return rows


def test_validate_rejects_cross_recording_ids_unsupported_items_cycles_and_dedups() -> (
    None
):
    s0 = SegmentSnapshot(
        id=uuid.uuid4(), segment_index=0, start_ms=0, end_ms=4000, text="Kickoff."
    )
    s1 = SegmentSnapshot(
        id=uuid.uuid4(),
        segment_index=1,
        start_ms=4000,
        end_ms=9000,
        text="Use Postgres.",
    )
    foreign_seg_id = str(uuid.uuid4())  # belongs to another tenant/recording

    merged = MergedKnowledgePayload(
        overview="  Architecture review summary.  ",
        topics=[
            ExtractedTopicCandidate(
                temp_id="t1",
                parent_temp_id="t1",  # self-parent -> detached to root
                title="Database",
                summary="Queue choice",
                order_index=0,
                evidence_segment_ids=[str(s1.id), foreign_seg_id, "not-a-uuid"],
            ),
            ExtractedTopicCandidate(
                temp_id="t_empty",
                parent_temp_id="t1",
                title="Unsupported Leaf",
                evidence_segment_ids=[foreign_seg_id],  # no valid evidence -> dropped
            ),
            ExtractedTopicCandidate(
                temp_id="t_cycle_a",
                parent_temp_id="t_cycle_b",
                title="Cycle A",
                evidence_segment_ids=[str(s0.id)],
            ),
            ExtractedTopicCandidate(
                temp_id="t_cycle_b",
                parent_temp_id="t_cycle_a",
                title="Cycle B",
                evidence_segment_ids=[str(s1.id)],
            ),
        ],
        knowledge_items=[
            ExtractedItemCandidate(
                item_type="decision",
                topic_temp_id="t1",
                content="Use PostgreSQL job queue.",
                confidence=0.85,
                evidence_segment_ids=[str(s1.id), foreign_seg_id],
            ),
            ExtractedItemCandidate(
                item_type="decision",
                topic_temp_id="t_empty",  # topic pruned -> unlinked safely
                content="  use postgresql job queue  ",  # duplicate -> merged!
                confidence=0.9549,
                evidence_segment_ids=[str(s0.id)],
            ),
            ExtractedItemCandidate(
                item_type="fact",
                topic_temp_id="t1",
                content="Hallucinated claim with foreign evidence only.",
                confidence=0.9,
                evidence_segment_ids=[foreign_seg_id],  # MUST be dropped
            ),
            ExtractedItemCandidate(
                item_type="action_item",
                topic_temp_id="t_nonexistent",
                content="Ship Phase 6 validation.",
                confidence=1.4,  # clamped to 1.000
                evidence_segment_ids=[str(s0.id)],
            ),
            ExtractedItemCandidate(
                item_type="question",
                topic_temp_id=None,
                content="How to tune chunk overlap?",
                confidence=float("nan"),  # sanitized to None
                evidence_segment_ids=[str(s1.id)],
            ),
        ],
    )

    bundle = validate_and_normalize_knowledge(merged, [s0, s1])
    assert bundle.overview == "Architecture review summary."

    topic_ids = {t.temp_id for t in bundle.topics}
    assert "t1" in topic_ids
    assert "t_empty" not in topic_ids
    assert "t_cycle_a" in topic_ids
    assert "t_cycle_b" in topic_ids
    # Ensure no self-parent or cycle survived
    t_map = {t.temp_id: t for t in bundle.topics}
    assert t_map["t1"].parent_temp_id is None
    assert not (
        t_map["t_cycle_a"].parent_temp_id == "t_cycle_b"
        and t_map["t_cycle_b"].parent_temp_id == "t_cycle_a"
    )
    assert t_map["t1"].evidence_segment_ids == (str(s1.id),)

    # Hallucinated item dropped; duplicate decision merged with union of evidence
    assert len(bundle.knowledge_items) == 3
    decision = next(i for i in bundle.knowledge_items if i.item_type == "decision")
    assert decision.evidence_segment_ids == (str(s0.id), str(s1.id))
    assert decision.confidence == Decimal("0.955")

    action = next(i for i in bundle.knowledge_items if i.item_type == "action_item")
    assert action.topic_temp_id is None
    assert action.confidence == Decimal("1.000")

    question = next(i for i in bundle.knowledge_items if i.item_type == "question")
    assert question.confidence is None

    # Every persisted evidence ID strictly belongs to this recording
    allowed = {str(s0.id), str(s1.id)}
    for t in bundle.topics:
        assert set(t.evidence_segment_ids).issubset(allowed)
    for item in bundle.knowledge_items:
        assert set(item.evidence_segment_ids).issubset(allowed)
        assert len(item.evidence_segment_ids) >= 1

    assert bundle.metrics.dropped_invalid_evidence_refs >= 5
    assert bundle.metrics.dropped_unsupported_items == 1
    assert bundle.metrics.dropped_empty_topics == 1
    assert bundle.metrics.deduped_items == 1
    assert bundle.metrics.dropped_cycle_topics >= 1


def test_chunking_handler_enqueues_extraction_and_handles_empty_transcript() -> None:
    rec = Recording(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Demo",
        storage_path="u/r/a.mp3",
        original_filename="a.mp3",
        mime_type="audio/mpeg",
        status="processing",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    job = ProcessingJob(
        id=uuid.uuid4(),
        recording_id=rec.id,
        stage="chunking",
        status="running",
        attempts=1,
        max_attempts=3,
        locked_by="worker-p6",
        idempotency_key=f"{rec.id}:chunking:1",
    )
    handler = ChunkingJobHandler(settings=_make_settings())

    # Case 1: Empty transcript completes without enqueueing extraction
    session_empty = MagicMock()
    session_empty.get.return_value = rec
    with (
        patch(
            "app.worker.knowledge_handlers._load_recording_segments",
            return_value=(),
        ),
        patch(
            "app.worker.knowledge_handlers.complete_job_and_enqueue_next",
            return_value=(job, None),
        ) as mock_done,
    ):
        res = handler(session_empty, job, _make_context(rec.id, job.id))
    assert res == JobExecutionResult(
        mark_recording_completed=True, already_finalized=True
    )
    assert mock_done.call_args.kwargs["mark_recording_completed"] is True
    assert "next_stage" not in mock_done.call_args.kwargs

    # Case 2: Non-empty transcript enqueues extraction with prompt version & model
    segs = tuple(SegmentSnapshot.from_orm(s) for s in _make_orm_segments(rec.id, 3))
    session_full = MagicMock()
    session_full.get.return_value = rec
    with (
        patch(
            "app.worker.knowledge_handlers._load_recording_segments",
            return_value=segs,
        ),
        patch(
            "app.worker.knowledge_handlers.complete_job_and_enqueue_next",
            return_value=(job, MagicMock()),
        ) as mock_done,
    ):
        res = handler(session_full, job, _make_context(rec.id, job.id))
    assert res == JobExecutionResult(
        mark_recording_completed=False, already_finalized=True
    )
    assert mock_done.call_args.kwargs["next_stage"] == "extraction"
    assert (
        mock_done.call_args.kwargs["next_stage_prompt_version"]
        == EXTRACTION_PROMPT_VERSION
    )
    assert mock_done.call_args.kwargs["next_stage_model_name"] == "sarvam-105b"


def test_extraction_handler_reuses_cached_chunks_on_retry_and_logs_usage() -> None:
    rec = Recording(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Multi-chunk Lecture",
        storage_path="u/r/l.mp3",
        original_filename="l.mp3",
        mime_type="audio/mpeg",
        detected_language="en-IN",
        status="processing",
    )
    segs = tuple(SegmentSnapshot.from_orm(s) for s in _make_orm_segments(rec.id, 2))
    chunking_job = ProcessingJob(
        id=uuid.uuid4(),
        recording_id=rec.id,
        stage="chunking",
        status="completed",
        idempotency_key=f"{rec.id}:chunking:1",
        payload={
            "chunks": [
                {
                    "chunk_index": 0,
                    "core_segment_ids": [str(segs[0].id)],
                    "overlap_segment_ids": [],
                    "start_segment_index": 0,
                    "end_segment_index": 0,
                    "start_ms": 0,
                    "end_ms": 4000,
                    "estimated_tokens": 50,
                },
                {
                    "chunk_index": 1,
                    "core_segment_ids": [str(segs[1].id)],
                    "overlap_segment_ids": [str(segs[0].id)],
                    "start_segment_index": 0,
                    "end_segment_index": 1,
                    "start_ms": 0,
                    "end_ms": 9000,
                    "estimated_tokens": 80,
                },
            ]
        },
    )
    # Chunk 0 is already cached with current prompt_version & model -> must be skipped!
    extraction_job = ProcessingJob(
        id=uuid.uuid4(),
        recording_id=rec.id,
        stage="extraction",
        status="running",
        attempts=2,
        max_attempts=3,
        locked_by="worker-p6",
        idempotency_key=f"{rec.id}:extraction:1",
        payload={
            "chunk_results": {
                "0": {
                    "chunk_index": 0,
                    "prompt_version": EXTRACTION_PROMPT_VERSION,
                    "model": "sarvam-105b",
                    "input_tokens": 100,
                    "output_tokens": 40,
                    "output": {
                        "chunk_overview": "Cached chunk 0",
                        "topics": [],
                        "knowledge_items": [],
                    },
                }
            }
        },
    )

    sarvam = MagicMock()
    sarvam.model = "sarvam-105b"
    sarvam.extract_chunk_knowledge.return_value = KnowledgeCallResult(
        payload=ChunkExtractionPayload(
            chunk_overview="Fresh chunk 1",
            topics=[],
            knowledge_items=[],
        ),
        model="sarvam-105b",
        prompt_version=EXTRACTION_PROMPT_VERSION,
        input_tokens=150,
        output_tokens=60,
    )

    patched: list[dict[str, object]] = []
    usage_session = MagicMock()
    session = MagicMock()
    session.get.return_value = rec
    handler = ExtractionJobHandler(
        settings=_make_settings(),
        knowledge_service=sarvam,
        session_factory=MagicMock(return_value=usage_session),
    )

    with (
        patch(
            "app.worker.knowledge_handlers._load_stage_job",
            return_value=chunking_job,
        ),
        patch(
            "app.worker.knowledge_handlers._load_recording_segments",
            return_value=segs,
        ),
        patch(
            "app.worker.knowledge_handlers.complete_job_and_enqueue_next",
            return_value=(extraction_job, MagicMock()),
        ) as mock_done,
    ):
        res = handler(
            session, extraction_job, _make_context(rec.id, extraction_job.id, patched)
        )

    assert res == JobExecutionResult(
        mark_recording_completed=False, already_finalized=True
    )
    # Only chunk 1 was called!
    assert sarvam.extract_chunk_knowledge.call_count == 1
    assert sarvam.extract_chunk_knowledge.call_args.kwargs["chunk_index"] == 1
    assert mock_done.call_args.kwargs["next_stage"] == "merging"
    payload_sent = mock_done.call_args.kwargs["payload_patch"]
    assert payload_sent["cache_hits"] == 1
    assert payload_sent["total_input_tokens"] == 250
    assert payload_sent["total_output_tokens"] == 100
    usage_session.commit.assert_called_once()


def test_extraction_handler_propagates_retry_after_on_provider_error() -> None:
    rec = Recording(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Lecture",
        storage_path="u/r/l.mp3",
        original_filename="l.mp3",
        mime_type="audio/mpeg",
        status="processing",
    )
    segs = tuple(SegmentSnapshot.from_orm(s) for s in _make_orm_segments(rec.id, 1))
    chunking_job = ProcessingJob(
        id=uuid.uuid4(),
        recording_id=rec.id,
        stage="chunking",
        status="completed",
        idempotency_key=f"{rec.id}:chunking:1",
        payload={
            "chunks": [
                {
                    "chunk_index": 0,
                    "core_segment_ids": [str(segs[0].id)],
                    "overlap_segment_ids": [],
                    "start_segment_index": 0,
                    "end_segment_index": 0,
                    "start_ms": 0,
                    "end_ms": 4000,
                    "estimated_tokens": 50,
                }
            ]
        },
    )
    extraction_job = ProcessingJob(
        id=uuid.uuid4(),
        recording_id=rec.id,
        stage="extraction",
        status="running",
        attempts=1,
        max_attempts=3,
        locked_by="worker-p6",
        idempotency_key=f"{rec.id}:extraction:1",
        payload={},
    )
    sarvam = MagicMock()
    sarvam.model = "sarvam-105b"
    sarvam.extract_chunk_knowledge.side_effect = KnowledgeGenerationError(
        "Rate limited",
        code="sarvam_rate_limited",
        retryable=True,
        retry_after_seconds=90,
    )
    session = MagicMock()
    session.get.return_value = rec
    usage_session = MagicMock()
    handler = ExtractionJobHandler(
        settings=_make_settings(),
        knowledge_service=sarvam,
        session_factory=MagicMock(return_value=usage_session),
    )

    with (
        patch(
            "app.worker.knowledge_handlers._load_stage_job",
            return_value=chunking_job,
        ),
        patch(
            "app.worker.knowledge_handlers._load_recording_segments",
            return_value=segs,
        ),
        pytest.raises(JobHandlerError) as exc_info,
    ):
        handler(session, extraction_job, _make_context(rec.id, extraction_job.id))

    assert exc_info.value.retryable is True
    assert exc_info.value.retry_after_seconds == 90
    usage_session.commit.assert_called_once()


def test_merging_handler_passthrough_single_chunk_and_llm_merge_multi_chunk() -> None:
    rec = Recording(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Sync",
        storage_path="u/r/s.mp3",
        original_filename="s.mp3",
        mime_type="audio/mpeg",
        status="processing",
    )
    merging_job = ProcessingJob(
        id=uuid.uuid4(),
        recording_id=rec.id,
        stage="merging",
        status="running",
        attempts=1,
        max_attempts=3,
        locked_by="worker-p6",
        idempotency_key=f"{rec.id}:merging:1",
        payload={},
    )
    sarvam = MagicMock()
    sarvam.model = "sarvam-105b"
    handler = MergingJobHandler(
        settings=_make_settings(),
        knowledge_service=sarvam,
        session_factory=MagicMock(return_value=MagicMock()),
    )

    # Single chunk with overview -> deterministic passthrough (zero LLM calls)
    single_extraction = ProcessingJob(
        id=uuid.uuid4(),
        recording_id=rec.id,
        stage="extraction",
        status="completed",
        idempotency_key=f"{rec.id}:extraction:1",
        payload={
            "chunk_results": {
                "0": {
                    "chunk_index": 0,
                    "output": {
                        "chunk_overview": "Concise single-chunk summary.",
                        "topics": [],
                        "knowledge_items": [],
                    },
                }
            }
        },
    )
    session = MagicMock()
    session.get.return_value = rec
    with (
        patch(
            "app.worker.knowledge_handlers._load_stage_job",
            return_value=single_extraction,
        ),
        patch(
            "app.worker.knowledge_handlers.complete_job_and_enqueue_next",
            return_value=(merging_job, MagicMock()),
        ) as mock_done,
    ):
        handler(session, merging_job, _make_context(rec.id, merging_job.id))
    sarvam.merge_knowledge.assert_not_called()
    assert mock_done.call_args.kwargs["payload_patch"]["merge_mode"] == (
        "single_chunk_passthrough"
    )
    assert mock_done.call_args.kwargs["next_stage"] == "validation"

    # Multi-chunk -> invokes sarvam-105b merge_knowledge
    multi_extraction = ProcessingJob(
        id=uuid.uuid4(),
        recording_id=rec.id,
        stage="extraction",
        status="completed",
        idempotency_key=f"{rec.id}:extraction:1",
        payload={
            "chunk_results": {
                "0": {
                    "chunk_index": 0,
                    "output": {
                        "chunk_overview": "Part 1",
                        "topics": [],
                        "knowledge_items": [],
                    },
                },
                "1": {
                    "chunk_index": 1,
                    "output": {
                        "chunk_overview": "Part 2",
                        "topics": [],
                        "knowledge_items": [],
                    },
                },
            }
        },
    )
    sarvam.merge_knowledge.return_value = KnowledgeCallResult(
        payload=MergedKnowledgePayload(
            overview="Merged overview", topics=[], knowledge_items=[]
        ),
        model="sarvam-105b",
        prompt_version=MERGE_PROMPT_VERSION,
        input_tokens=300,
        output_tokens=110,
    )
    with (
        patch(
            "app.worker.knowledge_handlers._load_stage_job",
            return_value=multi_extraction,
        ),
        patch(
            "app.worker.knowledge_handlers.complete_job_and_enqueue_next",
            return_value=(merging_job, MagicMock()),
        ) as mock_done,
    ):
        handler(session, merging_job, _make_context(rec.id, merging_job.id))
    sarvam.merge_knowledge.assert_called_once()
    assert mock_done.call_args.kwargs["payload_patch"]["merge_mode"] == "llm_merge"
    assert mock_done.call_args.kwargs["payload_patch"]["input_tokens"] == 300


def test_validation_handler_converts_lease_lost_error() -> None:
    rec = Recording(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Sync",
        storage_path="u/r/s.mp3",
        original_filename="s.mp3",
        mime_type="audio/mpeg",
        status="processing",
    )
    merging_job = ProcessingJob(
        id=uuid.uuid4(),
        recording_id=rec.id,
        stage="merging",
        status="completed",
        idempotency_key=f"{rec.id}:merging:1",
        payload={
            "merged_result": {
                "overview": "Summary",
                "topics": [],
                "knowledge_items": [],
            }
        },
    )
    val_job = ProcessingJob(
        id=uuid.uuid4(),
        recording_id=rec.id,
        stage="validation",
        status="running",
        attempts=1,
        max_attempts=3,
        locked_by="worker-p6",
        idempotency_key=f"{rec.id}:validation:1",
    )
    session = MagicMock()
    session.get.return_value = rec
    handler = ValidationJobHandler()

    from app.worker.handlers import LeaseLostError

    with (
        patch(
            "app.worker.knowledge_handlers._load_stage_job",
            return_value=merging_job,
        ),
        patch(
            "app.worker.knowledge_handlers._load_recording_segments",
            return_value=(),
        ),
        patch(
            "app.worker.knowledge_handlers.persist_validation_result",
            side_effect=KnowledgeLeaseLostError("lost"),
        ),
        pytest.raises(LeaseLostError),
    ):
        handler(session, val_job, _make_context(rec.id, val_job.id))
