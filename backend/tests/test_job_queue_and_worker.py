"""Tests for PostgreSQL processing queue service and background worker."""

from __future__ import annotations

import logging
import threading
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.dialects import postgresql

from app.db.models import ProcessingJob, Recording
from app.services.job_queue import (
    claim_next_job,
    complete_job,
    compute_retry_delay_seconds,
    default_idempotency_key,
    enqueue_job,
    fail_job,
    recover_expired_leases,
)
from app.worker.handlers import JobExecutionResult, JobHandlerError
from app.worker.runner import LeaseHeartbeat, ProcessingWorker


def _make_pair(
    *,
    rec_status: str = "queued",
    job_status: str = "pending",
    attempts: int = 0,
    max_attempts: int = 3,
    locked_by: str | None = None,
    locked_at: datetime | None = None,
) -> tuple[Recording, ProcessingJob]:
    now = datetime.now(UTC)
    user_id = uuid.uuid4()
    rec_id = uuid.uuid4()
    rec = Recording(
        id=rec_id,
        user_id=user_id,
        title="Test",
        storage_path=f"{user_id}/{rec_id}/test.mp3",
        original_filename="test.mp3",
        mime_type="audio/mpeg",
        file_size_bytes=1024,
        status=rec_status,
        created_at=now,
        updated_at=now,
    )
    job = ProcessingJob(
        id=uuid.uuid4(),
        recording_id=rec_id,
        stage="transcription",
        status=job_status,
        attempts=attempts,
        max_attempts=max_attempts,
        locked_by=locked_by,
        locked_at=locked_at,
        idempotency_key=default_idempotency_key(rec_id, "transcription"),
        created_at=now,
        updated_at=now,
    )
    return rec, job


def test_compute_retry_delay_exponential_backoff_and_cap() -> None:
    assert (
        compute_retry_delay_seconds(1, base_delay_seconds=30, max_delay_seconds=900)
        == 30
    )
    assert (
        compute_retry_delay_seconds(2, base_delay_seconds=30, max_delay_seconds=900)
        == 60
    )
    assert (
        compute_retry_delay_seconds(3, base_delay_seconds=30, max_delay_seconds=900)
        == 120
    )
    assert (
        compute_retry_delay_seconds(10, base_delay_seconds=30, max_delay_seconds=900)
        == 900
    )


def test_enqueue_job_is_idempotent() -> None:
    rec, existing = _make_pair()
    session = MagicMock()

    # First call inserts row
    inserted = MagicMock()
    inserted.scalar_one_or_none.return_value = existing.id
    session.execute.return_value = inserted
    session.get.return_value = existing

    job, created = enqueue_job(session, recording_id=rec.id, stage="transcription")
    assert created is True
    assert job is existing
    stmt_sql = str(
        session.execute.call_args.args[0].compile(dialect=postgresql.dialect())
    )
    assert "ON CONFLICT DO NOTHING" in stmt_sql

    # Second call hits conflict and returns existing row
    conflict = MagicMock()
    conflict.scalar_one_or_none.return_value = None
    select_res = MagicMock()
    select_res.scalar_one.return_value = existing
    session.execute.side_effect = [conflict, select_res]

    job2, created2 = enqueue_job(session, recording_id=rec.id, stage="transcription")
    assert created2 is False
    assert job2 is existing

    with pytest.raises(ValueError, match="Unsupported processing stage"):
        enqueue_job(session, recording_id=rec.id, stage="invalid_stage")


def test_claim_next_job_uses_skip_locked_and_transitions_recording() -> None:
    rec, job = _make_pair(rec_status="queued", job_status="pending", attempts=0)
    now = datetime(2026, 12, 27, 6, 0, tzinfo=UTC)

    session = MagicMock()
    res = MagicMock()
    res.scalar_one_or_none.return_value = job
    session.execute.return_value = res
    session.get.return_value = rec

    claimed = claim_next_job(session, worker_id="worker-1", now=now)
    assert claimed is job
    stmt_sql = str(
        session.execute.call_args.args[0].compile(dialect=postgresql.dialect())
    )
    assert "FOR UPDATE SKIP LOCKED" in stmt_sql
    assert job.status == "running"
    assert job.locked_by == "worker-1"
    assert job.locked_at == now
    assert job.attempts == 1
    assert job.started_at == now
    assert rec.status == "processing"
    session.commit.assert_called_once()


