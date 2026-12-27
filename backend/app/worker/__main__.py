"""CLI entrypoint for the Kathayantra background worker (`python -m app.worker`)."""

from __future__ import annotations

import argparse
import logging
import sys

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import dispose_engine, get_session_factory
from app.services.sarvam_knowledge import SarvamKnowledgeService
from app.services.sarvam_transcription import SarvamTranscriptionService
from app.services.storage import SupabaseStorageService
from app.services.supabase_client import get_supabase_client
from app.worker.knowledge_handlers import (
    ChunkingJobHandler,
    ExtractionJobHandler,
    MergingJobHandler,
    ValidationJobHandler,
)
from app.worker.runner import ProcessingWorker
from app.worker.transcription_handler import TranscriptionJobHandler

logger = logging.getLogger(__name__)


def build_worker() -> ProcessingWorker:
    """Construct a ProcessingWorker configured from application settings."""
    settings = get_settings()
    secrets = tuple(settings.secret_values())
    configure_logging(level=settings.log_level, secrets=secrets)
    settings.require_database_url()
    session_factory = get_session_factory()
    storage_service = SupabaseStorageService(
        get_supabase_client(),
        bucket_name=settings.storage_bucket_recordings,
    )
    sarvam_service = SarvamTranscriptionService(settings)
    knowledge_service = SarvamKnowledgeService(settings)
    transcription_handler = TranscriptionJobHandler(
        settings=settings,
        storage_service=storage_service,
        sarvam_service=sarvam_service,
        session_factory=session_factory,
    )
    chunking_handler = ChunkingJobHandler(settings=settings)
    extraction_handler = ExtractionJobHandler(
        settings=settings,
        knowledge_service=knowledge_service,
        session_factory=session_factory,
    )
    merging_handler = MergingJobHandler(
        settings=settings,
        knowledge_service=knowledge_service,
        session_factory=session_factory,
    )
    validation_handler = ValidationJobHandler()
    return ProcessingWorker(
        session_factory=session_factory,
        worker_id=settings.worker_id,
        context_handlers={
            "transcription": transcription_handler,
            "chunking": chunking_handler,
            "extraction": extraction_handler,
            "merging": merging_handler,
            "validation": validation_handler,
        },
        poll_interval_seconds=settings.worker_poll_interval_seconds,
        lease_timeout_seconds=settings.worker_lease_timeout_seconds,
        heartbeat_interval_seconds=settings.worker_heartbeat_interval_seconds,
        retry_base_delay_seconds=settings.worker_retry_base_delay_seconds,
        retry_max_delay_seconds=settings.worker_retry_max_delay_seconds,
        secrets=secrets,
        on_shutdown=dispose_engine,
    )


def main(argv: list[str] | None = None) -> int:
    """Parse CLI flags and run the background worker."""
    parser = argparse.ArgumentParser(
        prog="python -m app.worker",
        description="Run the Kathayantra PostgreSQL-backed background worker.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single lease recovery and job claim/execution pass, then exit.",
    )
    args = parser.parse_args(argv)

    worker = build_worker()
    if args.once:
        try:
            result = worker.run_once()
            logger.info(
                "Completed single worker pass",
                extra={
                    "worker_id": worker.worker_id,
                    "outcome": result.outcome,
                    "job_id": result.job_id,
                    "recovered_retried": result.recovered_retried,
                    "recovered_failed": result.recovered_failed,
                },
            )
            return 0
        finally:
            dispose_engine()

    worker.run_forever(install_signals=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
