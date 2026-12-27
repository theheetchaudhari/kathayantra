"""Stage job handler contracts and execution context for the Kathayantra worker."""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import ProcessingJob

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class JobExecutionResult:
    """Outcome returned by a stage handler to guide queue completion."""

    mark_recording_completed: bool = False
    already_finalized: bool = False


class JobHandlerError(Exception):
    """Controlled processing error with explicit retryability semantics."""

    def __init__(
        self,
        message: str,
        *,
        retryable: bool = True,
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds


class LeaseLostError(RuntimeError):
    """Raised when the worker no longer holds the lease for the running job."""


@dataclass(slots=True)
class JobContext:
    """Lease-aware execution context passed to long-running context handlers."""

    worker_id: str
    job_id: uuid.UUID
    recording_id: uuid.UUID
    attempt: int
    stop_event: threading.Event
    lease_lost_event: threading.Event = field(default_factory=threading.Event)
    _renew_fn: Callable[[], bool] = field(default=lambda: True)
    _payload_patch_fn: Callable[[dict[str, Any], tuple[str, ...], str | None], bool] = (
        field(default=lambda _patch, _remove, _model: True)
    )

    def is_lease_lost(self) -> bool:
        """Return True if a heartbeat or fenced DB write detected lease loss."""
        return self.lease_lost_event.is_set()

    def assert_lease_held(self) -> None:
        """Raise LeaseLostError immediately if lease ownership has been lost."""
        if self.lease_lost_event.is_set():
            raise LeaseLostError("Worker lease was lost during job execution.")

    def renew_lease(self) -> bool:
        """Perform an explicit lease renewal check using a dedicated short-lived session."""
        if self.lease_lost_event.is_set():
            return False
        renewed = self._renew_fn()
        if not renewed:
            self.lease_lost_event.set()
        return renewed

    def persist_payload_patch(
        self,
        payload_patch: dict[str, Any],
        *,
        remove_keys: tuple[str, ...] = (),
        model_name: str | None = None,
    ) -> None:
        """Persist job payload metadata immediately under lease fencing.

        Raises LeaseLostError if the worker no longer owns the job lease.
        """
        self.assert_lease_held()
        updated = self._payload_patch_fn(payload_patch, remove_keys, model_name)
        if not updated:
            self.lease_lost_event.set()
            raise LeaseLostError(
                "Worker lease was lost before persisting job metadata."
            )


JobHandler = Callable[[Session, ProcessingJob], JobExecutionResult]
ContextJobHandler = Callable[[Session, ProcessingJob, JobContext], JobExecutionResult]


def build_default_handlers() -> dict[str, JobHandler]:
    """Return an empty legacy handler registry.

    Phase 5 registers the real Sarvam Saaras V4 transcription handler as a
    context-aware handler via `app.worker.__main__.build_worker()`.
    """
    return {}
