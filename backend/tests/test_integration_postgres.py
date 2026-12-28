"""Opt-in live PostgreSQL integration tests for recording queue concurrency.

Run safely against a configured Supabase PostgreSQL database with:
    RUN_DB_INTEGRATION_TESTS=1 pytest -v tests/test_integration_postgres.py

Creates a temporary synthetic user inside auth.users and deletes it in a finally
block (cascading all test recordings and processing_jobs rows).
"""

from __future__ import annotations

import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.models import (
    ApiUsageLog,
    EvidenceLink,
    KnowledgeItem,
    ProcessingJob,
    Recording,
    Topic,
    TranscriptSegment,
)
from app.db.session import build_engine
from app.services.job_queue import (
    claim_next_job,
    complete_job,
    enqueue_job,
    fail_job,
    recover_expired_leases,
    renew_job_lease,
    update_job_payload,
)
from app.services.knowledge import (
    KnowledgeLeaseLostError,
    persist_validation_result,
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
from app.services.sarvam_knowledge import KnowledgeCallResult
from app.services.sarvam_transcription import ParsedTranscription, TranscriptSegmentData
from app.services.transcription import (
    TranscriptLeaseLostError,
    persist_transcription_result,
)
from app.worker.knowledge_handlers import (
    ChunkingJobHandler,
    ExtractionJobHandler,
    MergingJobHandler,
    ValidationJobHandler,
)
from app.worker.runner import ProcessingWorker

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION_TESTS") != "1",
    reason="Set RUN_DB_INTEGRATION_TESTS=1 to run live PostgreSQL queue tests.",
)


def test_live_postgres_queue_concurrency_and_recovery() -> None:
    settings = get_settings()
    engine = build_engine(settings.require_database_url(), pool_size=4, max_overflow=2)
    session_factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    test_user_id = uuid.uuid4()
    test_email = f"phase4-test-{test_user_id.hex}@example.invalid"
    rec1_id = uuid.uuid4()
    rec2_id = uuid.uuid4()

    try:
        # Seed synthetic auth user and two queued recordings
        with session_factory() as s:
            s.execute(
                text(
                    "INSERT INTO auth.users (id, email, aud, role, created_at, updated_at) "
                    "VALUES (:id, :email, 'authenticated', 'authenticated', NOW(), NOW())"
                ),
                {"id": test_user_id, "email": test_email},
            )
            r1 = Recording(
                id=rec1_id,
                user_id=test_user_id,
                title="Concurrent Test 1",
                storage_path=f"{test_user_id}/{rec1_id}/c1.mp3",
                original_filename="c1.mp3",
                mime_type="audio/mpeg",
                file_size_bytes=1024,
                status="queued",
            )
            r2 = Recording(
                id=rec2_id,
                user_id=test_user_id,
                title="Concurrent Test 2",
                storage_path=f"{test_user_id}/{rec2_id}/c2.mp3",
                original_filename="c2.mp3",
                mime_type="audio/mpeg",
                file_size_bytes=2048,
                status="queued",
            )
            s.add_all([r1, r2])
            s.flush()

            j1, created1 = enqueue_job(s, recording_id=rec1_id, stage="transcription")
            j1_dup, created1_dup = enqueue_job(
                s, recording_id=rec1_id, stage="transcription"
            )
            j2, created2 = enqueue_job(s, recording_id=rec2_id, stage="transcription")
            s.commit()

            assert created1 is True
            assert created1_dup is False
            assert j1_dup.id == j1.id
            assert created2 is True
            job1_id, job2_id = j1.id, j2.id

        # Two concurrent workers claim via FOR UPDATE SKIP LOCKED
        def _worker_claim(worker_name: str) -> uuid.UUID | None:
            with session_factory() as ws:
                claimed = claim_next_job(ws, worker_id=worker_name)
                return claimed.id if claimed is not None else None

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_worker_claim, "live-worker-A")
            f2 = pool.submit(_worker_claim, "live-worker-B")
            claimed_ids = {f1.result(), f2.result()}

        assert claimed_ids == {job1_id, job2_id}

        # Verify lease recovery retries expired job and retry delay gates re-claim
        with session_factory() as s:
            job1 = s.get(ProcessingJob, job1_id)
            assert job1 is not None
            owner1 = job1.locked_by
            assert owner1 is not None
            # Complete job1 with wrong owner -> fenced out
            assert complete_job(s, job_id=job1_id, worker_id="wrong-worker") is None
            # Complete job1 with real owner
            done1 = complete_job(
                s, job_id=job1_id, worker_id=owner1, mark_recording_completed=True
            )
            assert done1 is not None
            assert done1.status == "completed"

        with session_factory() as s:
            job2 = s.get(ProcessingJob, job2_id)
            assert job2 is not None
            job2.locked_at = datetime.now(UTC) - timedelta(seconds=900)
            s.commit()

        with session_factory() as s:
            recovery = recover_expired_leases(
                s, lease_timeout_seconds=600, retry_base_delay_seconds=30
            )
            assert job2_id in recovery.retried_job_ids

        # Not yet eligible for retry because next_retry_at is in the future
        with session_factory() as s:
            assert claim_next_job(s, worker_id="live-worker-C") is None

        # Make eligible, claim, then trigger terminal non-retryable failure
        with session_factory() as s:
            job2 = s.get(ProcessingJob, job2_id)
            assert job2 is not None
            job2.next_retry_at = datetime.now(UTC) - timedelta(seconds=1)
            s.commit()

        with session_factory() as s:
            reclaimed = claim_next_job(s, worker_id="live-worker-C")
            assert reclaimed is not None
            assert reclaimed.id == job2_id
            assert reclaimed.attempts == 2

        with session_factory() as s:
            failed = fail_job(
                s,
                job_id=job2_id,
                worker_id="live-worker-C",
                error_message="Simulated terminal failure",
                retryable=False,
            )
            assert failed is not None
            assert failed.status == "failed"
            rec2 = s.get(Recording, rec2_id)
            assert rec2 is not None
            assert rec2.status == "failed"
    finally:
        with session_factory() as s:
            s.execute(
                text("DELETE FROM auth.users WHERE id = :id"),
                {"id": test_user_id},
            )
            s.commit()
        # Verify zero residual rows remain
        with session_factory() as s:
            remaining = s.execute(
                text("SELECT COUNT(*) FROM public.recordings WHERE user_id = :id"),
                {"id": test_user_id},
            ).scalar_one()
            assert remaining == 0
        engine.dispose()


