"""Polling background worker runtime with lease recovery and graceful shutdown."""

from __future__ import annotations

import logging
import os
import signal
import socket
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import ProcessingJob
from app.services.job_queue import (
    claim_next_job,
    complete_job,
    fail_job,
    recover_expired_leases,
    renew_job_lease,
    update_job_payload,
)
from app.services.knowledge import KnowledgeLeaseLostError
from app.services.transcription import TranscriptLeaseLostError
from app.worker.handlers import (
    ContextJobHandler,
    JobContext,
    JobHandler,
    JobHandlerError,
    LeaseLostError,
    build_default_handlers,
)

logger = logging.getLogger(__name__)


def default_worker_id() -> str:
    """Generate a deterministic, human-readable identifier for this worker process."""
    hostname = socket.gethostname()
    return f"{hostname}-{os.getpid()}"


@dataclass(frozen=True, slots=True)
class WorkerStepResult:
    """Observable outcome of a single worker poll iteration."""

    recovered_retried: int = 0
    recovered_failed: int = 0
    job_id: str | None = None
    outcome: str = "idle"  # "idle" | "completed" | "retried" | "failed" | "lease_lost"


class LeaseHeartbeat:
    """Background daemon thread that renews a claimed job lease periodically."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        job_id: Any,
        worker_id: str,
        expected_attempt: int,
        interval_seconds: float,
        lease_lost_event: threading.Event,
    ) -> None:
        self._session_factory = session_factory
        self._job_id = job_id
        self._worker_id = worker_id
        self._expected_attempt = expected_attempt
        self._interval_seconds = max(0.05, interval_seconds)
        self._lease_lost_event = lease_lost_event
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._run,
            name=f"lease-heartbeat-{self._job_id}",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=max(1.0, min(5.0, self._interval_seconds + 1.0)))

    def _is_completed_for_attempt(self, session: Session) -> bool:
        """Return True if this job attempt reached normal terminal completion."""
        row = session.execute(
            select(
                ProcessingJob.status,
                ProcessingJob.locked_by,
                ProcessingJob.locked_at,
                ProcessingJob.attempts,
            ).where(ProcessingJob.id == self._job_id)
        ).one_or_none()
        return (
            row is not None
            and row.status == "completed"
            and row.locked_by is None
            and row.locked_at is None
            and row.attempts == self._expected_attempt
        )

    def _run(self) -> None:
        while not self._stop_event.wait(self._interval_seconds):
            session = self._session_factory()
            completed = False
            try:
                renewed = renew_job_lease(
                    session,
                    job_id=self._job_id,
                    worker_id=self._worker_id,
                    expected_attempt=self._expected_attempt,
                )
                if not renewed:
                    completed = self._is_completed_for_attempt(session)
            except Exception as exc:  # noqa: BLE001 - transient DB error retries on next tick
                session.rollback()
                logger.warning(
                    "Lease heartbeat tick failed; will retry",
                    extra={
                        "worker_id": self._worker_id,
                        "job_id": str(self._job_id),
                        "error_type": type(exc).__name__,
                    },
                )
                continue
            finally:
                session.close()

            if not renewed:
                if completed:
                    logger.debug(
                        "Lease heartbeat stopped after job completed",
                        extra={
                            "worker_id": self._worker_id,
                            "job_id": str(self._job_id),
                            "attempt": self._expected_attempt,
                        },
                    )
                    return
                logger.warning(
                    "Lease heartbeat detected lost job ownership",
                    extra={
                        "worker_id": self._worker_id,
                        "job_id": str(self._job_id),
                        "attempt": self._expected_attempt,
                    },
                )
                self._lease_lost_event.set()
                return


class ProcessingWorker:
    """PostgreSQL-backed background worker consuming public.processing_jobs."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        worker_id: str | None = None,
        handlers: Mapping[str, JobHandler] | None = None,
        context_handlers: Mapping[str, ContextJobHandler] | None = None,
        poll_interval_seconds: float = 2.0,
        lease_timeout_seconds: int = 600,
        heartbeat_interval_seconds: float | None = None,
        retry_base_delay_seconds: int = 30,
        retry_max_delay_seconds: int = 900,
        secrets: tuple[str, ...] = (),
        on_shutdown: Callable[[], None] | None = None,
    ) -> None:
        self.worker_id = worker_id or default_worker_id()
        self._session_factory = session_factory
        self._handlers: dict[str, JobHandler] = dict(
            handlers
            if handlers is not None
            else ({} if context_handlers is not None else build_default_handlers())
        )
        self._context_handlers: dict[str, ContextJobHandler] = dict(
            context_handlers or {}
        )
        self._poll_interval_seconds = poll_interval_seconds
        self._lease_timeout_seconds = lease_timeout_seconds
        max_safe_heartbeat = max(0.05, lease_timeout_seconds / 3.0)
        requested_heartbeat = (
            min(30.0, max_safe_heartbeat)
            if heartbeat_interval_seconds is None
            else heartbeat_interval_seconds
        )
        self._heartbeat_interval_seconds = min(requested_heartbeat, max_safe_heartbeat)
        self._retry_base_delay_seconds = retry_base_delay_seconds
        self._retry_max_delay_seconds = retry_max_delay_seconds
        self._secrets = secrets
        self._on_shutdown = on_shutdown
        self._stop_event = threading.Event()

    def request_stop(self) -> None:
        """Signal the worker loop to exit gracefully after the current job."""
        if not self._stop_event.is_set():
            logger.info(
                "Graceful shutdown requested for worker",
                extra={"worker_id": self.worker_id},
            )
            self._stop_event.set()

    def _run_recovery_pass(self) -> tuple[int, int]:
        session = self._session_factory()
        try:
            result = recover_expired_leases(
                session,
                lease_timeout_seconds=self._lease_timeout_seconds,
                retry_base_delay_seconds=self._retry_base_delay_seconds,
                retry_max_delay_seconds=self._retry_max_delay_seconds,
            )
            retried_count = len(result.retried_job_ids)
            failed_count = len(result.failed_job_ids)
            if retried_count or failed_count:
                logger.warning(
                    "Recovered expired processing job leases",
                    extra={
                        "worker_id": self.worker_id,
                        "retried_count": retried_count,
                        "failed_count": failed_count,
                    },
                )
            return retried_count, failed_count
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def run_once(self) -> WorkerStepResult:
        """Execute one recovery pass and attempt to claim and process a single job."""
        recovered_retried, recovered_failed = self._run_recovery_pass()

        claim_session = self._session_factory()
        try:
            job = claim_next_job(claim_session, worker_id=self.worker_id)
        except Exception:
            claim_session.rollback()
            raise
        finally:
            claim_session.close()

        if job is None:
            return WorkerStepResult(
                recovered_retried=recovered_retried,
                recovered_failed=recovered_failed,
                outcome="idle",
            )

        job_id = job.id
        recording_id = job.recording_id
        stage = job.stage
        attempt = job.attempts

        logger.info(
            "Claimed processing job",
            extra={
                "worker_id": self.worker_id,
                "job_id": str(job_id),
                "recording_id": str(recording_id),
                "stage": stage,
                "attempt": attempt,
                "max_attempts": job.max_attempts,
            },
        )

        context_handler = self._context_handlers.get(stage)
        handler = self._handlers.get(stage)
        if context_handler is None and handler is None:
            return self._record_failure(
                job_id=job_id,
                recording_id=recording_id,
                stage=stage,
                attempt=attempt,
                error_message=f"No handler registered for stage '{stage}'.",
                retryable=False,
                recovered_retried=recovered_retried,
                recovered_failed=recovered_failed,
            )

        lease_lost_event = threading.Event()

        def _renew_fn() -> bool:
            s = self._session_factory()
            try:
                return renew_job_lease(
                    s,
                    job_id=job_id,
                    worker_id=self.worker_id,
                    expected_attempt=attempt,
                )
            finally:
                s.close()

        def _payload_patch_fn(
            patch: dict[str, Any],
            remove_keys: tuple[str, ...],
            model_name: str | None,
        ) -> bool:
            s = self._session_factory()
            try:
                return update_job_payload(
                    s,
                    job_id=job_id,
                    worker_id=self.worker_id,
                    payload_patch=patch,
                    remove_keys=remove_keys,
                    model_name=model_name,
                    expected_attempt=attempt,
                )
            finally:
                s.close()

        job_context = JobContext(
            worker_id=self.worker_id,
            job_id=job_id,
            recording_id=recording_id,
            attempt=attempt,
            stop_event=self._stop_event,
            lease_lost_event=lease_lost_event,
            _renew_fn=_renew_fn,
            _payload_patch_fn=_payload_patch_fn,
        )

        heartbeat = LeaseHeartbeat(
            session_factory=self._session_factory,
            job_id=job_id,
            worker_id=self.worker_id,
            expected_attempt=attempt,
            interval_seconds=self._heartbeat_interval_seconds,
            lease_lost_event=lease_lost_event,
        )
        heartbeat.start()

        started = time.perf_counter()
        exec_session = self._session_factory()
        try:
            if context_handler is not None:
                result = context_handler(exec_session, job, job_context)
            else:
                assert handler is not None
                result = handler(exec_session, job)
            if not result.already_finalized:
                exec_session.commit()
        except LeaseLostError, TranscriptLeaseLostError, KnowledgeLeaseLostError:
            exec_session.rollback()
            logger.warning(
                "Aborted job execution because worker lease was lost",
                extra={
                    "worker_id": self.worker_id,
                    "job_id": str(job_id),
                    "recording_id": str(recording_id),
                    "stage": stage,
                    "attempt": attempt,
                },
            )
            return WorkerStepResult(
                recovered_retried=recovered_retried,
                recovered_failed=recovered_failed,
                job_id=str(job_id),
                outcome="lease_lost",
            )
        except JobHandlerError as exc:
            exec_session.rollback()
            logger.warning(
                "Processing job handler raised a controlled error",
                extra={
                    "worker_id": self.worker_id,
                    "job_id": str(job_id),
                    "recording_id": str(recording_id),
                    "stage": stage,
                    "retryable": exc.retryable,
                    "retry_after_seconds": exc.retry_after_seconds,
                    "attempt": attempt,
                },
            )
            return self._record_failure(
                job_id=job_id,
                recording_id=recording_id,
                stage=stage,
                attempt=attempt,
                error_message=str(exc),
                retryable=exc.retryable,
                retry_after_seconds=exc.retry_after_seconds,
                recovered_retried=recovered_retried,
                recovered_failed=recovered_failed,
            )
        except Exception as exc:
            exec_session.rollback()
            logger.exception(
                "Unhandled exception while executing processing job",
                extra={
                    "worker_id": self.worker_id,
                    "job_id": str(job_id),
                    "recording_id": str(recording_id),
                    "stage": stage,
                    "attempt": attempt,
                    "error_type": type(exc).__name__,
                },
            )
            return self._record_failure(
                job_id=job_id,
                recording_id=recording_id,
                stage=stage,
                attempt=attempt,
                error_message=f"{type(exc).__name__}: {exc}",
                retryable=True,
                recovered_retried=recovered_retried,
                recovered_failed=recovered_failed,
            )
        finally:
            heartbeat.stop()
            exec_session.close()

        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        if result.already_finalized:
            logger.info(
                "Completed processing job atomically inside handler transaction",
                extra={
                    "worker_id": self.worker_id,
                    "job_id": str(job_id),
                    "recording_id": str(recording_id),
                    "stage": stage,
                    "attempt": attempt,
                    "duration_ms": duration_ms,
                    "recording_marked_completed": result.mark_recording_completed,
                },
            )
            return WorkerStepResult(
                recovered_retried=recovered_retried,
                recovered_failed=recovered_failed,
                job_id=str(job_id),
                outcome="completed",
            )

        finish_session = self._session_factory()
        try:
            updated = complete_job(
                finish_session,
                job_id=job_id,
                worker_id=self.worker_id,
                expected_attempt=attempt,
                mark_recording_completed=result.mark_recording_completed,
            )
        except Exception:
            finish_session.rollback()
            raise
        finally:
            finish_session.close()

        if updated is None:
            logger.warning(
                "Skipped completing job because worker lease was lost",
                extra={
                    "worker_id": self.worker_id,
                    "job_id": str(job_id),
                    "stage": stage,
                },
            )
            return WorkerStepResult(
                recovered_retried=recovered_retried,
                recovered_failed=recovered_failed,
                job_id=str(job_id),
                outcome="lease_lost",
            )

        logger.info(
            "Completed processing job",
            extra={
                "worker_id": self.worker_id,
                "job_id": str(job_id),
                "recording_id": str(recording_id),
                "stage": stage,
                "attempt": updated.attempts,
                "duration_ms": duration_ms,
                "recording_marked_completed": result.mark_recording_completed,
            },
        )
        return WorkerStepResult(
            recovered_retried=recovered_retried,
            recovered_failed=recovered_failed,
            job_id=str(job_id),
            outcome="completed",
        )

    def _record_failure(
        self,
        *,
        job_id: Any,
        recording_id: Any,
        stage: str,
        attempt: int,
        error_message: str,
        retryable: bool,
        recovered_retried: int,
        recovered_failed: int,
        retry_after_seconds: int | None = None,
    ) -> WorkerStepResult:
        session = self._session_factory()
        try:
            updated = fail_job(
                session,
                job_id=job_id,
                worker_id=self.worker_id,
                error_message=error_message,
                retryable=retryable,
                retry_after_seconds=retry_after_seconds,
                expected_attempt=attempt,
                retry_base_delay_seconds=self._retry_base_delay_seconds,
                retry_max_delay_seconds=self._retry_max_delay_seconds,
                secrets=self._secrets,
            )
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

        if updated is None:
            logger.warning(
                "Skipped recording failure because worker lease was lost",
                extra={
                    "worker_id": self.worker_id,
                    "job_id": str(job_id),
                    "stage": stage,
                },
            )
            return WorkerStepResult(
                recovered_retried=recovered_retried,
                recovered_failed=recovered_failed,
                job_id=str(job_id),
                outcome="lease_lost",
            )

        outcome = "retried" if updated.status == "pending" else "failed"
        logger.warning(
            "Updated failed processing job",
            extra={
                "worker_id": self.worker_id,
                "job_id": str(job_id),
                "recording_id": str(recording_id),
                "stage": stage,
                "outcome": outcome,
                "attempts": updated.attempts,
                "max_attempts": updated.max_attempts,
                "next_retry_at": (
                    updated.next_retry_at.isoformat()
                    if updated.next_retry_at is not None
                    else None
                ),
            },
        )
        return WorkerStepResult(
            recovered_retried=recovered_retried,
            recovered_failed=recovered_failed,
            job_id=str(job_id),
            outcome=outcome,
        )

    def _install_signal_handlers(self) -> None:
        if threading.current_thread() is not threading.main_thread():
            return

        def _handle_signal(signum: int, _frame: Any) -> None:
            logger.info(
                "Received termination signal",
                extra={"worker_id": self.worker_id, "signal": signum},
            )
            self.request_stop()

        for sig_name in ("SIGINT", "SIGTERM"):
            sig = getattr(signal, sig_name, None)
            if sig is not None:
                signal.signal(sig, _handle_signal)

    def run_forever(self, *, install_signals: bool = True) -> None:
        """Continuously poll and process jobs until stopped gracefully."""
        if install_signals:
            self._install_signal_handlers()

        logger.info(
            "Starting Kathayantra background worker",
            extra={
                "worker_id": self.worker_id,
                "poll_interval_seconds": self._poll_interval_seconds,
                "lease_timeout_seconds": self._lease_timeout_seconds,
                "heartbeat_interval_seconds": self._heartbeat_interval_seconds,
                "registered_stages": sorted(
                    {*self._handlers.keys(), *self._context_handlers.keys()}
                ),
            },
        )
        try:
            while not self._stop_event.is_set():
                try:
                    step = self.run_once()
                except Exception as exc:
                    logger.exception(
                        "Worker poll iteration failed; retrying after delay",
                        extra={
                            "worker_id": self.worker_id,
                            "error_type": type(exc).__name__,
                        },
                    )
                    self._stop_event.wait(self._poll_interval_seconds)
                    continue

                if step.outcome == "idle":
                    self._stop_event.wait(self._poll_interval_seconds)
        finally:
            if self._on_shutdown is not None:
                self._on_shutdown()
            logger.info(
                "Stopped Kathayantra background worker",
                extra={"worker_id": self.worker_id},
            )