def test_claim_next_job_when_empty_rolls_back() -> None:
    session = MagicMock()
    res = MagicMock()
    res.scalar_one_or_none.return_value = None
    session.execute.return_value = res

    assert claim_next_job(session, worker_id="worker-1") is None
    session.rollback.assert_called_once()


def test_recover_expired_leases_retries_and_terminally_fails() -> None:
    now = datetime(2026, 12, 27, 6, 30, tzinfo=UTC)
    stale = now - timedelta(seconds=700)

    rec_retry, job_retry = _make_pair(
        rec_status="processing",
        job_status="running",
        attempts=1,
        max_attempts=3,
        locked_by="dead-1",
        locked_at=stale,
    )
    rec_fail, job_fail = _make_pair(
        rec_status="processing",
        job_status="running",
        attempts=3,
        max_attempts=3,
        locked_by="dead-2",
        locked_at=stale,
    )

    session = MagicMock()
    res = MagicMock()
    res.scalars.return_value.all.return_value = [job_retry, job_fail]
    session.execute.return_value = res
    session.get.side_effect = lambda _m, pk: (
        rec_retry if pk == rec_retry.id else rec_fail
    )

    outcome = recover_expired_leases(
        session,
        lease_timeout_seconds=600,
        retry_base_delay_seconds=30,
        retry_max_delay_seconds=900,
        now=now,
    )

    stmt_sql = str(
        session.execute.call_args.args[0].compile(dialect=postgresql.dialect())
    )
    assert "FOR UPDATE SKIP LOCKED" in stmt_sql
    assert outcome.retried_job_ids == (job_retry.id,)
    assert outcome.failed_job_ids == (job_fail.id,)
    assert job_retry.status == "pending"
    assert job_retry.locked_at is None
    assert job_retry.locked_by is None
    assert job_retry.next_retry_at == now + timedelta(seconds=30)
    assert rec_retry.status == "queued"

    assert job_fail.status == "failed"
    assert job_fail.completed_at == now
    assert rec_fail.status == "failed"
    assert rec_fail.error_message is not None
    session.commit.assert_called_once()


def test_complete_and_fail_job_enforce_lease_fencing_and_redaction() -> None:
    now = datetime(2026, 12, 27, 6, 30, tzinfo=UTC)
    rec, job = _make_pair(
        rec_status="processing",
        job_status="running",
        attempts=1,
        max_attempts=3,
        locked_by="worker-1",
        locked_at=now - timedelta(seconds=10),
    )

    # Lease lost -> None
    session = MagicMock()
    none_res = MagicMock()
    none_res.scalar_one_or_none.return_value = None
    session.execute.return_value = none_res
    assert (
        complete_job(session, job_id=job.id, worker_id="stale-worker", now=now) is None
    )
    session.rollback.assert_called_once()

    # Complete with recording completion
    session2 = MagicMock()
    found = MagicMock()
    found.scalar_one_or_none.return_value = job
    session2.execute.return_value = found
    session2.get.return_value = rec

    completed = complete_job(
        session2,
        job_id=job.id,
        worker_id="worker-1",
        mark_recording_completed=True,
        now=now,
    )
    assert completed is job
    assert job.status == "completed"
    assert job.locked_by is None
    assert rec.status == "completed"

    # Retryable failure redacts secrets
    rec2, job2 = _make_pair(
        rec_status="processing",
        job_status="running",
        attempts=2,
        max_attempts=3,
        locked_by="worker-1",
        locked_at=now,
    )
    session3 = MagicMock()
    found2 = MagicMock()
    found2.scalar_one_or_none.return_value = job2
    session3.execute.return_value = found2
    session3.get.return_value = rec2

    failed_retry = fail_job(
        session3,
        job_id=job2.id,
        worker_id="worker-1",
        error_message="Boom https://x.local/file?token=superSecretToken",
        retryable=True,
        retry_base_delay_seconds=30,
        secrets=("myDbPass",),
        now=now,
    )
    assert failed_retry is job2
    assert job2.status == "pending"
    assert job2.next_retry_at == now + timedelta(seconds=60)
    assert "superSecretToken" not in (job2.error_message or "")
    assert rec2.status == "queued"

    # Terminal failure on non-retryable error
    rec3, job3 = _make_pair(
        rec_status="processing",
        job_status="running",
        attempts=1,
        max_attempts=3,
        locked_by="worker-1",
        locked_at=now,
    )
    session4 = MagicMock()
    found3 = MagicMock()
    found3.scalar_one_or_none.return_value = job3
    session4.execute.return_value = found3
    session4.get.return_value = rec3

    terminal = fail_job(
        session4,
        job_id=job3.id,
        worker_id="worker-1",
        error_message="Permanent failure",
        retryable=False,
        now=now,
    )
    assert terminal is job3
    assert job3.status == "failed"
    assert rec3.status == "failed"