def test_live_postgres_lease_heartbeat_fencing_and_transcript_persistence() -> None:
    settings = get_settings()
    engine = build_engine(settings.require_database_url(), pool_size=4, max_overflow=2)
    session_factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    test_user_id = uuid.uuid4()
    test_email = f"phase5-test-{test_user_id.hex}@example.invalid"
    rec_id = uuid.uuid4()
    job_id: uuid.UUID | None = None

    try:
        with session_factory() as s:
            s.execute(
                text(
                    "INSERT INTO auth.users (id, email, aud, role, created_at, updated_at) "
                    "VALUES (:id, :email, 'authenticated', 'authenticated', NOW(), NOW())"
                ),
                {"id": test_user_id, "email": test_email},
            )
            rec = Recording(
                id=rec_id,
                user_id=test_user_id,
                title="Phase 5 Live Test",
                storage_path=f"{test_user_id}/{rec_id}/live.mp3",
                original_filename="live.mp3",
                mime_type="audio/mpeg",
                file_size_bytes=4096,
                status="queued",
            )
            s.add(rec)
            s.flush()
            job, created = enqueue_job(s, recording_id=rec_id, stage="transcription")
            s.commit()
            assert created is True
            job_id = job.id

        with session_factory() as s:
            claimed = claim_next_job(s, worker_id="phase5-worker")
            assert claimed is not None
            assert claimed.id == job_id
            assert claimed.attempts == 1
            old_locked_at = claimed.locked_at

        # Wrong worker and wrong attempt are fenced out of renewal & payload patch
        with session_factory() as s:
            assert (
                renew_job_lease(
                    s, job_id=job_id, worker_id="other-worker", expected_attempt=1
                )
                is False
            )
            assert (
                renew_job_lease(
                    s, job_id=job_id, worker_id="phase5-worker", expected_attempt=99
                )
                is False
            )
            assert (
                renew_job_lease(
                    s,
                    job_id=job_id,
                    worker_id="phase5-worker",
                    expected_attempt=1,
                    now=datetime.now(UTC) + timedelta(seconds=10),
                )
                is True
            )
            assert (
                update_job_payload(
                    s,
                    job_id=job_id,
                    worker_id="phase5-worker",
                    expected_attempt=1,
                    payload_patch={"sarvam_job_id": "sv-live-001"},
                    model_name="saaras:v4",
                )
                is True
            )

        with session_factory() as s:
            refreshed = s.get(ProcessingJob, job_id)
            assert refreshed is not None
            assert old_locked_at is not None
            assert refreshed.locked_at is not None
            assert refreshed.locked_at > old_locked_at
            assert (refreshed.payload or {}).get("sarvam_job_id") == "sv-live-001"
            assert refreshed.model_name == "saaras:v4"

        # Seed a stale segment to verify atomic replacement prevents duplicates/leftovers
        with session_factory() as s:
            s.add(
                TranscriptSegment(
                    recording_id=rec_id,
                    segment_index=99,
                    start_ms=0,
                    end_ms=100,
                    text="STALE_SEGMENT",
                )
            )
            s.commit()

        parsed = ParsedTranscription(
            sarvam_job_id="sv-live-001",
            model="saaras:v4",
            mode="transcribe",
            timestamp_granularity="segment",
            diarization_enabled=True,
            full_transcript="नमस्ते, welcome to Kathayantra. मराठीत चाचणी.",
            segments=(
                TranscriptSegmentData(
                    segment_index=0,
                    start_ms=0,
                    end_ms=2500,
                    text="नमस्ते, welcome to Kathayantra.",
                    speaker_label="speaker_0",
                    language="hi-IN",
                ),
                TranscriptSegmentData(
                    segment_index=1,
                    start_ms=2600,
                    end_ms=4800,
                    text="मराठीत चाचणी.",
                    speaker_label="speaker_1",
                    language="mr-IN",
                ),
            ),
            request_id="req-live-001",
            detected_language="hi-IN",
            language_probability=0.92,
            audio_duration_seconds=4.8,
        )

        # Wrong worker attempt must fail fencing and leave stale data untouched
        with session_factory() as s, pytest.raises(TranscriptLeaseLostError):
            persist_transcription_result(
                s,
                job_id=job_id,
                worker_id="stale-worker",
                expected_attempt=1,
                recording_id=rec_id,
                parsed=parsed,
            )

        # Real owner atomically replaces segments, logs usage, and completes job/recording
        with session_factory() as s:
            done_job = persist_transcription_result(
                s,
                job_id=job_id,
                worker_id="phase5-worker",
                expected_attempt=1,
                recording_id=rec_id,
                parsed=parsed,
            )
            assert done_job.status == "completed"
            assert (done_job.payload or {}).get("sarvam_request_id") == "req-live-001"
            assert (done_job.payload or {})["transcription_metadata"][
                "language_probability"
            ] == 0.92

        with session_factory() as s:
            rec_done = s.get(Recording, rec_id)
            assert rec_done is not None
            assert rec_done.status == "completed"
            assert rec_done.detected_language == "hi-IN"
            assert rec_done.duration_seconds == 5

            segs = list(
                s.execute(
                    select(TranscriptSegment)
                    .where(TranscriptSegment.recording_id == rec_id)
                    .order_by(TranscriptSegment.segment_index.asc())
                )
                .scalars()
                .all()
            )
            assert len(segs) == 2
            assert segs[0].text == "नमस्ते, welcome to Kathayantra."
            assert segs[0].speaker_label == "speaker_0"
            assert segs[1].text == "मराठीत चाचणी."
            assert segs[1].speaker_label == "speaker_1"

            usage_rows = list(
                s.execute(select(ApiUsageLog).where(ApiUsageLog.job_id == job_id))
                .scalars()
                .all()
            )
            assert len(usage_rows) == 1
            assert usage_rows[0].status == "success"
            assert usage_rows[0].model == "saaras:v4"
            assert usage_rows[0].audio_seconds == 5
    finally:
        with session_factory() as s:
            if job_id is not None:
                s.execute(
                    text("DELETE FROM public.api_usage_logs WHERE job_id = :jid"),
                    {"jid": job_id},
                )
            s.execute(
                text("DELETE FROM auth.users WHERE id = :id"),
                {"id": test_user_id},
            )
            s.commit()
        with session_factory() as s:
            remaining = s.execute(
                text("SELECT COUNT(*) FROM public.recordings WHERE user_id = :id"),
                {"id": test_user_id},
            ).scalar_one()
            assert remaining == 0
        engine.dispose()


