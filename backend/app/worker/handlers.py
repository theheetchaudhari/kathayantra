"""Stage job handlers for the Kathayantra background worker.

Phase 4 provides a placeholder transcription handler only. Sarvam Saaras V4
and Sarvam 105B integrations are intentionally deferred to Phases 5 and 6.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.db.models import ProcessingJob

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class JobExecutionResult:
    """Outcome returned by a stage handler to guide queue completion."""

    mark_recording_completed: bool = False


class JobHandlerError(Exception):
    """Controlled processing error with explicit retryability semantics."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


JobHandler = Callable[[Session, ProcessingJob], JobExecutionResult]


def placeholder_transcription_handler(
    _session: Session, job: ProcessingJob
) -> JobExecutionResult:
    """Phase 4 placeholder handler proving end-to-end queue claim and completion.

    Does not invoke Sarvam or fabricate transcript/knowledge records.
    Phase 5 will replace this with real Sarvam Saaras V4 Batch transcription
    and multi-stage job chaining.
    """
    logger.info(
        "Executed Phase 4 placeholder handler for job",
        extra={
            "job_id": str(job.id),
            "recording_id": str(job.recording_id),
            "stage": job.stage,
            "attempt": job.attempts,
        },
    )
    return JobExecutionResult(mark_recording_completed=True)


def build_default_handlers() -> dict[str, JobHandler]:
    """Return the default Phase 4 handler registry."""
    return {
        "transcription": placeholder_transcription_handler,
    }
