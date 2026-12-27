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
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.models import ProcessingJob, Recording
from app.db.session import build_engine
from app.services.job_queue import (
    claim_next_job,
    complete_job,
    enqueue_job,
    fail_job,
    recover_expired_leases,
)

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
