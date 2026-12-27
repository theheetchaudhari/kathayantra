"""Phase 6 worker stage handlers: chunking, extraction, merging, and validation."""

from __future__ import annotations

import copy
import logging
import uuid
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.logging import redact_secrets
from app.db.models import ProcessingJob, Recording, TranscriptSegment
from app.services.chunking import (
    SegmentSnapshot,
    TranscriptChunk,
    build_transcript_chunks,
    format_chunk_for_prompt_with_aliases,
    resolve_segment_aliases,
)
from app.services.job_queue import complete_job_and_enqueue_next
from app.services.knowledge import (
    KnowledgeLeaseLostError,
    persist_validation_result,
    record_llm_usage_log,
    validate_and_normalize_knowledge,
)
from app.services.knowledge_prompts import (
    EXTRACTION_PROMPT_VERSION,
    MERGE_PROMPT_VERSION,
    ChunkExtractionPayload,
    MergedKnowledgePayload,
)
from app.services.sarvam_knowledge import (
    KnowledgeGenerationError,
    SarvamKnowledgeService,
)
from app.worker.handlers import (
    JobContext,
    JobExecutionResult,
    JobHandlerError,
    LeaseLostError,
)

logger = logging.getLogger(__name__)


def _sanitize_exc_message(exc: Exception, secrets: tuple[str, ...]) -> str:
    return redact_secrets(str(exc), secrets)