def test_live_postgres_phase6_knowledge_pipeline_fks_and_rls_isolation() -> None:
    from unittest.mock import MagicMock

    from sqlalchemy.exc import IntegrityError

    settings = get_settings().model_copy(
        update={
            "sarvam_api_key": SecretStr("sk_test_live_pg_dummy"),
            "sarvam_knowledge_model": "sarvam-105b",
            "knowledge_chunk_max_tokens": 300,
            "knowledge_chunk_overlap_tokens": 50,
        }
    )
    engine = build_engine(settings.require_database_url(), pool_size=4, max_overflow=2)
    session_factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    rec_a = uuid.uuid4()
    rec_b = uuid.uuid4()
    seg_a1 = uuid.uuid4()
    seg_a2 = uuid.uuid4()
    seg_b1 = uuid.uuid4()

    try:
        with session_factory() as s:
            for uid, label in ((user_a, "a"), (user_b, "b")):
                s.execute(
                    text(
                        "INSERT INTO auth.users (id, email, aud, role, created_at, updated_at) "
                        "VALUES (:id, :email, 'authenticated', 'authenticated', NOW(), NOW())"
                    ),
                    {"id": uid, "email": f"phase6-{label}-{uid.hex}@example.invalid"},
                )
            s.add_all(
                [
                    Recording(
                        id=rec_a,
                        user_id=user_a,
                        title="Phase 6 User A Meeting",
                        storage_path=f"{user_a}/{rec_a}/a.mp3",
                        original_filename="a.mp3",
                        mime_type="audio/mpeg",
                        file_size_bytes=2048,
                        detected_language="hi-IN",
                        status="queued",
                    ),
                    Recording(
                        id=rec_b,
                        user_id=user_b,
                        title="Phase 6 User B Private",
                        storage_path=f"{user_b}/{rec_b}/b.mp3",
                        original_filename="b.mp3",
                        mime_type="audio/mpeg",
                        file_size_bytes=2048,
                        detected_language="en-IN",
                        status="completed",
                    ),
                ]
            )
            s.flush()
            s.add_all(
                [
                    TranscriptSegment(
                        id=seg_a1,
                        recording_id=rec_a,
                        segment_index=0,
                        speaker_label="SPEAKER_00",
                        start_ms=0,
                        end_ms=5000,
                        text="हम PostgreSQL queue जारी रखेंगे और Phase 6 में evidence validation जोड़ेंगे।",
                        language="hi-IN",
                    ),
                    TranscriptSegment(
                        id=seg_a2,
                        recording_id=rec_a,
                        segment_index=1,
                        speaker_label="SPEAKER_01",
                        start_ms=5000,
                        end_ms=10000,
                        text="Rahul will verify Sarvam 105B structured JSON output before merge.",
                        language="en-IN",
                    ),
                    TranscriptSegment(
                        id=seg_b1,
                        recording_id=rec_b,
                        segment_index=0,
                        speaker_label="SPEAKER_00",
                        start_ms=0,
                        end_ms=4000,
                        text="SECRET_USER_B_CONFIDENTIAL_DATA",
                        language="en-IN",
                    ),
                ]
            )
            enqueue_job(s, recording_id=rec_a, stage="chunking")
            s.commit()

        # Mocked deterministic Sarvam 105B output intentionally injects user B's seg_b1
        # to prove deterministic validation drops cross-tenant references.
        fake_knowledge = MagicMock()
        fake_knowledge.model = "sarvam-105b"
        fake_knowledge.extract_chunk_knowledge.return_value = KnowledgeCallResult(
            payload=ChunkExtractionPayload(
                chunk_overview="Team agreed to keep PostgreSQL queue and validate Sarvam 105B JSON.",
                topics=[
                    ExtractedTopicCandidate(
                        temp_id="c0_t1",
                        parent_temp_id=None,
                        title="Backend Architecture",
                        summary="PostgreSQL queue and validation",
                        order_index=0,
                        evidence_segment_ids=[str(seg_a1), str(seg_b1)],
                    ),
                    ExtractedTopicCandidate(
                        temp_id="c0_t2",
                        parent_temp_id="c0_t1",
                        title="Sarvam 105B Verification",
                        summary="Structured JSON checks",
                        order_index=0,
                        evidence_segment_ids=[str(seg_a2)],
                    ),
                ],
                knowledge_items=[
                    ExtractedItemCandidate(
                        item_type="decision",
                        topic_temp_id="c0_t1",
                        content="Keep PostgreSQL queue and add evidence validation in Phase 6.",
                        confidence=0.95,
                        evidence_segment_ids=[str(seg_a1), str(seg_b1)],
                    ),
                    ExtractedItemCandidate(
                        item_type="action_item",
                        topic_temp_id="c0_t2",
                        content="Rahul will verify Sarvam 105B structured JSON output before merge.",
                        confidence=0.92,
                        evidence_segment_ids=[str(seg_a2)],
                    ),
                    ExtractedItemCandidate(
                        item_type="fact",
                        topic_temp_id="c0_t1",
                        content="Cross-tenant hallucination referencing only User B.",
                        confidence=0.8,
                        evidence_segment_ids=[str(seg_b1)],
                    ),
                ],
            ),
            model="sarvam-105b",
            prompt_version=EXTRACTION_PROMPT_VERSION,
            request_id="req-ext-live",
            input_tokens=220,
            output_tokens=140,
        )
        fake_knowledge.merge_knowledge.return_value = KnowledgeCallResult(
            payload=MergedKnowledgePayload(
                overview="Should not be called for single chunk with overview",
                topics=[],
                knowledge_items=[],
            ),
            model="sarvam-105b",
            prompt_version=MERGE_PROMPT_VERSION,
        )

        worker = ProcessingWorker(
            session_factory=session_factory,
            worker_id="phase6-live-worker",
            context_handlers={
                "chunking": ChunkingJobHandler(settings=settings),
                "extraction": ExtractionJobHandler(
                    settings=settings,
                    knowledge_service=fake_knowledge,
                    session_factory=session_factory,
                ),
                "merging": MergingJobHandler(
                    settings=settings,
                    knowledge_service=fake_knowledge,
                    session_factory=session_factory,
                ),
                "validation": ValidationJobHandler(),
            },
            heartbeat_interval_seconds=10.0,
        )

        # Drain all 4 stages: chunking -> extraction -> merging -> validation
        outcomes = [worker.run_once().outcome for _ in range(4)]
        assert outcomes == ["completed", "completed", "completed", "completed"]
        assert worker.run_once().outcome == "idle"
        fake_knowledge.merge_knowledge.assert_not_called()

        with session_factory() as s:
            rec_done = s.get(Recording, rec_a)
            assert rec_done is not None
            assert rec_done.status == "completed"
            assert rec_done.overview == (
                "Team agreed to keep PostgreSQL queue and validate Sarvam 105B JSON."
            )

            topics = list(
                s.execute(select(Topic).where(Topic.recording_id == rec_a))
                .scalars()
                .all()
            )
            assert len(topics) == 2
            root = next(t for t in topics if t.parent_topic_id is None)
            child = next(t for t in topics if t.parent_topic_id is not None)
            assert child.parent_topic_id == root.id

            items = list(
                s.execute(
                    select(KnowledgeItem).where(KnowledgeItem.recording_id == rec_a)
                )
                .scalars()
                .all()
            )
            # Only 2 grounded items kept; User B-only fact was dropped!
            assert len(items) == 2
            assert {i.item_type for i in items} == {"decision", "action_item"}

            ev_links = list(
                s.execute(
                    select(EvidenceLink).where(EvidenceLink.recording_id == rec_a)
                )
                .scalars()
                .all()
            )
            assert len(ev_links) == 4
            assert {e.transcript_segment_id for e in ev_links} == {seg_a1, seg_a2}
            assert seg_b1 not in {e.transcript_segment_id for e in ev_links}

            # Verify validation metrics captured dropped cross-tenant refs
            val_job = s.execute(
                select(ProcessingJob).where(
                    ProcessingJob.recording_id == rec_a,
                    ProcessingJob.stage == "validation",
                )
            ).scalar_one()
            metrics = (val_job.payload or {})["validation_metrics"]
            assert metrics["dropped_invalid_evidence_refs"] == 3
            assert metrics["dropped_unsupported_items"] == 1

            # Verify token usage log persisted
            usage_rows = list(
                s.execute(select(ApiUsageLog).where(ApiUsageLog.recording_id == rec_a))
                .scalars()
                .all()
            )
            assert len(usage_rows) == 1
            assert usage_rows[0].operation == "knowledge_extraction"
            assert usage_rows[0].input_tokens == 220
            assert usage_rows[0].output_tokens == 140

            # DB-level composite FK defense: cross-recording evidence link MUST fail
            with pytest.raises(IntegrityError):
                s.add(
                    EvidenceLink(
                        recording_id=rec_a,
                        knowledge_item_id=items[0].id,
                        transcript_segment_id=seg_b1,
                    )
                )
                s.flush()
            s.rollback()

            # Stale lease fencing on persist_validation_result MUST raise
            val_job_ref = s.execute(
                select(ProcessingJob).where(
                    ProcessingJob.recording_id == rec_a,
                    ProcessingJob.stage == "validation",
                )
            ).scalar_one()
            with pytest.raises(KnowledgeLeaseLostError):
                persist_validation_result(
                    s,
                    job_id=val_job_ref.id,
                    worker_id="wrong-worker",
                    expected_attempt=99,
                    recording_id=rec_a,
                    bundle=validate_and_normalize_knowledge(
                        MergedKnowledgePayload(overview="x"), []
                    ),
                )

        # Verify PostgreSQL RLS cross-tenant isolation as `authenticated`
        with session_factory() as s:
            s.execute(text("SET LOCAL ROLE authenticated"))
            s.execute(
                text("SELECT set_config('request.jwt.claims', :claims, true)"),
                {"claims": f'{{"sub":"{user_b}","role":"authenticated"}}'},
            )
            assert (
                s.execute(
                    text(
                        "SELECT COUNT(*) FROM public.topics WHERE recording_id = :rid"
                    ),
                    {"rid": rec_a},
                ).scalar_one()
                == 0
            )
            assert (
                s.execute(
                    text(
                        "SELECT COUNT(*) FROM public.knowledge_items WHERE recording_id = :rid"
                    ),
                    {"rid": rec_a},
                ).scalar_one()
                == 0
            )
            assert (
                s.execute(
                    text(
                        "SELECT COUNT(*) FROM public.evidence_links WHERE recording_id = :rid"
                    ),
                    {"rid": rec_a},
                ).scalar_one()
                == 0
            )
            s.rollback()

        with session_factory() as s:
            s.execute(text("SET LOCAL ROLE authenticated"))
            s.execute(
                text("SELECT set_config('request.jwt.claims', :claims, true)"),
                {"claims": f'{{"sub":"{user_a}","role":"authenticated"}}'},
            )
            assert (
                s.execute(
                    text(
                        "SELECT COUNT(*) FROM public.topics WHERE recording_id = :rid"
                    ),
                    {"rid": rec_a},
                ).scalar_one()
                == 2
            )
            assert (
                s.execute(
                    text(
                        "SELECT COUNT(*) FROM public.knowledge_items WHERE recording_id = :rid"
                    ),
                    {"rid": rec_a},
                ).scalar_one()
                == 2
            )
            assert (
                s.execute(
                    text(
                        "SELECT COUNT(*) FROM public.evidence_links WHERE recording_id = :rid"
                    ),
                    {"rid": rec_a},
                ).scalar_one()
                == 4
            )
            s.rollback()
    finally:
        with session_factory() as s:
            s.execute(
                text(
                    "DELETE FROM public.api_usage_logs WHERE recording_id IN (:ra, :rb)"
                ),
                {"ra": rec_a, "rb": rec_b},
            )
            s.execute(
                text("DELETE FROM auth.users WHERE id IN (:ua, :ub)"),
                {"ua": user_a, "ub": user_b},
            )
            s.commit()
        with session_factory() as s:
            rem = s.execute(
                text(
                    "SELECT COUNT(*) FROM public.recordings WHERE user_id IN (:ua, :ub)"
                ),
                {"ua": user_a, "ub": user_b},
            ).scalar_one()
            assert rem == 0
        engine.dispose()


