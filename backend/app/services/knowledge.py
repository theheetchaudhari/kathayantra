"""Deterministic evidence validation and atomic, lease-fenced knowledge persistence."""

from __future__ import annotations

import logging
import math
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.lifecycle import assert_job_transition, assert_recording_transition
from app.db.models import (
    ApiUsageLog,
    EvidenceLink,
    KnowledgeItem,
    ProcessingJob,
    Recording,
    Topic,
)
from app.services.chunking import SegmentSnapshot
from app.services.job_queue import utc_now
from app.services.knowledge_prompts import (
    KnowledgeItemType,
    MergedKnowledgePayload,
)

logger = logging.getLogger(__name__)

_MAX_TOPIC_DEPTH = 3  # root (0) -> child (1) -> grandchild (2)
_TRAILING_PUNCT_RE = re.compile(r"[\s.!?,;:।॥]+$")
_MULTI_SPACE_RE = re.compile(r"\s+")
_CONFIDENCE_QUANT = Decimal("0.001")


class KnowledgeLeaseLostError(RuntimeError):
    """Raised when a worker loses ownership of a job before knowledge commit."""


@dataclass(frozen=True, slots=True)
class ValidatedTopic:
    """Validated topic node ready for persistence in public.topics."""

    temp_id: str
    parent_temp_id: str | None
    title: str
    summary: str | None
    order_index: int
    evidence_segment_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ValidatedKnowledgeItem:
    """Validated grounded knowledge item ready for public.knowledge_items."""

    item_type: KnowledgeItemType
    topic_temp_id: str | None
    content: str
    confidence: Decimal | None
    evidence_segment_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ValidationMetrics:
    """Deterministic audit counts stored in processing_jobs.payload."""

    raw_topics_count: int = 0
    validated_topics_count: int = 0
    raw_items_count: int = 0
    validated_items_count: int = 0
    evidence_links_count: int = 0
    dropped_invalid_evidence_refs: int = 0
    dropped_unsupported_items: int = 0
    dropped_empty_topics: int = 0
    dropped_cycle_topics: int = 0
    deduped_items: int = 0
    unlinked_item_topic_refs: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "raw_topics_count": self.raw_topics_count,
            "validated_topics_count": self.validated_topics_count,
            "raw_items_count": self.raw_items_count,
            "validated_items_count": self.validated_items_count,
            "evidence_links_count": self.evidence_links_count,
            "dropped_invalid_evidence_refs": self.dropped_invalid_evidence_refs,
            "dropped_unsupported_items": self.dropped_unsupported_items,
            "dropped_empty_topics": self.dropped_empty_topics,
            "dropped_cycle_topics": self.dropped_cycle_topics,
            "deduped_items": self.deduped_items,
            "unlinked_item_topic_refs": self.unlinked_item_topic_refs,
        }


@dataclass(frozen=True, slots=True)
class ValidatedKnowledgeBundle:
    """Complete deterministically validated knowledge graph for one recording."""

    overview: str | None
    topics: tuple[ValidatedTopic, ...]
    knowledge_items: tuple[ValidatedKnowledgeItem, ...]
    metrics: ValidationMetrics