def _alias_merge_evidence_ids(
    chunk_outputs: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Replace UUID strings with compact E0/E1/... aliases before LLM merge."""
    uuid_to_alias: dict[str, str] = {}
    alias_to_uuid: dict[str, str] = {}

    def _alias(raw_id: Any) -> Any:
        if not isinstance(raw_id, str):
            return raw_id
        cleaned = raw_id.strip()
        if not cleaned:
            return raw_id
        existing = uuid_to_alias.get(cleaned)
        if existing is not None:
            return existing
        token = f"E{len(uuid_to_alias)}"
        uuid_to_alias[cleaned] = token
        alias_to_uuid[token] = cleaned
        return token

    aliased = copy.deepcopy(chunk_outputs)
    for chunk_out in aliased:
        for topic in chunk_out.get("topics") or []:
            if isinstance(topic, dict) and isinstance(
                topic.get("evidence_segment_ids"), list
            ):
                topic["evidence_segment_ids"] = [
                    _alias(x) for x in topic["evidence_segment_ids"]
                ]
        for item in chunk_out.get("knowledge_items") or []:
            if isinstance(item, dict) and isinstance(
                item.get("evidence_segment_ids"), list
            ):
                item["evidence_segment_ids"] = [
                    _alias(x) for x in item["evidence_segment_ids"]
                ]
    return aliased, alias_to_uuid


def _load_recording_segments(
    session: Session, recording_id: uuid.UUID
) -> tuple[SegmentSnapshot, ...]:
    rows = list(
        session.execute(
            select(TranscriptSegment)
            .where(TranscriptSegment.recording_id == recording_id)
            .order_by(TranscriptSegment.segment_index.asc(), TranscriptSegment.id.asc())
        )
        .scalars()
        .all()
    )
    return tuple(SegmentSnapshot.from_orm(row) for row in rows)


def _load_stage_job(
    session: Session, *, recording_id: uuid.UUID, stage: str
) -> ProcessingJob | None:
    return session.execute(
        select(ProcessingJob).where(
            ProcessingJob.recording_id == recording_id,
            ProcessingJob.stage == stage,
        )
    ).scalar_one_or_none()


def _log_llm_usage(
    session_factory: sessionmaker[Session],
    *,
    recording_id: uuid.UUID,
    job_id: uuid.UUID,
    model: str,
    operation: str,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    status: str,
) -> None:
    usage_session = session_factory()
    try:
        record_llm_usage_log(
            usage_session,
            recording_id=recording_id,
            job_id=job_id,
            model=model,
            operation=operation,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            status=status,
        )
    finally:
        usage_session.close()


class ChunkingJobHandler:
    """Deterministically chunks persisted transcript_segments and enqueues extraction."""

    def __init__(self, *, settings: Settings) -> None:
        self._settings = settings

    def __call__(
        self,
        session: Session,
        job: ProcessingJob,
        context: JobContext,
    ) -> JobExecutionResult:
        recording = session.get(Recording, job.recording_id)
        if recording is None:
            raise JobHandlerError("Recording no longer exists.", retryable=False)

        segments = _load_recording_segments(session, job.recording_id)
        context.assert_lease_held()

        if not segments:
            # Nothing to extract; finalize recording cleanly without burning LLM calls.
            outcome = complete_job_and_enqueue_next(
                session,
                job_id=job.id,
                worker_id=context.worker_id,
                expected_attempt=context.attempt,
                payload_patch={
                    "source_segment_count": 0,
                    "chunk_count": 0,
                    "chunks": [],
                    "skipped_empty_transcript": True,
                },
                mark_recording_completed=True,
            )
            if outcome is None:
                raise LeaseLostError("Worker lease was lost during chunking.")
            return JobExecutionResult(
                mark_recording_completed=True,
                already_finalized=True,
            )

        chunks = build_transcript_chunks(
            segments,
            max_tokens=self._settings.knowledge_chunk_max_tokens,
            overlap_tokens=self._settings.knowledge_chunk_overlap_tokens,
        )
        chunk_payload = {
            "source_segment_count": len(segments),
            "chunk_count": len(chunks),
            "max_tokens": self._settings.knowledge_chunk_max_tokens,
            "overlap_tokens": self._settings.knowledge_chunk_overlap_tokens,
            "chunks": [chunk.to_payload_dict() for chunk in chunks],
        }

        context.assert_lease_held()
        outcome = complete_job_and_enqueue_next(
            session,
            job_id=job.id,
            worker_id=context.worker_id,
            expected_attempt=context.attempt,
            payload_patch=chunk_payload,
            next_stage="extraction",
            next_stage_max_attempts=self._settings.worker_max_attempts,
            next_stage_prompt_version=EXTRACTION_PROMPT_VERSION,
            next_stage_model_name=self._settings.sarvam_knowledge_model,
        )
        if outcome is None:
            raise LeaseLostError("Worker lease was lost during chunking.")

        logger.info(
            "Chunked transcript and enqueued extraction job",
            extra={
                "worker_id": context.worker_id,
                "job_id": str(job.id),
                "recording_id": str(job.recording_id),
                "segment_count": len(segments),
                "chunk_count": len(chunks),
            },
        )
        return JobExecutionResult(
            mark_recording_completed=False,
            already_finalized=True,
        )


class ExtractionJobHandler:
    """Runs Sarvam 105B structured extraction per chunk with per-chunk stage caching."""

    def __init__(
        self,
        *,
        settings: Settings,
        knowledge_service: SarvamKnowledgeService,
        session_factory: sessionmaker[Session],
    ) -> None:
        self._settings = settings
        self._knowledge = knowledge_service
        self._session_factory = session_factory
        self._secrets = tuple(settings.secret_values())

    def __call__(
        self,
        session: Session,
        job: ProcessingJob,
        context: JobContext,
    ) -> JobExecutionResult:
        try:
            self._settings.require_sarvam_api_key()
        except ValueError as exc:
            raise JobHandlerError(
                _sanitize_exc_message(exc, self._secrets),
                retryable=False,
            ) from None

        recording = session.get(Recording, job.recording_id)
        if recording is None:
            raise JobHandlerError("Recording no longer exists.", retryable=False)

        chunking_job = _load_stage_job(
            session, recording_id=job.recording_id, stage="chunking"
        )
        if chunking_job is None or chunking_job.status != "completed":
            raise JobHandlerError(
                "Prerequisite chunking stage is missing or not completed.",
                retryable=False,
            )

        raw_chunks = (chunking_job.payload or {}).get("chunks")
        if not isinstance(raw_chunks, list) or not raw_chunks:
            raise JobHandlerError(
                "Chunking job payload contains no transcript chunks.",
                retryable=False,
            )

        try:
            chunks = [TranscriptChunk.from_payload_dict(item) for item in raw_chunks]
        except KeyError, TypeError, ValueError:
            raise JobHandlerError(
                "Chunking job payload contains malformed chunk metadata.",
                retryable=False,
            ) from None

        segments = _load_recording_segments(session, job.recording_id)
        segments_by_id = {str(seg.id): seg for seg in segments}

        recording_title = recording.title
        detected_language = recording.detected_language
        existing_payload = dict(job.payload or {})
        session.rollback()

        cached_results_raw = existing_payload.get("chunk_results")
        cached_results: dict[str, dict[str, Any]] = (
            dict(cached_results_raw) if isinstance(cached_results_raw, dict) else {}
        )
        total_chunks = len(chunks)
        total_input_tokens = 0
        total_output_tokens = 0
        cache_hits = 0

        for chunk in chunks:
            context.assert_lease_held()
            chunk_key = str(chunk.chunk_index)
            cached_entry = cached_results.get(chunk_key)
            if (
                isinstance(cached_entry, dict)
                and cached_entry.get("prompt_version") == EXTRACTION_PROMPT_VERSION
                and cached_entry.get("model") == self._knowledge.model
                and isinstance(cached_entry.get("output"), dict)
            ):
                try:
                    ChunkExtractionPayload.model_validate(cached_entry["output"])
                except ValidationError:
                    cached_entry = None
                else:
                    cache_hits += 1
                    total_input_tokens += int(cached_entry.get("input_tokens") or 0)
                    total_output_tokens += int(cached_entry.get("output_tokens") or 0)
                    continue

            if context.stop_event.is_set():
                raise JobHandlerError(
                    "Worker shutdown requested before extracting next chunk.",
                    retryable=True,
                )

            try:
                formatted_transcript, alias_to_uuid = (
                    format_chunk_for_prompt_with_aliases(chunk, segments_by_id)
                )
            except ValueError as exc:
                raise JobHandlerError(
                    _sanitize_exc_message(exc, self._secrets),
                    retryable=False,
                ) from None

            try:
                call_result = self._knowledge.extract_chunk_knowledge(
                    recording_title=recording_title,
                    detected_language=detected_language,
                    chunk_index=chunk.chunk_index,
                    total_chunks=total_chunks,
                    formatted_transcript=formatted_transcript,
                )
            except KnowledgeGenerationError as exc:
                _log_llm_usage(
                    self._session_factory,
                    recording_id=job.recording_id,
                    job_id=job.id,
                    model=self._knowledge.model,
                    operation="knowledge_extraction",
                    input_tokens=exc.input_tokens,
                    output_tokens=exc.output_tokens,
                    status="error",
                )
                raise JobHandlerError(
                    _sanitize_exc_message(exc, self._secrets),
                    retryable=exc.retryable,
                    retry_after_seconds=exc.retry_after_seconds,
                ) from None

            _log_llm_usage(
                self._session_factory,
                recording_id=job.recording_id,
                job_id=job.id,
                model=call_result.model,
                operation="knowledge_extraction",
                input_tokens=call_result.input_tokens,
                output_tokens=call_result.output_tokens,
                status="success",
            )

            total_input_tokens += call_result.input_tokens or 0
            total_output_tokens += call_result.output_tokens or 0

            resolved_payload = resolve_segment_aliases(
                call_result.payload, alias_to_uuid
            )
            cached_results[chunk_key] = {
                "chunk_index": chunk.chunk_index,
                "prompt_version": EXTRACTION_PROMPT_VERSION,
                "model": call_result.model,
                "request_id": call_result.request_id,
                "input_tokens": call_result.input_tokens,
                "output_tokens": call_result.output_tokens,
                "latency_seconds": call_result.latency_seconds,
                "used_json_object_fallback": call_result.used_json_object_fallback,
                "output": resolved_payload.model_dump(mode="json"),
            }
            # Persist incrementally so retries skip already-succeeded chunks.
            context.persist_payload_patch(
                {
                    "chunk_count": total_chunks,
                    "chunk_results": cached_results,
                },
                model_name=call_result.model,
            )

        context.assert_lease_held()
        outcome = complete_job_and_enqueue_next(
            session,
            job_id=job.id,
            worker_id=context.worker_id,
            expected_attempt=context.attempt,
            payload_patch={
                "chunk_count": total_chunks,
                "chunk_results": cached_results,
                "cache_hits": cache_hits,
                "total_input_tokens": total_input_tokens,
                "total_output_tokens": total_output_tokens,
            },
            prompt_version=EXTRACTION_PROMPT_VERSION,
            model_name=self._knowledge.model,
            next_stage="merging",
            next_stage_max_attempts=self._settings.worker_max_attempts,
            next_stage_prompt_version=MERGE_PROMPT_VERSION,
            next_stage_model_name=self._knowledge.model,
        )
        if outcome is None:
            raise LeaseLostError("Worker lease was lost during extraction.")

        logger.info(
            "Completed chunked knowledge extraction and enqueued merging job",
            extra={
                "worker_id": context.worker_id,
                "job_id": str(job.id),
                "recording_id": str(job.recording_id),
                "chunk_count": total_chunks,
                "cache_hits": cache_hits,
                "total_input_tokens": total_input_tokens,
                "total_output_tokens": total_output_tokens,
            },
        )
        return JobExecutionResult(
            mark_recording_completed=False,
            already_finalized=True,
        )


class MergingJobHandler:
    """Consolidates chunk extractions into a global hierarchy and overview."""

    def __init__(
        self,
        *,
        settings: Settings,
        knowledge_service: SarvamKnowledgeService,
        session_factory: sessionmaker[Session],
    ) -> None:
        self._settings = settings
        self._knowledge = knowledge_service
        self._session_factory = session_factory
        self._secrets = tuple(settings.secret_values())

    def __call__(
        self,
        session: Session,
        job: ProcessingJob,
        context: JobContext,
    ) -> JobExecutionResult:
        recording = session.get(Recording, job.recording_id)
        if recording is None:
            raise JobHandlerError("Recording no longer exists.", retryable=False)

        extraction_job = _load_stage_job(
            session, recording_id=job.recording_id, stage="extraction"
        )
        if extraction_job is None or extraction_job.status != "completed":
            raise JobHandlerError(
                "Prerequisite extraction stage is missing or not completed.",
                retryable=False,
            )

        raw_chunk_results = (extraction_job.payload or {}).get("chunk_results")
        if not isinstance(raw_chunk_results, dict) or not raw_chunk_results:
            raise JobHandlerError(
                "Extraction job payload contains no chunk results.",
                retryable=False,
            )

        ordered_entries = sorted(
            raw_chunk_results.values(),
            key=lambda entry: int(entry.get("chunk_index", 0)),
        )
        chunk_outputs: list[dict[str, Any]] = []
        for entry in ordered_entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("output"), dict):
                raise JobHandlerError(
                    "Extraction job payload contains malformed chunk output.",
                    retryable=False,
                )
            chunk_outputs.append(entry["output"])

        recording_title = recording.title
        detected_language = recording.detected_language
        existing_payload = dict(job.payload or {})
        session.rollback()

        merged_payload_dict: dict[str, Any] | None = None
        merge_mode = "cached"
        input_tokens: int | None = None
        output_tokens: int | None = None
        request_id: str | None = None
        model_used = self._knowledge.model

        # Reuse cached merge result if prompt_version matches.
        cached_merged = existing_payload.get("merged_result")
        if (
            isinstance(cached_merged, dict)
            and existing_payload.get("merge_prompt_version") == MERGE_PROMPT_VERSION
        ):
            try:
                MergedKnowledgePayload.model_validate(cached_merged)
                merged_payload_dict = cached_merged
            except ValidationError:
                merged_payload_dict = None

        if merged_payload_dict is None:
            single_chunk_overview = (
                (chunk_outputs[0].get("chunk_overview") or "").strip()
                if len(chunk_outputs) == 1
                else ""
            )
            if len(chunk_outputs) == 1 and single_chunk_overview:
                # Avoid a redundant LLM call when one chunk already captured the recording.
                single_merged = MergedKnowledgePayload(
                    overview=single_chunk_overview,
                    topics=chunk_outputs[0].get("topics", []),
                    knowledge_items=chunk_outputs[0].get("knowledge_items", []),
                )
                merged_payload_dict = single_merged.model_dump(mode="json")
                merge_mode = "single_chunk_passthrough"
            else:
                try:
                    self._settings.require_sarvam_api_key()
                except ValueError as exc:
                    raise JobHandlerError(
                        _sanitize_exc_message(exc, self._secrets),
                        retryable=False,
                    ) from None

                aliased_chunks, merge_alias_map = _alias_merge_evidence_ids(
                    chunk_outputs
                )
                context.assert_lease_held()
                try:
                    call_result = self._knowledge.merge_knowledge(
                        recording_title=recording_title,
                        detected_language=detected_language,
                        chunk_extractions=aliased_chunks,
                    )
                except KnowledgeGenerationError as exc:
                    _log_llm_usage(
                        self._session_factory,
                        recording_id=job.recording_id,
                        job_id=job.id,
                        model=self._knowledge.model,
                        operation="knowledge_merge",
                        input_tokens=exc.input_tokens,
                        output_tokens=exc.output_tokens,
                        status="error",
                    )
                    raise JobHandlerError(
                        _sanitize_exc_message(exc, self._secrets),
                        retryable=exc.retryable,
                        retry_after_seconds=exc.retry_after_seconds,
                    ) from None

                _log_llm_usage(
                    self._session_factory,
                    recording_id=job.recording_id,
                    job_id=job.id,
                    model=call_result.model,
                    operation="knowledge_merge",
                    input_tokens=call_result.input_tokens,
                    output_tokens=call_result.output_tokens,
                    status="success",
                )
                resolved_merge = resolve_segment_aliases(
                    call_result.payload, merge_alias_map
                )
                merged_payload_dict = resolved_merge.model_dump(mode="json")
                merge_mode = "llm_merge"
                input_tokens = call_result.input_tokens
                output_tokens = call_result.output_tokens
                request_id = call_result.request_id
                model_used = call_result.model

        context.assert_lease_held()
        outcome = complete_job_and_enqueue_next(
            session,
            job_id=job.id,
            worker_id=context.worker_id,
            expected_attempt=context.attempt,
            payload_patch={
                "source_chunk_count": len(chunk_outputs),
                "merge_mode": merge_mode,
                "merge_prompt_version": MERGE_PROMPT_VERSION,
                "sarvam_request_id": request_id,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "merged_result": merged_payload_dict,
            },
            prompt_version=MERGE_PROMPT_VERSION,
            model_name=model_used,
            next_stage="validation",
            next_stage_max_attempts=self._settings.worker_max_attempts,
        )
        if outcome is None:
            raise LeaseLostError("Worker lease was lost during merging.")

        logger.info(
            "Completed knowledge merge and enqueued validation job",
            extra={
                "worker_id": context.worker_id,
                "job_id": str(job.id),
                "recording_id": str(job.recording_id),
                "source_chunk_count": len(chunk_outputs),
                "merge_mode": merge_mode,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
            },
        )
        return JobExecutionResult(
            mark_recording_completed=False,
            already_finalized=True,
        )


class ValidationJobHandler:
    """Deterministically validates evidence IDs against PostgreSQL and persists knowledge."""

    def __call__(
        self,
        session: Session,
        job: ProcessingJob,
        context: JobContext,
    ) -> JobExecutionResult:
        recording = session.get(Recording, job.recording_id)
        if recording is None:
            raise JobHandlerError("Recording no longer exists.", retryable=False)

        merging_job = _load_stage_job(
            session, recording_id=job.recording_id, stage="merging"
        )
        if merging_job is None or merging_job.status != "completed":
            raise JobHandlerError(
                "Prerequisite merging stage is missing or not completed.",
                retryable=False,
            )

        raw_merged = (merging_job.payload or {}).get("merged_result")
        if not isinstance(raw_merged, dict):
            raise JobHandlerError(
                "Merging job payload is missing merged_result.",
                retryable=False,
            )

        try:
            merged_payload = MergedKnowledgePayload.model_validate(raw_merged)
        except ValidationError:
            raise JobHandlerError(
                "Merging job payload failed schema validation.",
                retryable=False,
            ) from None

        segments = _load_recording_segments(session, job.recording_id)
        bundle = validate_and_normalize_knowledge(merged_payload, segments)

        context.assert_lease_held()
        try:
            persist_validation_result(
                session,
                job_id=job.id,
                worker_id=context.worker_id,
                expected_attempt=context.attempt,
                recording_id=job.recording_id,
                bundle=bundle,
                mark_recording_completed=True,
            )
        except KnowledgeLeaseLostError:
            raise LeaseLostError(
                "Worker lease was lost during validation persistence."
            ) from None

        logger.info(
            "Validated and persisted recording knowledge",
            extra={
                "worker_id": context.worker_id,
                "job_id": str(job.id),
                "recording_id": str(job.recording_id),
                **bundle.metrics.to_dict(),
            },
        )
        return JobExecutionResult(
            mark_recording_completed=True,
            already_finalized=True,
        )
