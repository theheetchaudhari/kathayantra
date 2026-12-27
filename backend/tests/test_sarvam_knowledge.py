"""Unit tests for Sarvam 105B client, JSON parsing, fallback, and error classification."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from sarvamai.core.api_error import ApiError as SarvamApiError

from app.core.config import Settings
from app.services.knowledge_prompts import (
    EXTRACTION_PROMPT_VERSION,
    MERGE_PROMPT_VERSION,
    ChunkExtractionPayload,
)
from app.services.sarvam_knowledge import (
    KnowledgeGenerationError,
    SarvamKnowledgeService,
    classify_sarvam_chat_error,
    parse_structured_json,
    strip_markdown_json_fence,
)


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "sarvam_api_key": "sk_test_sarvam_105b_secret",
        "sarvam_knowledge_model": "sarvam-105b",
        "sarvam_knowledge_reasoning_effort": "low",
    }
    base.update(overrides)
    return Settings(**base)


def _mock_response(
    content: str | None,
    *,
    finish_reason: str = "stop",
    refusal: str | None = None,
    prompt_tokens: int = 120,
    completion_tokens: int = 80,
) -> SimpleNamespace:
    return SimpleNamespace(
        id="chatcmpl-test-1",
        model="sarvam-105b",
        choices=[
            SimpleNamespace(
                finish_reason=finish_reason,
                message=SimpleNamespace(content=content, refusal=refusal),
            )
        ],
        usage=SimpleNamespace(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
        ),
    )


def test_strip_fence_and_parse_structured_json() -> None:
    raw = '```json\n{"chunk_overview": "Summary", "topics": [], "knowledge_items": []}\n```'
    assert strip_markdown_json_fence(raw).startswith("{")
    parsed = parse_structured_json(raw, ChunkExtractionPayload)
    assert parsed.chunk_overview == "Summary"

    with pytest.raises(KnowledgeGenerationError) as empty_err:
        parse_structured_json("   ", ChunkExtractionPayload)
    assert empty_err.value.code == "empty_llm_output"
    assert empty_err.value.retryable is True

    with pytest.raises(KnowledgeGenerationError) as bad_json:
        parse_structured_json("{not valid", ChunkExtractionPayload)
    assert bad_json.value.code == "malformed_llm_output"

    with pytest.raises(KnowledgeGenerationError) as list_json:
        parse_structured_json("[1, 2, 3]", ChunkExtractionPayload)
    assert list_json.value.code == "malformed_llm_output"

    with pytest.raises(KnowledgeGenerationError) as bad_schema:
        parse_structured_json(
            json.dumps(
                {
                    "chunk_overview": "x",
                    "topics": [],
                    "knowledge_items": [
                        {"item_type": "opinion", "content": "Bad type"}
                    ],
                }
            ),
            ChunkExtractionPayload,
        )
    assert bad_schema.value.code == "malformed_llm_output"


def test_classify_sarvam_chat_error_redacts_secrets_and_sets_retryability() -> None:
    auth_err = classify_sarvam_chat_error(
        SarvamApiError(status_code=401, body={"message": "bad key sk_live_abc"}),
        operation="knowledge_extraction",
        secrets=("sk_live_abc",),
    )
    assert auth_err.retryable is False
    assert auth_err.code == "sarvam_auth_error"
    assert "sk_live_abc" not in str(auth_err)

    quota_err = classify_sarvam_chat_error(
        SarvamApiError(status_code=402, body={"message": "insufficient credits"}),
        operation="knowledge_extraction",
    )
    assert quota_err.retryable is False

    rl_err = classify_sarvam_chat_error(
        SarvamApiError(
            status_code=429,
            headers={"Retry-After": "45"},
            body={"message": "rate limit"},
        ),
        operation="knowledge_merge",
    )
    assert rl_err.retryable is True
    assert rl_err.retry_after_seconds == 45

    srv_err = classify_sarvam_chat_error(
        SarvamApiError(status_code=503, body="unavailable"),
        operation="knowledge_extraction",
    )
    assert srv_err.retryable is True

    bad_req = classify_sarvam_chat_error(
        SarvamApiError(status_code=400, body={"error": {"message": "bad param"}}),
        operation="knowledge_extraction",
    )
    assert bad_req.retryable is False


def test_extract_chunk_knowledge_success_and_usage_metadata() -> None:
    payload = {
        "chunk_overview": "Team aligned on Phase 6 schema.",
        "topics": [
            {
                "temp_id": "c0_t1",
                "parent_temp_id": None,
                "title": "Architecture",
                "summary": "Keep Postgres queue.",
                "order_index": 0,
                "evidence_segment_ids": ["11111111-1111-1111-1111-111111111111"],
            }
        ],
        "knowledge_items": [
            {
                "item_type": "decision",
                "topic_temp_id": "c0_t1",
                "content": "Reuse existing Supabase schema without migrations.",
                "confidence": 0.94,
                "evidence_segment_ids": ["11111111-1111-1111-1111-111111111111"],
            }
        ],
    }
    fake_client = MagicMock()
    fake_client.chat.completions.return_value = _mock_response(json.dumps(payload))

    service = SarvamKnowledgeService(
        _settings(), client_factory=lambda **_kwargs: fake_client
    )
    result = service.extract_chunk_knowledge(
        recording_title="Design Sync",
        detected_language="en-IN",
        chunk_index=0,
        total_chunks=1,
        formatted_transcript="[SEGMENT segment_id=11111111-1111-1111-1111-111111111111 idx=0 time=00:00-00:05 speaker=SPEAKER_00] Reuse existing schema.",
    )
    assert result.prompt_version == EXTRACTION_PROMPT_VERSION
    assert result.model == "sarvam-105b"
    assert result.input_tokens == 120
    assert result.output_tokens == 80
    assert result.used_json_object_fallback is False
    assert result.payload.topics[0].temp_id == "c0_t1"
    call_kwargs = fake_client.chat.completions.call_args.kwargs
    assert call_kwargs["model"] == "sarvam-105b"
    assert call_kwargs["response_format"]["type"] == "json_schema"
    assert call_kwargs["reasoning_effort"] == "low"


def test_merge_knowledge_falls_back_to_json_object_when_json_schema_rejected() -> None:
    merged_json = json.dumps(
        {"overview": "Global summary", "topics": [], "knowledge_items": []}
    )
    fake_client = MagicMock()
    fake_client.chat.completions.side_effect = [
        SarvamApiError(
            status_code=400,
            body={"message": "response_format json_schema is not supported"},
        ),
        _mock_response(merged_json, prompt_tokens=200, completion_tokens=50),
    ]
    service = SarvamKnowledgeService(
        _settings(), client_factory=lambda **_kwargs: fake_client
    )
    result = service.merge_knowledge(
        recording_title="Sync",
        detected_language="hi-IN",
        chunk_extractions=[{"chunk_overview": "Part 1"}],
    )
    assert result.prompt_version == MERGE_PROMPT_VERSION
    assert result.used_json_object_fallback is True
    assert result.input_tokens == 200
    assert fake_client.chat.completions.call_args_list[1].kwargs["response_format"] == {
        "type": "json_object"
    }


def test_call_handles_truncation_refusal_timeout_and_missing_key() -> None:
    truncated_client = MagicMock()
    truncated_client.chat.completions.return_value = _mock_response(
        '{"chunk_overview":', finish_reason="length"
    )
    svc = SarvamKnowledgeService(
        _settings(), client_factory=lambda **_k: truncated_client
    )
    with pytest.raises(KnowledgeGenerationError) as trunc_err:
        svc.extract_chunk_knowledge(
            recording_title="T",
            detected_language=None,
            chunk_index=0,
            total_chunks=1,
            formatted_transcript="x",
        )
    assert trunc_err.value.code == "truncated_llm_output"
    assert trunc_err.value.retryable is True
    assert trunc_err.value.input_tokens == 120

    refusal_client = MagicMock()
    refusal_client.chat.completions.return_value = _mock_response(
        None, refusal="cannot comply"
    )
    svc_ref = SarvamKnowledgeService(
        _settings(), client_factory=lambda **_k: refusal_client
    )
    with pytest.raises(KnowledgeGenerationError) as ref_err:
        svc_ref.extract_chunk_knowledge(
            recording_title="T",
            detected_language=None,
            chunk_index=0,
            total_chunks=1,
            formatted_transcript="x",
        )
    assert ref_err.value.code == "llm_refusal"
    assert ref_err.value.retryable is False

    timeout_client = MagicMock()
    timeout_client.chat.completions.side_effect = httpx.ReadTimeout("timed out")
    svc_to = SarvamKnowledgeService(
        _settings(), client_factory=lambda **_k: timeout_client
    )
    with pytest.raises(KnowledgeGenerationError) as to_err:
        svc_to.extract_chunk_knowledge(
            recording_title="T",
            detected_language=None,
            chunk_index=0,
            total_chunks=1,
            formatted_transcript="x",
        )
    assert to_err.value.code == "sarvam_timeout"
    assert to_err.value.retryable is True

    svc_no_key = SarvamKnowledgeService(_settings(sarvam_api_key=None))
    with pytest.raises(KnowledgeGenerationError) as key_err:
        svc_no_key.extract_chunk_knowledge(
            recording_title="T",
            detected_language=None,
            chunk_index=0,
            total_chunks=1,
            formatted_transcript="x",
        )
    assert key_err.value.retryable is False
    assert key_err.value.code == "sarvam_missing_api_key"
