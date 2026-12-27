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

from sqlalchemy.orm import Session, sessionmaker

from app.services.job_queue import (
    claim_next_job,
    complete_job,
    fail_job,
    recover_expired_leases,
)
from app.worker.handlers import (
    JobHandler,
    JobHandlerError,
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


class ProcessingWorker:
    """PostgreSQL-backed background worker consuming public.processing_jobs."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        worker_id: str | None = None,
        handlers: Mapping[str, JobHandler] | None = None,
        poll_interval_seconds: float = 2.0,
        lease_timeout_seconds: int = 600,
        retry_base_delay_seconds: int = 30,
        retry_max_delay_seconds: int = 900,
        secrets: tuple[str, ...] = (),
        on_shutdown: Callable[[], None] | None = None,
    ) -> None:
        self.worker_id = worker_id or default_worker_id()
        self._session_factory = session_factory
        self._handlers: dict[str, JobHandler] = dict(
            handlers if handlers is not None else build_default_handlers()
        )
        self._poll_interval_seconds = poll_interval_seconds
        self._lease_timeout_seconds = lease_timeout_seconds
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

        handler = self._handlers.get(stage)
        if handler is None:
            return self._record_failure(
                job_id=job_id,
                recording_id=recording_id,
                stage=stage,
                error_message=f"No handler registered for stage '{stage}'.",
                retryable=False,
                recovered_retried=recovered_retried,
                recovered_failed=recovered_failed,
            )

        started = time.perf_counter()
        exec_session = self._session_factory()
        try:
            result = handler(exec_session, job)
            exec_session.commit()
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
                    "attempt": attempt,
                },
            )
            return self._record_failure(
                job_id=job_id,
                recording_id=recording_id,
                stage=stage,
                error_message=str(exc),
                retryable=exc.retryable,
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
                error_message=f"{type(exc).__name__}: {exc}",
                retryable=True,
                recovered_retried=recovered_retried,
                recovered_failed=recovered_failed,
            )
        finally:
            exec_session.close()

        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        finish_session = self._session_factory()
        try:
            updated = complete_job(
                finish_session,
                job_id=job_id,
                worker_id=self.worker_id,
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
        error_message: str,
        retryable: bool,
        recovered_retried: int,
        recovered_failed: int,
    ) -> WorkerStepResult:
        session = self._session_factory()
        try:
            updated = fail_job(
                session,
                job_id=job_id,
                worker_id=self.worker_id,
                error_message=error_message,
                retryable=retryable,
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
                "registered_stages": sorted(self._handlers.keys()),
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