def _normalize_optional_text(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = _MULTI_SPACE_RE.sub(" ", raw.strip())
    return cleaned if cleaned else None


def _normalize_dedup_key(text: str) -> str:
    collapsed = _MULTI_SPACE_RE.sub(" ", text.strip().lower())
    return _TRAILING_PUNCT_RE.sub("", collapsed)


def _normalize_confidence(raw: float | None) -> Decimal | None:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = float(raw)
    except TypeError, ValueError:
        return None
    if not math.isfinite(value):
        return None
    clamped = max(0.0, min(1.0, value))
    return Decimal(str(clamped)).quantize(_CONFIDENCE_QUANT, rounding=ROUND_HALF_UP)


def _canonicalize_evidence_ids(
    raw_ids: Sequence[str],
    valid_segments_by_id: dict[str, SegmentSnapshot],
) -> tuple[tuple[str, ...], int]:
    """Validate candidate evidence UUIDs strictly against same-recording DB segments.

    Returns (ordered_unique_valid_ids, dropped_count).
    """
    valid: dict[str, SegmentSnapshot] = {}
    dropped = 0
    seen_invalid: set[str] = set()
    for raw_id in raw_ids:
        if not isinstance(raw_id, str):
            dropped += 1
            continue
        candidate = raw_id.strip()
        if not candidate:
            dropped += 1
            continue
        try:
            canonical = str(uuid.UUID(candidate))
        except ValueError:
            dropped += 1
            continue
        seg = valid_segments_by_id.get(canonical)
        if seg is None:
            # Count every rejected/cross-recording reference (even repeated hallucinated IDs).
            if canonical not in seen_invalid:
                seen_invalid.add(canonical)
            dropped += 1
            continue
        valid[canonical] = seg

    ordered_ids = tuple(
        seg_id
        for seg_id, _seg in sorted(
            valid.items(),
            key=lambda kv: (kv[1].segment_index, kv[1].start_ms, kv[0]),
        )
    )
    return ordered_ids, dropped


def _merge_ordered_evidence_ids(
    left: Sequence[str],
    right: Sequence[str],
    valid_segments_by_id: dict[str, SegmentSnapshot],
) -> tuple[str, ...]:
    merged = set(left) | set(right)
    return tuple(
        sorted(
            merged,
            key=lambda sid: (
                valid_segments_by_id[sid].segment_index,
                valid_segments_by_id[sid].start_ms,
                sid,
            ),
        )
    )


def _break_topic_cycles_and_clamp_depth(
    parent_map: dict[str, str | None],
    *,
    max_depth: int,
) -> tuple[dict[str, str | None], int]:
    """Remove self-parents, dangling refs, cycles, and enforce max hierarchy depth."""
    cleaned: dict[str, str | None] = {}
    cycle_breaks = 0

    for temp_id, raw_parent in parent_map.items():
        if raw_parent is None or raw_parent not in parent_map:
            cleaned[temp_id] = None
        elif raw_parent == temp_id:
            cleaned[temp_id] = None
            cycle_breaks += 1
        else:
            cleaned[temp_id] = raw_parent

    # Detect and break multi-node cycles deterministically.
    for temp_id in list(cleaned.keys()):
        visited: set[str] = {temp_id}
        curr = cleaned[temp_id]
        while curr is not None:
            if curr in visited:
                cleaned[temp_id] = None
                cycle_breaks += 1
                break
            visited.add(curr)
            curr = cleaned.get(curr)

    # Clamp depth so hierarchy stays bounded (root = 0, child = 1, ..., max_depth - 1).
    def _depth(node_id: str) -> int:
        depth = 0
        curr = cleaned.get(node_id)
        while curr is not None and depth <= len(cleaned):
            depth += 1
            curr = cleaned.get(curr)
        return depth

    max_allowed_depth = max(0, max_depth - 1)
    for node_id in list(cleaned.keys()):
        while cleaned[node_id] is not None and _depth(node_id) > max_allowed_depth:
            parent_id = cleaned[node_id]
            cleaned[node_id] = cleaned.get(parent_id) if parent_id else None

    return cleaned, cycle_breaks


def validate_and_normalize_knowledge(
    merged: MergedKnowledgePayload,
    segments: Sequence[SegmentSnapshot],
    *,
    max_topic_depth: int = _MAX_TOPIC_DEPTH,
) -> ValidatedKnowledgeBundle:
    """Deterministically validate merged LLM output against authoritative DB segments.

    Guarantees:
    - Every persisted evidence ID belongs to `segments` (same recording only).
    - Items with zero valid evidence references are dropped (never fabricated).
    - Topics with zero valid evidence and no kept descendant topics are dropped.
    - No self-parenting, dangling parent references, or hierarchy cycles exist.
    - Near-duplicate items are merged deterministically preserving union of evidence.
    - Confidence values are finite and quantized to `NUMERIC(4, 3)` in `[0, 1]`.
    """
    valid_segments_by_id: dict[str, SegmentSnapshot] = {
        str(seg.id): seg for seg in segments
    }
    overview = _normalize_optional_text(merged.overview)

    raw_topics_count = len(merged.topics)
    raw_items_count = len(merged.knowledge_items)
    dropped_invalid_evidence = 0
    dropped_unsupported_items = 0
    dropped_empty_topics = 0
    deduped_items = 0
    unlinked_topic_refs = 0

    # 1. Normalize candidate topics and validate evidence IDs.
    topic_entries: dict[str, dict[str, Any]] = {}
    parent_map: dict[str, str | None] = {}
    for idx, cand in enumerate(merged.topics):
        title = _normalize_optional_text(cand.title)
        if not title:
            dropped_empty_topics += 1
            continue
        temp_id = cand.temp_id.strip()
        if not temp_id:
            dropped_empty_topics += 1
            continue
        ev_ids, dropped_count = _canonicalize_evidence_ids(
            cand.evidence_segment_ids, valid_segments_by_id
        )
        dropped_invalid_evidence += dropped_count

        if temp_id in topic_entries:
            existing = topic_entries[temp_id]
            existing["evidence_ids"] = _merge_ordered_evidence_ids(
                existing["evidence_ids"], ev_ids, valid_segments_by_id
            )
            if not existing["summary"] and cand.summary:
                existing["summary"] = _normalize_optional_text(cand.summary)
            continue

        parent_raw = cand.parent_temp_id.strip() if cand.parent_temp_id else None
        topic_entries[temp_id] = {
            "temp_id": temp_id,
            "title": title,
            "summary": _normalize_optional_text(cand.summary),
            "raw_order": cand.order_index if cand.order_index >= 0 else idx,
            "evidence_ids": ev_ids,
        }
        parent_map[temp_id] = parent_raw or None

    parent_map, dropped_cycle_topics = _break_topic_cycles_and_clamp_depth(
        parent_map, max_depth=max_topic_depth
    )

    # 2. Iteratively prune unsupported leaf topics (no evidence and no kept child).
    kept_topic_ids = set(topic_entries.keys())
    while True:
        parents_with_children = {
            parent_map[tid]
            for tid in kept_topic_ids
            if parent_map.get(tid) in kept_topic_ids
        }
        to_remove = [
            tid
            for tid in kept_topic_ids
            if not topic_entries[tid]["evidence_ids"]
            and tid not in parents_with_children
        ]
        if not to_remove:
            break
        for tid in to_remove:
            kept_topic_ids.remove(tid)
            dropped_empty_topics += 1

    # Re-home children whose parent was removed (should be none after leaf pruning,
    # kept as an explicit safety invariant).
    final_parent_map: dict[str, str | None] = {
        tid: (parent_map[tid] if parent_map.get(tid) in kept_topic_ids else None)
        for tid in kept_topic_ids
    }

    def _earliest_seg_idx(tid: str) -> int:
        ev = topic_entries[tid]["evidence_ids"]
        if not ev:
            return 10**9
        return valid_segments_by_id[ev[0]].segment_index

    # Sort deterministically by parent level, original order, earliest segment, title.
    children_by_parent: dict[str | None, list[str]] = {}
    for tid in kept_topic_ids:
        children_by_parent.setdefault(final_parent_map[tid], []).append(tid)

    validated_topics: list[ValidatedTopic] = []
    queue: list[str | None] = [None]
    while queue:
        current_parent = queue.pop(0)
        siblings = sorted(
            children_by_parent.get(current_parent, []),
            key=lambda tid: (
                topic_entries[tid]["raw_order"],
                _earliest_seg_idx(tid),
                topic_entries[tid]["title"].lower(),
                tid,
            ),
        )
        for sibling_order, tid in enumerate(siblings):
            entry = topic_entries[tid]
            validated_topics.append(
                ValidatedTopic(
                    temp_id=tid,
                    parent_temp_id=current_parent,
                    title=entry["title"],
                    summary=entry["summary"],
                    order_index=sibling_order,
                    evidence_segment_ids=entry["evidence_ids"],
                )
            )
            queue.append(tid)

    # 3. Validate, ground, and deduplicate knowledge items.
    dedup_map: dict[tuple[str, str], dict[str, Any]] = {}
    ordered_item_keys: list[tuple[str, str]] = []
    for item in merged.knowledge_items:
        content = _normalize_optional_text(item.content)
        if not content:
            dropped_unsupported_items += 1
            continue

        ev_ids, dropped_count = _canonicalize_evidence_ids(
            item.evidence_segment_ids, valid_segments_by_id
        )
        dropped_invalid_evidence += dropped_count

        if not ev_ids:
            # Strict grounding: never persist an unsupported claim.
            dropped_unsupported_items += 1
            continue

        topic_ref = item.topic_temp_id.strip() if item.topic_temp_id else None
        if topic_ref and topic_ref not in kept_topic_ids:
            topic_ref = None
            unlinked_topic_refs += 1

        confidence = _normalize_confidence(item.confidence)
        dedup_key = (item.item_type, _normalize_dedup_key(content))

        if dedup_key in dedup_map:
            existing = dedup_map[dedup_key]
            existing["evidence_ids"] = _merge_ordered_evidence_ids(
                existing["evidence_ids"], ev_ids, valid_segments_by_id
            )
            if confidence is not None and (
                existing["confidence"] is None or confidence > existing["confidence"]
            ):
                existing["confidence"] = confidence
            if existing["topic_temp_id"] is None and topic_ref is not None:
                existing["topic_temp_id"] = topic_ref
            deduped_items += 1
            continue

        dedup_map[dedup_key] = {
            "item_type": item.item_type,
            "topic_temp_id": topic_ref,
            "content": content,
            "confidence": confidence,
            "evidence_ids": ev_ids,
        }
        ordered_item_keys.append(dedup_key)

    validated_items = tuple(
        ValidatedKnowledgeItem(
            item_type=dedup_map[key]["item_type"],
            topic_temp_id=dedup_map[key]["topic_temp_id"],
            content=dedup_map[key]["content"],
            confidence=dedup_map[key]["confidence"],
            evidence_segment_ids=dedup_map[key]["evidence_ids"],
        )
        for key in ordered_item_keys
    )

    evidence_links_count = sum(
        len(t.evidence_segment_ids) for t in validated_topics
    ) + sum(len(i.evidence_segment_ids) for i in validated_items)

    metrics = ValidationMetrics(
        raw_topics_count=raw_topics_count,
        validated_topics_count=len(validated_topics),
        raw_items_count=raw_items_count,
        validated_items_count=len(validated_items),
        evidence_links_count=evidence_links_count,
        dropped_invalid_evidence_refs=dropped_invalid_evidence,
        dropped_unsupported_items=dropped_unsupported_items,
        dropped_empty_topics=dropped_empty_topics,
        dropped_cycle_topics=dropped_cycle_topics,
        deduped_items=deduped_items,
        unlinked_item_topic_refs=unlinked_topic_refs,
    )

    return ValidatedKnowledgeBundle(
        overview=overview,
        topics=tuple(validated_topics),
        knowledge_items=validated_items,
        metrics=metrics,
    )


def persist_validation_result(
    session: Session,
    *,
    job_id: uuid.UUID,
    worker_id: str,
    expected_attempt: int,
    recording_id: uuid.UUID,
    bundle: ValidatedKnowledgeBundle,
    payload_updates: dict[str, Any] | None = None,
    mark_recording_completed: bool = True,
    now: datetime | None = None,
) -> ProcessingJob:
    """Atomically replace validated knowledge rows, update overview, and complete job.

    Enforces row-level lease fencing (`status='running'`, `locked_by=worker_id`,
    `attempts=expected_attempt`) BEFORE mutating any table.
    """
    timestamp = now or utc_now()

    job = session.execute(
        select(ProcessingJob)
        .where(
            ProcessingJob.id == job_id,
            ProcessingJob.status == "running",
            ProcessingJob.locked_by == worker_id,
            ProcessingJob.attempts == expected_attempt,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if job is None:
        session.rollback()
        raise KnowledgeLeaseLostError(
            "Worker lease was lost before knowledge persistence."
        )

    recording = session.execute(
        select(Recording).where(Recording.id == recording_id).with_for_update()
    ).scalar_one_or_none()
    if recording is None:
        session.rollback()
        raise RuntimeError("Recording was deleted before knowledge persistence.")

    # Clean retry replacement in FK-safe order (children first).
    session.execute(
        delete(EvidenceLink).where(EvidenceLink.recording_id == recording_id)
    )
    session.execute(
        delete(KnowledgeItem).where(KnowledgeItem.recording_id == recording_id)
    )
    session.execute(delete(Topic).where(Topic.recording_id == recording_id))

    # Insert topics level-by-level (parents before children) to satisfy composite FK.
    temp_to_topic_uuid: dict[str, uuid.UUID] = {}
    remaining_topics = list(bundle.topics)
    while remaining_topics:
        batch: list[ValidatedTopic] = []
        next_remaining: list[ValidatedTopic] = []
        for topic_data in remaining_topics:
            if (
                topic_data.parent_temp_id is None
                or topic_data.parent_temp_id in temp_to_topic_uuid
            ):
                batch.append(topic_data)
            else:
                next_remaining.append(topic_data)

        if not batch:
            raise ValueError(
                "Topic hierarchy contains an unresolvable parent reference."
            )

        topic_orm_rows: list[Topic] = []
        for topic_data in batch:
            topic_uuid = uuid.uuid4()
            temp_to_topic_uuid[topic_data.temp_id] = topic_uuid
            parent_uuid = (
                temp_to_topic_uuid[topic_data.parent_temp_id]
                if topic_data.parent_temp_id is not None
                else None
            )
            topic_orm_rows.append(
                Topic(
                    id=topic_uuid,
                    recording_id=recording_id,
                    parent_topic_id=parent_uuid,
                    title=topic_data.title,
                    summary=topic_data.summary,
                    order_index=topic_data.order_index,
                )
            )
        session.add_all(topic_orm_rows)
        session.flush()
        remaining_topics = next_remaining

    # Insert knowledge items and build evidence links with explicit deduplication.
    evidence_rows: list[EvidenceLink] = []
    seen_topic_evidence: set[tuple[uuid.UUID, uuid.UUID]] = set()
    for topic_data in bundle.topics:
        topic_uuid = temp_to_topic_uuid[topic_data.temp_id]
        for seg_id_str in topic_data.evidence_segment_ids:
            seg_uuid = uuid.UUID(seg_id_str)
            pair = (topic_uuid, seg_uuid)
            if pair not in seen_topic_evidence:
                seen_topic_evidence.add(pair)
                evidence_rows.append(
                    EvidenceLink(
                        recording_id=recording_id,
                        topic_id=topic_uuid,
                        knowledge_item_id=None,
                        transcript_segment_id=seg_uuid,
                    )
                )

    item_orm_rows: list[KnowledgeItem] = []
    item_evidence_pairs: list[tuple[uuid.UUID, tuple[str, ...]]] = []
    for item_data in bundle.knowledge_items:
        item_uuid = uuid.uuid4()
        topic_uuid = (
            temp_to_topic_uuid[item_data.topic_temp_id]
            if item_data.topic_temp_id is not None
            else None
        )
        item_orm_rows.append(
            KnowledgeItem(
                id=item_uuid,
                recording_id=recording_id,
                topic_id=topic_uuid,
                item_type=item_data.item_type,
                content=item_data.content,
                confidence=item_data.confidence,
            )
        )
        item_evidence_pairs.append((item_uuid, item_data.evidence_segment_ids))

    if item_orm_rows:
        session.add_all(item_orm_rows)
        session.flush()

    seen_item_evidence: set[tuple[uuid.UUID, uuid.UUID]] = set()
    for item_uuid, seg_id_strs in item_evidence_pairs:
        for seg_id_str in seg_id_strs:
            seg_uuid = uuid.UUID(seg_id_str)
            pair = (item_uuid, seg_uuid)
            if pair not in seen_item_evidence:
                seen_item_evidence.add(pair)
                evidence_rows.append(
                    EvidenceLink(
                        recording_id=recording_id,
                        topic_id=None,
                        knowledge_item_id=item_uuid,
                        transcript_segment_id=seg_uuid,
                    )
                )

    if evidence_rows:
        session.add_all(evidence_rows)
        session.flush()

    recording.overview = bundle.overview
    if mark_recording_completed and recording.status in {"queued", "processing"}:
        assert_recording_transition(recording.status, "completed")
        recording.status = "completed"
        recording.error_message = None

    merged_payload = dict(job.payload or {})
    if payload_updates:
        merged_payload.update(payload_updates)
    merged_payload["validation_metrics"] = bundle.metrics.to_dict()
    merged_payload["overview_present"] = bundle.overview is not None
    job.payload = merged_payload

    assert_job_transition(job.status, "completed")
    job.status = "completed"
    job.locked_at = None
    job.locked_by = None
    job.next_retry_at = None
    job.error_message = None
    if job.started_at is None:
        job.started_at = timestamp
    job.completed_at = max(timestamp, job.started_at)

    session.commit()
    session.refresh(job)
    return job


def record_llm_usage_log(
    session: Session,
    *,
    recording_id: uuid.UUID | None,
    job_id: uuid.UUID | None,
    model: str,
    operation: str,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    status: str = "success",
) -> None:
    """Best-effort insert into public.api_usage_logs for Sarvam 105B calls."""
    try:
        session.add(
            ApiUsageLog(
                recording_id=recording_id,
                job_id=job_id,
                provider="sarvam",
                model=model,
                operation=operation,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                status=status,
            )
        )
        session.commit()
    except Exception as exc:  # noqa: BLE001 - best-effort telemetry must never mask root error
        session.rollback()
        logger.warning(
            "Failed to record Sarvam 105B API usage log",
            extra={
                "recording_id": str(recording_id) if recording_id else None,
                "job_id": str(job_id) if job_id else None,
                "operation": operation,
                "status": status,
                "error_type": type(exc).__name__,
            },
        )