def test_worker_executes_success_retry_and_isolates_exceptions() -> None:
    _rec, job = _make_pair(rec_status="processing", job_status="running", attempts=1)
    session_factory = MagicMock(return_value=MagicMock())
    shutdown_called = False

    def _on_shutdown() -> None:
        nonlocal shutdown_called
        shutdown_called = True

    worker = ProcessingWorker(
        session_factory=session_factory,
        worker_id="test-worker",
        handlers={
            "transcription": lambda _s, _j: JobExecutionResult(
                mark_recording_completed=True
            )
        },
        poll_interval_seconds=0.05,
        on_shutdown=_on_shutdown,
    )

    with (
        patch("app.worker.runner.recover_expired_leases") as mock_recover,
        patch("app.worker.runner.claim_next_job", return_value=job),
        patch("app.worker.runner.complete_job", return_value=job) as mock_complete,
    ):
        mock_recover.return_value = MagicMock(retried_job_ids=(), failed_job_ids=())
        step = worker.run_once()

    assert step.outcome == "completed"
    assert step.job_id == str(job.id)
    mock_complete.assert_called_once()

    # Handler exception is isolated and recorded as retryable failure
    def _boom(_s: object, _j: object) -> JobExecutionResult:
        raise RuntimeError("transient glitch")

    worker_fail = ProcessingWorker(
        session_factory=session_factory,
        worker_id="test-worker",
        handlers={"transcription": _boom},
        on_shutdown=_on_shutdown,
    )
    job_pending = MagicMock(
        id=uuid.uuid4(),
        recording_id=uuid.uuid4(),
        stage="transcription",
        attempts=1,
        max_attempts=3,
        status="pending",
        next_retry_at=datetime.now(UTC),
    )
    with (
        patch("app.worker.runner.recover_expired_leases") as mock_recover,
        patch("app.worker.runner.claim_next_job", return_value=job),
        patch("app.worker.runner.fail_job", return_value=job_pending) as mock_fail,
    ):
        mock_recover.return_value = MagicMock(retried_job_ids=(), failed_job_ids=())
        step_err = worker_fail.run_once()

    assert step_err.outcome == "retried"
    assert mock_fail.call_args.kwargs["retryable"] is True

    # Non-retryable JobHandlerError marks terminal failure
    def _perm(_s: object, _j: object) -> JobExecutionResult:
        raise JobHandlerError("bad audio", retryable=False)

    worker_perm = ProcessingWorker(
        session_factory=session_factory,
        worker_id="test-worker",
        handlers={"transcription": _perm},
        on_shutdown=_on_shutdown,
    )
    job_failed = MagicMock(
        id=uuid.uuid4(),
        recording_id=uuid.uuid4(),
        stage="transcription",
        attempts=1,
        max_attempts=3,
        status="failed",
        next_retry_at=None,
    )
    with (
        patch("app.worker.runner.recover_expired_leases") as mock_recover,
        patch("app.worker.runner.claim_next_job", return_value=job),
        patch("app.worker.runner.fail_job", return_value=job_failed) as mock_fail2,
    ):
        mock_recover.return_value = MagicMock(retried_job_ids=(), failed_job_ids=())
        step_perm = worker_perm.run_once()

    assert step_perm.outcome == "failed"
    assert mock_fail2.call_args.kwargs["retryable"] is False

    # Graceful shutdown invokes on_shutdown callback
    worker.request_stop()
    worker.run_forever(install_signals=False)
    assert shutdown_called is True