def test_live_postgres_lease_heartbeat_completion_vs_lease_loss(
    caplog: pytest.LogCaptureFixture,
) -> None:
    import logging
    import threading

    from app.worker.runner import LeaseHeartbeat

    settings = get_settings()
    engine = build_engine(settings.require_database_url(), pool_size=4, max_overflow=2)
    session_factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    test_user_id = uuid.uuid4()
    test_email = f"hb-boundary-{test_user_id.hex}@example.invalid"
    rec_completed_id = uuid.uuid4()
    rec_expired_id = uuid.uuid4()
    rec_reclaimed_id = uuid.uuid4()

    try:
        with session_factory() as s:
            s.execute(
                text(
                    "INSERT INTO auth.users (id, email, aud, role, created_at, updated_at) "
                    "VALUES (:id, :email, 'authenticated', 'authenticated', NOW(), NOW())"
                ),
                {"id": test_user_id, "email": test_email},
            )
            for rid, label in (
                (rec_completed_id, "completed"),
                (rec_expired_id, "expired"),
                (rec_reclaimed_id, "reclaimed"),
            ):
                s.add(
                    Recording(
                        id=rid,
                        user_id=test_user_id,
                        title=f"HB Test {label}",
                        storage_path=f"{test_user_id}/{rid}/{label}.mp3",
                        original_filename=f"{label}.mp3",
                        mime_type="audio/mpeg",
                        file_size_bytes=1024,
                        status="queued",
                    )
                )
            s.flush()
            j_completed, _ = enqueue_job(
                s, recording_id=rec_completed_id, stage="transcription"
            )
            j_expired, _ = enqueue_job(
                s, recording_id=rec_expired_id, stage="transcription"
            )
            j_reclaimed, _ = enqueue_job(
                s, recording_id=rec_reclaimed_id, stage="transcription"
            )
            s.commit()
            completed_id, expired_id, reclaimed_id = (
                j_completed.id,
                j_expired.id,
                j_reclaimed.id,
            )

        # Case 1: Normal terminal completion by owning attempt -> NO warning, NO lease_lost
        with session_factory() as s:
            j1 = claim_next_job(s, worker_id="hb-worker-a")
            assert j1 is not None and j1.id == completed_id
            assert j1.attempts == 1
            done1 = complete_job(
                s,
                job_id=completed_id,
                worker_id="hb-worker-a",
                expected_attempt=1,
                mark_recording_completed=True,
            )
            assert done1 is not None and done1.status == "completed"

        lost_completed = threading.Event()
        hb_completed = LeaseHeartbeat(
            session_factory=session_factory,
            job_id=completed_id,
            worker_id="hb-worker-a",
            expected_attempt=1,
            interval_seconds=0.05,
            lease_lost_event=lost_completed,
        )
        with caplog.at_level(logging.DEBUG, logger="app.worker.runner"):
            hb_completed.start()
            assert hb_completed._thread is not None
            hb_completed._thread.join(timeout=2.0)
            assert not hb_completed._thread.is_alive()

        assert not lost_completed.is_set()
        assert not any(
            r.levelno >= logging.WARNING
            and r.getMessage() == "Lease heartbeat detected lost job ownership"
            for r in caplog.records
        )

        # Case 2: Expired & recovered to pending -> genuine lease loss detected
        with session_factory() as s:
            j2 = claim_next_job(s, worker_id="hb-worker-a")
            assert j2 is not None and j2.id == expired_id
            assert j2.attempts == 1
            j2.locked_at = datetime.now(UTC) - timedelta(seconds=900)
            s.commit()
        with session_factory() as s:
            recovery = recover_expired_leases(
                s, lease_timeout_seconds=600, retry_base_delay_seconds=30
            )
            assert expired_id in recovery.retried_job_ids

        caplog.clear()
        lost_expired = threading.Event()
        hb_expired = LeaseHeartbeat(
            session_factory=session_factory,
            job_id=expired_id,
            worker_id="hb-worker-a",
            expected_attempt=1,
            interval_seconds=0.05,
            lease_lost_event=lost_expired,
        )
        with caplog.at_level(logging.WARNING, logger="app.worker.runner"):
            hb_expired.start()
            assert lost_expired.wait(timeout=2.0) is True
            hb_expired.stop()

        assert any(
            r.levelno == logging.WARNING
            and r.getMessage() == "Lease heartbeat detected lost job ownership"
            for r in caplog.records
        )

        # Case 3: Reclaimed and completed by worker B on attempt 2 -> stale attempt 1 flagged
        with session_factory() as s:
            j3 = claim_next_job(s, worker_id="hb-worker-a")
            assert j3 is not None and j3.id == reclaimed_id
            assert j3.attempts == 1
            j3.locked_at = datetime.now(UTC) - timedelta(seconds=900)
            s.commit()
        with session_factory() as s:
            recovery = recover_expired_leases(
                s, lease_timeout_seconds=600, retry_base_delay_seconds=30
            )
            assert reclaimed_id in recovery.retried_job_ids
        with session_factory() as s:
            j3_row = s.get(ProcessingJob, reclaimed_id)
            assert j3_row is not None
            j3_row.next_retry_at = datetime.now(UTC) - timedelta(seconds=1)
            s.commit()
        with session_factory() as s:
            j3_b = claim_next_job(s, worker_id="hb-worker-b")
            assert j3_b is not None and j3_b.id == reclaimed_id
            assert j3_b.attempts == 2
            done3 = complete_job(
                s,
                job_id=reclaimed_id,
                worker_id="hb-worker-b",
                expected_attempt=2,
                mark_recording_completed=True,
            )
            assert done3 is not None and done3.status == "completed"

        caplog.clear()
        lost_reclaimed = threading.Event()
        hb_reclaimed = LeaseHeartbeat(
            session_factory=session_factory,
            job_id=reclaimed_id,
            worker_id="hb-worker-a",
            expected_attempt=1,
            interval_seconds=0.05,
            lease_lost_event=lost_reclaimed,
        )
        with caplog.at_level(logging.WARNING, logger="app.worker.runner"):
            hb_reclaimed.start()
            assert lost_reclaimed.wait(timeout=2.0) is True
            hb_reclaimed.stop()

        assert any(
            r.levelno == logging.WARNING
            and r.getMessage() == "Lease heartbeat detected lost job ownership"
            for r in caplog.records
        )
    finally:
        with session_factory() as s:
            s.execute(
                text("DELETE FROM auth.users WHERE id = :id"),
                {"id": test_user_id},
            )
            s.commit()
        with session_factory() as s:
            remaining = s.execute(
                text("SELECT COUNT(*) FROM public.recordings WHERE user_id = :id"),
                {"id": test_user_id},
            ).scalar_one()
            assert remaining == 0
        engine.dispose()


