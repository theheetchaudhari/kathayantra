"""Versioned prompts, strict JSON schemas, and Pydantic models for Sarvam 105B."""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

EXTRACTION_PROMPT_VERSION = "knowledge-extraction-v1"
MERGE_PROMPT_VERSION = "knowledge-merge-v1"

KnowledgeItemType = Literal["fact", "decision", "question", "action_item"]


class ExtractedTopicCandidate(BaseModel):
    """Structured candidate topic or subtopic returned by Sarvam 105B."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    temp_id: str = Field(min_length=1, max_length=128)
    parent_temp_id: str | None = Field(default=None, max_length=128)
    title: str = Field(min_length=1, max_length=300)
    summary: str | None = Field(default=None, max_length=2000)
    order_index: int = Field(default=0, ge=0)
    evidence_segment_ids: list[str] = Field(default_factory=list)


class ExtractedItemCandidate(BaseModel):
    """Structured candidate knowledge item returned by Sarvam 105B."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    item_type: KnowledgeItemType
    topic_temp_id: str | None = Field(default=None, max_length=128)
    content: str = Field(min_length=1, max_length=2000)
    confidence: float | None = Field(default=None)
    evidence_segment_ids: list[str] = Field(default_factory=list)


class ChunkExtractionPayload(BaseModel):
    """Structured extraction output for a single transcript chunk."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    chunk_overview: str | None = Field(default=None, max_length=2000)
    topics: list[ExtractedTopicCandidate] = Field(default_factory=list)
    knowledge_items: list[ExtractedItemCandidate] = Field(default_factory=list)


class MergedKnowledgePayload(BaseModel):
    """Structured global knowledge hierarchy and overview after merging chunks."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    overview: str | None = Field(default=None, max_length=4000)
    topics: list[ExtractedTopicCandidate] = Field(default_factory=list)
    knowledge_items: list[ExtractedItemCandidate] = Field(default_factory=list)


_TOPIC_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "temp_id",
        "parent_temp_id",
        "title",
        "summary",
        "order_index",
        "evidence_segment_ids",
    ],
    "properties": {
        "temp_id": {"type": "string"},
        "parent_temp_id": {"type": ["string", "null"]},
        "title": {"type": "string"},
        "summary": {"type": ["string", "null"]},
        "order_index": {"type": "integer", "minimum": 0},
        "evidence_segment_ids": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
}

_KNOWLEDGE_ITEM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "item_type",
        "topic_temp_id",
        "content",
        "confidence",
        "evidence_segment_ids",
    ],
    "properties": {
        "item_type": {
            "type": "string",
            "enum": ["fact", "decision", "question", "action_item"],
        },
        "topic_temp_id": {"type": ["string", "null"]},
        "content": {"type": "string"},
        "confidence": {"type": ["number", "null"], "minimum": 0, "maximum": 1},
        "evidence_segment_ids": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
}

EXTRACTION_JSON_SCHEMA: dict[str, Any] = {
    "name": "kathayantra_chunk_extraction",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["chunk_overview", "topics", "knowledge_items"],
        "properties": {
            "chunk_overview": {"type": ["string", "null"]},
            "topics": {"type": "array", "items": _TOPIC_SCHEMA},
            "knowledge_items": {"type": "array", "items": _KNOWLEDGE_ITEM_SCHEMA},
        },
    },
}

MERGE_JSON_SCHEMA: dict[str, Any] = {
    "name": "kathayantra_merged_knowledge",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["overview", "topics", "knowledge_items"],
        "properties": {
            "overview": {"type": ["string", "null"]},
            "topics": {"type": "array", "items": _TOPIC_SCHEMA},
            "knowledge_items": {"type": "array", "items": _KNOWLEDGE_ITEM_SCHEMA},
        },
    },
}