def test_lease_heartbeat_ignores_normal_terminal_completion(
    caplog: pytest.LogCaptureFixture,
) -> None:
    completed_row = SimpleNamespace(
        status="completed",
        locked_by=None,
        locked_at=None,
        attempts=1,
    )
    session = MagicMock()
    session.execute.return_value.one_or_none.return_value = completed_row
    lost_event = threading.Event()
    renew_calls = 0

    def _fake_renew(*_args: object, **_kwargs: object) -> bool:
        nonlocal renew_calls
        renew_calls += 1
        return False

    hb = LeaseHeartbeat(
        session_factory=MagicMock(return_value=session),
        job_id=uuid.uuid4(),
        worker_id="worker-hb",
        expected_attempt=1,
        interval_seconds=0.05,
        lease_lost_event=lost_event,
    )

    with (
        caplog.at_level(logging.DEBUG, logger="app.worker.runner"),
        patch("app.worker.runner.renew_job_lease", side_effect=_fake_renew),
    ):
        hb.start()
        assert hb._thread is not None
        hb._thread.join(timeout=1.5)
        assert not hb._thread.is_alive()

    assert renew_calls == 1
    assert not lost_event.is_set()
    warning_messages = [
        r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING
    ]
    assert "Lease heartbeat detected lost job ownership" not in warning_messages
    assert any(
        r.levelno == logging.DEBUG
        and r.getMessage() == "Lease heartbeat stopped after job completed"
        for r in caplog.records
    )