def test_live_postgres_phase7_read_apis_retry_and_tenant_isolation() -> None:
    from app.core.errors import AppError
    from app.services.recordings import (
        get_recording_knowledge,
        get_recording_status,
        get_recording_transcript,
        retry_recording,
    )

    settings = get_settings()
    engine = build_engine(settings.require_database_url(), pool_size=4, max_overflow=2)
    session_factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    rec_completed_id = uuid.uuid4()
    rec_failed_id = uuid.uuid4()
    now = datetime.now(UTC)

    try:
        with session_factory() as s:
            for uid, label in ((user_a, "p7a"), (user_b, "p7b")):
                s.execute(
                    text(
                        "INSERT INTO auth.users (id, email, aud, role, created_at, updated_at) "
                        "VALUES (:id, :email, 'authenticated', 'authenticated', NOW(), NOW())"
                    ),
                    {"id": uid, "email": f"{label}-{uid.hex}@example.invalid"},
                )

            rec_ok = Recording(
                id=rec_completed_id,
                user_id=user_a,
                title="Phase 7 Completed Recording",
                overview="Structured Hindi/English architecture session.",
                storage_path=f"{user_a}/{rec_completed_id}/ok.mp3",
                original_filename="ok.mp3",
                mime_type="audio/mpeg",
                file_size_bytes=2048,
                detected_language="hi-IN",
                status="completed",
            )
            rec_fail = Recording(
                id=rec_failed_id,
                user_id=user_a,
                title="Phase 7 Failed Extraction Recording",
                storage_path=f"{user_a}/{rec_failed_id}/fail.mp3",
                original_filename="fail.mp3",
                mime_type="audio/mpeg",
                file_size_bytes=2048,
                status="failed",
                error_message="Sarvam rate limit exceeded.",
            )
            s.add_all([rec_ok, rec_fail])
            s.flush()

            seg0 = TranscriptSegment(
                id=uuid.uuid4(),
                recording_id=rec_completed_id,
                segment_index=0,
                speaker_label="speaker_0",
                start_ms=0,
                end_ms=4200,
                text="नमस्ते टीम, आज हम आर्किटेक्चर तय करेंगे।",
                language="hi-IN",
            )
            seg1 = TranscriptSegment(
                id=uuid.uuid4(),
                recording_id=rec_completed_id,
                segment_index=1,
                speaker_label="speaker_1",
                start_ms=4200,
                end_ms=8900,
                text="We will keep PostgreSQL as our job queue.",
                language="en-IN",
            )
            s.add_all([seg0, seg1])
            s.flush()

            root_topic = Topic(
                id=uuid.uuid4(),
                recording_id=rec_completed_id,
                parent_topic_id=None,
                title="Architecture",
                summary="High-level system decisions.",
                order_index=0,
            )
            s.add(root_topic)
            s.flush()

            sub_topic = Topic(
                id=uuid.uuid4(),
                recording_id=rec_completed_id,
                parent_topic_id=root_topic.id,
                title="Queueing",
                summary="Background processing queue.",
                order_index=0,
            )
            s.add(sub_topic)
            s.flush()

            item = KnowledgeItem(
                id=uuid.uuid4(),
                recording_id=rec_completed_id,
                topic_id=sub_topic.id,
                item_type="decision",
                content="Use PostgreSQL FOR UPDATE SKIP LOCKED.",
                confidence=0.95,
            )
            s.add(item)
            s.flush()

            s.add_all(
                [
                    EvidenceLink(
                        recording_id=rec_completed_id,
                        topic_id=root_topic.id,
                        knowledge_item_id=None,
                        transcript_segment_id=seg0.id,
                    ),
                    EvidenceLink(
                        recording_id=rec_completed_id,
                        topic_id=None,
                        knowledge_item_id=item.id,
                        transcript_segment_id=seg1.id,
                    ),
                ]
            )

            # Failed recording: transcription + chunking completed, extraction failed with cached chunk 0
            s.add_all(
                [
                    ProcessingJob(
                        recording_id=rec_failed_id,
                        stage="transcription",
                        status="completed",
                        attempts=1,
                        max_attempts=3,
                        idempotency_key=f"{rec_failed_id}:transcription:1",
                        payload={"sarvam_job_id": "srv-preserve-me"},
                        started_at=now - timedelta(minutes=5),
                        completed_at=now - timedelta(minutes=4),
                    ),
                    ProcessingJob(
                        recording_id=rec_failed_id,
                        stage="chunking",
                        status="completed",
                        attempts=1,
                        max_attempts=3,
                        idempotency_key=f"{rec_failed_id}:chunking:1",
                        payload={"chunks": [{"chunk_index": 0}, {"chunk_index": 1}]},
                        started_at=now - timedelta(minutes=4),
                        completed_at=now - timedelta(minutes=3),
                    ),
                    ProcessingJob(
                        recording_id=rec_failed_id,
                        stage="extraction",
                        status="failed",
                        attempts=3,
                        max_attempts=3,
                        idempotency_key=f"{rec_failed_id}:extraction:1",
                        prompt_version=EXTRACTION_PROMPT_VERSION,
                        model_name="sarvam-105b",
                        payload={
                            "chunk_results": {
                                "0": {"output": {"chunk_overview": "cached chunk 0"}}
                            }
                        },
                        error_message="Sarvam rate limit exceeded.",
                        started_at=now - timedelta(minutes=3),
                        completed_at=now - timedelta(minutes=1),
                    ),
                ]
            )
            s.commit()

        # Verify read endpoints & cross-tenant isolation
        with session_factory() as s:
            tx = get_recording_transcript(
                s, recording_id=rec_completed_id, user_id=user_a, limit=1, offset=0
            )
            assert tx.total == 2
            assert len(tx.items) == 1
            assert tx.items[0].segment_index == 0
            assert tx.items[0].text == "नमस्ते टीम, आज हम आर्किटेक्चर तय करेंगे।"

            kn = get_recording_knowledge(
                s, recording_id=rec_completed_id, user_id=user_a
            )
            assert kn.overview == "Structured Hindi/English architecture session."
            assert len(kn.topics) == 1
            assert len(kn.topics[0].children) == 1
            assert len(kn.topics[0].children[0].knowledge_items) == 1
            ev = kn.topics[0].children[0].knowledge_items[0].evidence[0]
            assert ev.start_ms == 4200
            assert ev.speaker_label == "speaker_1"

            st = get_recording_status(s, recording_id=rec_failed_id, user_id=user_a)
            assert st.can_retry is True
            assert st.retryable_stage == "extraction"
            assert [stage.stage for stage in st.stages] == [
                "transcription",
                "chunking",
                "extraction",
                "merging",
                "validation",
            ]

            for fn in (
                lambda: get_recording_transcript(
                    s, recording_id=rec_completed_id, user_id=user_b
                ),
                lambda: get_recording_knowledge(
                    s, recording_id=rec_completed_id, user_id=user_b
                ),
                lambda: get_recording_status(
                    s, recording_id=rec_failed_id, user_id=user_b
                ),
                lambda: retry_recording(s, recording_id=rec_failed_id, user_id=user_b),
            ):
                with pytest.raises(AppError) as exc_info:
                    fn()
                assert exc_info.value.status_code == 404

        # Concurrent retry race: exactly one succeeds, one gets 409
        def _attempt_retry() -> str:
            with session_factory() as s:
                try:
                    res = retry_recording(s, recording_id=rec_failed_id, user_id=user_a)
                    return f"ok:{res.retried_stage}"
                except AppError as exc:
                    return f"err:{exc.status_code}:{exc.code}"

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_attempt_retry)
            f2 = pool.submit(_attempt_retry)
            outcomes = sorted([f1.result(), f2.result()])

        assert outcomes == [
            "err:409:invalid_state_transition",
            "ok:extraction",
        ]

        # Confirm completed stages and cached payloads preserved, failed job reset cleanly
        with session_factory() as s:
            jobs = {
                j.stage: j
                for j in s.execute(
                    select(ProcessingJob).where(
                        ProcessingJob.recording_id == rec_failed_id
                    )
                )
                .scalars()
                .all()
            }
            assert set(jobs.keys()) == {"transcription", "chunking", "extraction"}
            assert jobs["transcription"].status == "completed"
            assert jobs["transcription"].payload == {"sarvam_job_id": "srv-preserve-me"}
            assert jobs["chunking"].status == "completed"
            assert jobs["extraction"].status == "pending"
            assert jobs["extraction"].attempts == 0
            assert jobs["extraction"].completed_at is None
            assert jobs["extraction"].error_message is None
            assert jobs["extraction"].payload == {
                "chunk_results": {"0": {"output": {"chunk_overview": "cached chunk 0"}}}
            }
            rec_after = s.get(Recording, rec_failed_id)
            assert rec_after is not None and rec_after.status == "queued"
    finally:
        with session_factory() as s:
            for uid in (user_a, user_b):
                s.execute(
                    text("DELETE FROM auth.users WHERE id = :id"),
                    {"id": uid},
                )
            s.commit()
        with session_factory() as s:
            remaining = s.execute(
                text(
                    "SELECT COUNT(*) FROM public.recordings WHERE user_id IN (:a, :b)"
                ),
                {"a": user_a, "b": user_b},
            ).scalar_one()
            assert remaining == 0
        engine.dispose()