_EXTRACTION_EXAMPLE_JSON = json.dumps(
    {
        "chunk_overview": "Concise factual summary of the topics and outcomes discussed in this chunk.",
        "topics": [
            {
                "temp_id": "c0_t1",
                "parent_temp_id": None,
                "title": "Main topic title",
                "summary": "Brief factual summary grounded in the transcript.",
                "order_index": 0,
                "evidence_segment_ids": ["S0"],
            },
            {
                "temp_id": "c0_t2",
                "parent_temp_id": "c0_t1",
                "title": "Subtopic title",
                "summary": "Brief factual summary of this subtopic.",
                "order_index": 0,
                "evidence_segment_ids": ["S1"],
            },
        ],
        "knowledge_items": [
            {
                "item_type": "decision",
                "topic_temp_id": "c0_t1",
                "content": "Concise decision explicitly stated in the transcript.",
                "confidence": 0.95,
                "evidence_segment_ids": ["S0"],
            },
            {
                "item_type": "question",
                "topic_temp_id": "c0_t2",
                "content": "Explicit open question raised in the transcript.",
                "confidence": 0.9,
                "evidence_segment_ids": ["S1"],
            },
            {
                "item_type": "action_item",
                "topic_temp_id": "c0_t2",
                "content": "Explicit task or follow-up stated in the transcript.",
                "confidence": 0.9,
                "evidence_segment_ids": ["S2"],
            },
        ],
    },
    ensure_ascii=False,
    indent=2,
)

_MERGE_EXAMPLE_JSON = json.dumps(
    {
        "overview": "Concise factual summary of the entire recording.",
        "topics": [
            {
                "temp_id": "t1",
                "parent_temp_id": None,
                "title": "Main topic title",
                "summary": "Consolidated factual summary across chunks.",
                "order_index": 0,
                "evidence_segment_ids": ["E0"],
            }
        ],
        "knowledge_items": [
            {
                "item_type": "decision",
                "topic_temp_id": "t1",
                "content": "Deduplicated decision grounded in the transcript.",
                "confidence": 0.95,
                "evidence_segment_ids": ["E0"],
            }
        ],
    },
    ensure_ascii=False,
    indent=2,
)

EXTRACTION_SYSTEM_PROMPT = f"""\
You are Kathayantra's structured knowledge extraction engine.
Your job is to transform ONE chunk of a recorded transcript into strictly grounded, \
hierarchical JSON knowledge.

Grounding & Accuracy Rules (MANDATORY):
1. Extract ONLY information explicitly stated in the provided transcript segments.
2. NEVER invent facts, decisions, questions, action items, owners, deadlines, timestamps, \
speaker names, or segment IDs.
3. Every topic and every knowledge item MUST cite one or more exact `segment_id` labels \
copied verbatim from the `[SEGMENT segment_id=...]` or `[CONTEXT_OVERLAP segment_id=...]` tags \
(for example `S0`, `S1`, `S2`).
4. Scan EVERY `SEGMENT` line carefully and capture all explicit facts, decisions, questions, \
and action items present — do not omit a segment that contains a distinct decision, question, \
or action item.
5. Lines tagged `CONTEXT_OVERLAP` are provided only for continuity with the previous chunk. \
Focus extraction on `SEGMENT` lines and only cite `CONTEXT_OVERLAP` when needed to support \
a claim introduced in this chunk.
6. Do NOT include timestamps or speaker names as authoritative metadata fields; link \
strictly via `evidence_segment_ids`.
7. Use `parent_temp_id: null` for main topics and set `parent_temp_id` to a parent topic's \
`temp_id` for subtopics. Avoid self-parenting or cycles.
8. Allowed `item_type` values: `fact`, `decision`, `question`, `action_item`.
   - `fact`: verifiable statement, figure, constraint, definition, or observation stated.
   - `decision`: explicit choice, agreement, or commitment made.
   - `question`: explicit open question, uncertainty, or unresolved point raised.
   - `action_item`: explicit task or follow-up someone said needs to be done.
9. If there are no decisions, questions, or action items in the chunk, do NOT fabricate them.
10. Set `confidence` between 0.0 and 1.0 reflecting how explicitly the transcript supports the item.
11. Write clear, concise summaries preserving proper nouns, technical terms, and original-language \
nuance when the recording is in Hindi, Marathi, or code-mixed Indian English.
12. Respond with a single valid JSON object matching this exact structure (no markdown or prose):
{_EXTRACTION_EXAMPLE_JSON}"""