@pytest.mark.parametrize(
    ("row_spec", "description"),
    [
        (("pending", None, None, 1), "expired_and_requeued"),
        (("failed", None, None, 1), "expired_and_failed"),
        (("running", "other-worker", datetime.now(UTC), 2), "reclaimed_by_other"),
        (("completed", None, None, 2), "completed_by_newer_attempt"),
        (("completed", "worker-hb", None, 1), "completed_with_locked_by"),
        (("completed", None, datetime.now(UTC), 1), "completed_with_locked_at"),
        (None, "job_row_deleted"),
    ],
)
def test_lease_heartbeat_flags_genuine_lease_loss(
    row_spec: tuple[str, str | None, datetime | None, int] | None,
    description: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    row = (
        None
        if row_spec is None
        else SimpleNamespace(
            status=row_spec[0],
            locked_by=row_spec[1],
            locked_at=row_spec[2],
            attempts=row_spec[3],
        )
    )
    session = MagicMock()
    session.execute.return_value.one_or_none.return_value = row
    lost_event = threading.Event()

    hb = LeaseHeartbeat(
        session_factory=MagicMock(return_value=session),
        job_id=uuid.uuid4(),
        worker_id="worker-hb",
        expected_attempt=1,
        interval_seconds=0.05,
        lease_lost_event=lost_event,
    )

    with (
        caplog.at_level(logging.WARNING, logger="app.worker.runner"),
        patch("app.worker.runner.renew_job_lease", return_value=False),
    ):
        hb.start()
        assert lost_event.wait(timeout=1.5) is True, (
            f"Expected lease loss for {description}"
        )
        hb.stop()

    assert any(
        r.levelno == logging.WARNING
        and r.getMessage() == "Lease heartbeat detected lost job ownership"
        for r in caplog.records
    ), f"Expected warning log for {description}"


def test_worker_already_finalized_completion_racing_heartbeat_emits_no_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    _rec, job = _make_pair(
        rec_status="processing",
        job_status="running",
        attempts=1,
        locked_by="worker-race",
        locked_at=datetime.now(UTC),
    )
    db_state = {
        "status": "running",
        "locked_by": "worker-race",
        "locked_at": job.locked_at,
        "attempts": 1,
    }
    tick_seen_after_complete = threading.Event()
    captured_context: list[object] = []

    def _make_session() -> MagicMock:
        session = MagicMock()
        session.execute.return_value.one_or_none.side_effect = lambda: SimpleNamespace(
            **db_state
        )
        return session

    def _fake_renew(*_args: object, **_kwargs: object) -> bool:
        if db_state["status"] == "running":
            return True
        tick_seen_after_complete.set()
        return False

    def _handler(_s: object, _j: object, ctx: object) -> JobExecutionResult:
        captured_context.append(ctx)
        # Simulate atomic commit inside handler before returning to runner.finally.
        db_state["status"] = "completed"
        db_state["locked_by"] = None
        db_state["locked_at"] = None
        assert tick_seen_after_complete.wait(timeout=1.5) is True
        return JobExecutionResult(mark_recording_completed=True, already_finalized=True)

    worker = ProcessingWorker(
        session_factory=_make_session,  # type: ignore[arg-type]
        worker_id="worker-race",
        context_handlers={"transcription": _handler},
        heartbeat_interval_seconds=0.05,
    )

    with (
        caplog.at_level(logging.WARNING, logger="app.worker.runner"),
        patch("app.worker.runner.recover_expired_leases") as mock_recover,
        patch("app.worker.runner.claim_next_job", return_value=job),
        patch("app.worker.runner.renew_job_lease", side_effect=_fake_renew),
        patch("app.worker.runner.complete_job") as mock_complete,
    ):
        mock_recover.return_value = MagicMock(retried_job_ids=(), failed_job_ids=())
        step = worker.run_once()

    assert step.outcome == "completed"
    mock_complete.assert_not_called()
    assert captured_context[0].is_lease_lost() is False  # type: ignore[attr-defined]
    assert not any(
        "Lease heartbeat detected lost job ownership" in r.getMessage()
        for r in caplog.records
        if r.levelno >= logging.WARNING
    )


def test_lease_heartbeat_retries_on_transient_error_in_completion_check(
    caplog: pytest.LogCaptureFixture,
) -> None:
    session = MagicMock()
    completed_row = SimpleNamespace(
        status="completed",
        locked_by=None,
        locked_at=None,
        attempts=1,
    )
    session.execute.return_value.one_or_none.side_effect = [
        RuntimeError("transient db blip"),
        completed_row,
    ]
    lost_event = threading.Event()
    renew_calls = 0

    def _fake_renew(*_args: object, **_kwargs: object) -> bool:
        nonlocal renew_calls
        renew_calls += 1
        return False

    hb = LeaseHeartbeat(
        session_factory=MagicMock(return_value=session),
        job_id=uuid.uuid4(),
        worker_id="worker-hb",
        expected_attempt=1,
        interval_seconds=0.05,
        lease_lost_event=lost_event,
    )

    with (
        caplog.at_level(logging.DEBUG, logger="app.worker.runner"),
        patch("app.worker.runner.renew_job_lease", side_effect=_fake_renew),
    ):
        hb.start()
        assert hb._thread is not None
        hb._thread.join(timeout=1.5)
        assert not hb._thread.is_alive()

    assert renew_calls == 2
    assert session.rollback.called
    assert not lost_event.is_set()
    assert any(
        r.getMessage() == "Lease heartbeat tick failed; will retry"
        for r in caplog.records
    )
    assert not any(
        r.getMessage() == "Lease heartbeat detected lost job ownership"
        for r in caplog.records
    )