MERGE_SYSTEM_PROMPT = f"""\
You are Kathayantra's global knowledge consolidation engine.
Your job is to merge per-chunk knowledge extractions from ONE recording into a single, \
coherent, deduplicated, strictly grounded recording overview, topic hierarchy, and \
knowledge item list.

Consolidation Rules (MANDATORY):
1. Synthesize a concise, factual recording `overview` grounded strictly in the provided \
chunk summaries and extracted items.
2. Merge duplicate or overlapping topics across chunks into clean main topics \
(`parent_temp_id: null`) and subtopics (`parent_temp_id` pointing to a root topic's `temp_id`). \
Keep `order_index` sequentially ordered reflecting the flow of the recording.
3. Deduplicate duplicate or near-duplicate `knowledge_items` while preserving the UNION of \
their valid `evidence_segment_ids`.
4. NEVER invent new facts, decisions, questions, action items, or segment IDs. Keep ONLY \
`evidence_segment_ids` that appeared verbatim in the input chunk extractions.
5. Every topic and every knowledge item MUST retain one or more supporting `evidence_segment_ids`.
6. Avoid self-parenting, cycles, and dangling `parent_temp_id` or `topic_temp_id` references.
7. Allowed `item_type` values: `fact`, `decision`, `question`, `action_item`.
8. Preserve important proper nouns, numbers, and original-language terminology accurately.
9. Respond with a single valid JSON object matching this exact structure (no markdown or prose):
{_MERGE_EXAMPLE_JSON}"""


def build_extraction_messages(
    *,
    recording_title: str,
    detected_language: str | None,
    chunk_index: int,
    total_chunks: int,
    formatted_transcript: str,
) -> list[dict[str, str]]:
    """Build Chat Completions messages for chunk-level structured extraction."""
    lang_label = detected_language or "unknown"
    user_content = (
        f"Recording Title: {recording_title}\n"
        f"Detected Language: {lang_label}\n"
        f"Chunk: {chunk_index + 1} of {total_chunks}\n\n"
        "Transcript Segments:\n"
        f"{formatted_transcript}\n\n"
        f"Use temp_id values prefixed with `c{chunk_index}_t` (for example `c{chunk_index}_t1`). "
        "Cite exact `segment_id` labels from the transcript above verbatim (for example `S0`, `S1`). "
        "Return JSON matching the schema with `chunk_overview`, `topics`, and `knowledge_items`."
    )
    return [
        {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def build_merge_messages(
    *,
    recording_title: str,
    detected_language: str | None,
    chunk_extractions: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Build Chat Completions messages for global consolidation across chunks."""
    lang_label = detected_language or "unknown"
    compact_json = json.dumps(
        chunk_extractions, ensure_ascii=False, separators=(",", ":")
    )
    user_content = (
        f"Recording Title: {recording_title}\n"
        f"Detected Language: {lang_label}\n"
        f"Total Chunks: {len(chunk_extractions)}\n\n"
        "Chunk Extraction Outputs (JSON):\n"
        f"{compact_json}\n\n"
        "Merge these into one coherent global `overview`, deduplicated parent-child `topics` "
        "(using fresh `temp_id` values such as `t1`, `t1_1`), and deduplicated `knowledge_items` "
        "preserving all valid `evidence_segment_ids` verbatim (such as `E0`, `E1`). "
        "Return JSON matching the schema only."
    )
    return [
        {"role": "system", "content": MERGE_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]
