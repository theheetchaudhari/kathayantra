"""Sarvam AI 105B Chat Completions client for structured knowledge extraction and merging.

Uses the official `sarvamai` Python SDK (`client.chat.completions(...)`) with:
- Model: `sarvam-105b` (128K context)
- Structured JSON Schema output (with clean markdown-fence stripping and Pydantic validation)
- Explicit retryability classification, `Retry-After` propagation, and token usage tracking.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError as SarvamApiError

from app.core.config import Settings
from app.core.lifecycle import sanitize_error_message
from app.core.logging import redact_secrets
from app.services.knowledge_prompts import (
    EXTRACTION_JSON_SCHEMA,
    EXTRACTION_PROMPT_VERSION,
    MERGE_JSON_SCHEMA,
    MERGE_PROMPT_VERSION,
    ChunkExtractionPayload,
    MergedKnowledgePayload,
    build_extraction_messages,
    build_merge_messages,
)
from app.services.sarvam_transcription import parse_retry_after_seconds

logger = logging.getLogger(__name__)

_CODE_FENCE_RE = re.compile(
    r"^\s*```(?:json)?\s*\r?\n(.*?)\r?\n```\s*$",
    re.DOTALL | re.IGNORECASE,
)


class KnowledgeGenerationError(Exception):
    """Sanitized Sarvam 105B error with explicit retryability semantics."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "knowledge_generation_error",
        retryable: bool = True,
        retry_after_seconds: int | None = None,
        status_code: int | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> None:
        super().__init__(sanitize_error_message(message))
        self.code = code
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds
        self.status_code = status_code
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


@dataclass(frozen=True, slots=True)
class KnowledgeCallResult[T: BaseModel]:
    """Validated structured output plus metadata and token usage from Sarvam 105B."""

    payload: T
    model: str
    prompt_version: str
    request_id: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    finish_reason: str | None = None
    latency_seconds: float = 0.0
    used_json_object_fallback: bool = False


def _sanitize_provider_text(text: str, secrets: tuple[str, ...] = ()) -> str:
    return sanitize_error_message(redact_secrets(text, secrets), max_length=500)


def _extract_api_error_detail(body: Any, secrets: tuple[str, ...]) -> str:
    if isinstance(body, dict):
        nested = body.get("error")
        if isinstance(nested, dict):
            msg = nested.get("message") or nested.get("detail") or nested.get("code")
            if msg:
                return _sanitize_provider_text(str(msg), secrets)
        for key in ("message", "detail", "error_message"):
            if body.get(key):
                return _sanitize_provider_text(str(body[key]), secrets)
    if isinstance(body, str) and body.strip():
        return _sanitize_provider_text(body, secrets)
    return "Provider returned an error."


def classify_sarvam_chat_error(
    exc: SarvamApiError,
    *,
    operation: str,
    secrets: tuple[str, ...] = (),
) -> KnowledgeGenerationError:
    """Classify a Sarvam Chat Completions ApiError into retryable vs permanent."""
    status = exc.status_code
    retry_after = parse_retry_after_seconds(exc.headers)
    detail = _extract_api_error_detail(exc.body, secrets)

    if status in {401, 403}:
        return KnowledgeGenerationError(
            f"Sarvam authentication failed during {operation}. Verify SARVAM_API_KEY.",
            code="sarvam_auth_error",
            retryable=False,
            status_code=status,
        )
    if status == 402:
        return KnowledgeGenerationError(
            f"Sarvam quota or payment error during {operation}.",
            code="sarvam_quota_exceeded",
            retryable=False,
            status_code=status,
        )
    if status == 429:
        return KnowledgeGenerationError(
            f"Sarvam rate limit exceeded during {operation}.",
            code="sarvam_rate_limited",
            retryable=True,
            retry_after_seconds=retry_after,
            status_code=status,
        )
    if status is not None and 500 <= status <= 599:
        return KnowledgeGenerationError(
            f"Sarvam service unavailable (HTTP {status}) during {operation}.",
            code="sarvam_server_error",
            retryable=True,
            retry_after_seconds=retry_after,
            status_code=status,
        )
    if status in {400, 404, 422}:
        return KnowledgeGenerationError(
            f"Sarvam rejected {operation} request (HTTP {status}): {detail}",
            code="sarvam_bad_request",
            retryable=False,
            status_code=status,
        )
    return KnowledgeGenerationError(
        f"Sarvam error during {operation}: {detail}",
        code="sarvam_api_error",
        retryable=True,
        retry_after_seconds=retry_after,
        status_code=status,
    )


def strip_markdown_json_fence(raw_text: str) -> str:
    """Unwrap an optional markdown ```json ... ``` fence from model output."""
    stripped = raw_text.strip()
    match = _CODE_FENCE_RE.match(stripped)
    if match:
        return match.group(1).strip()
    return stripped


def parse_structured_json[ModelT: BaseModel](
    raw_text: str, model_cls: type[ModelT]
) -> ModelT:
    """Parse and validate JSON returned by Sarvam 105B against a Pydantic model."""
    cleaned = strip_markdown_json_fence(raw_text)
    if not cleaned:
        raise KnowledgeGenerationError(
            "Sarvam 105B returned an empty response.",
            code="empty_llm_output",
            retryable=True,
        )
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise KnowledgeGenerationError(
            f"Sarvam 105B returned invalid JSON ({exc.msg}).",
            code="malformed_llm_output",
            retryable=True,
        ) from None

    if not isinstance(parsed, dict):
        raise KnowledgeGenerationError(
            "Sarvam 105B returned a non-object JSON payload.",
            code="malformed_llm_output",
            retryable=True,
        )

    try:
        return model_cls.model_validate(parsed)
    except ValidationError as exc:
        first_err = exc.errors()[0] if exc.errors() else {}
        loc = ".".join(str(p) for p in first_err.get("loc", ()))
        msg = first_err.get("msg", "schema validation failed")
        detail = f"{loc}: {msg}" if loc else msg
        raise KnowledgeGenerationError(
            f"Sarvam 105B JSON failed schema validation ({detail}).",
            code="malformed_llm_output",
            retryable=True,
        ) from None


def _extract_usage_tokens(response: Any) -> tuple[int | None, int | None, int | None]:
    usage = getattr(response, "usage", None)
    if usage is None:
        return None, None, None

    def _safe_nonneg_int(value: Any) -> int | None:
        if isinstance(value, bool) or value is None:
            return None
        try:
            as_int = int(value)
        except TypeError, ValueError:
            return None
        return as_int if as_int >= 0 else None

    prompt_tokens = _safe_nonneg_int(getattr(usage, "prompt_tokens", None))
    completion_tokens = _safe_nonneg_int(getattr(usage, "completion_tokens", None))
    total_tokens = _safe_nonneg_int(getattr(usage, "total_tokens", None))
    return prompt_tokens, completion_tokens, total_tokens


def _is_response_format_schema_unsupported(exc: SarvamApiError) -> bool:
    if exc.status_code not in {400, 422}:
        return False
    text = str(exc.body or "").lower()
    return "json_schema" in text or "response_format" in text


class SarvamKnowledgeService:
    """Wrapper around `sarvamai` Chat Completions for `sarvam-105b`."""

    def __init__(
        self,
        settings: Settings,
        *,
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
        self._settings = settings
        self._client_factory = client_factory
        self._secrets = tuple(settings.secret_values())

    @property
    def model(self) -> str:
        return self._settings.sarvam_knowledge_model

    @property
    def reasoning_effort(self) -> str | None:
        return self._settings.sarvam_knowledge_reasoning_effort

    @property
    def temperature(self) -> float:
        return self._settings.sarvam_knowledge_temperature

    @property
    def max_tokens(self) -> int:
        return self._settings.sarvam_knowledge_max_tokens

    def _build_client(self) -> Any:
        api_key = self._settings.require_sarvam_api_key()
        if self._client_factory is not None:
            return self._client_factory(
                api_subscription_key=api_key,
                timeout=self._settings.sarvam_knowledge_timeout_seconds,
            )
        return SarvamAI(
            api_subscription_key=api_key,
            timeout=self._settings.sarvam_knowledge_timeout_seconds,
        )

    def _invoke_completion(
        self,
        client: Any,
        *,
        messages: list[dict[str, str]],
        response_format: dict[str, Any],
    ) -> Any:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "response_format": response_format,
            "stream": False,
        }
        if self.reasoning_effort is not None:
            kwargs["reasoning_effort"] = self.reasoning_effort
        return client.chat.completions(**kwargs)

    def _call_structured_json[ModelT: BaseModel](
        self,
        *,
        operation: str,
        prompt_version: str,
        messages: list[dict[str, str]],
        json_schema: dict[str, Any],
        model_cls: type[ModelT],
    ) -> KnowledgeCallResult[ModelT]:
        try:
            client = self._build_client()
        except ValueError as exc:
            raise KnowledgeGenerationError(
                _sanitize_provider_text(str(exc), self._secrets),
                code="sarvam_missing_api_key",
                retryable=False,
            ) from None

        started = time.perf_counter()
        used_fallback = False
        try:
            try:
                response = self._invoke_completion(
                    client,
                    messages=messages,
                    response_format={
                        "type": "json_schema",
                        "json_schema": json_schema,
                    },
                )
            except SarvamApiError as schema_exc:
                if not _is_response_format_schema_unsupported(schema_exc):
                    raise
                logger.warning(
                    "Sarvam endpoint rejected json_schema response_format; retrying with json_object",
                    extra={"model": self.model, "operation": operation},
                )
                used_fallback = True
                response = self._invoke_completion(
                    client,
                    messages=messages,
                    response_format={"type": "json_object"},
                )
        except SarvamApiError as exc:
            raise classify_sarvam_chat_error(
                exc, operation=operation, secrets=self._secrets
            ) from None
        except httpx.TimeoutException:
            raise KnowledgeGenerationError(
                f"Sarvam 105B timed out during {operation}.",
                code="sarvam_timeout",
                retryable=True,
            ) from None
        except httpx.RequestError as exc:
            raise KnowledgeGenerationError(
                f"Network error contacting Sarvam 105B during {operation}: "
                f"{type(exc).__name__}.",
                code="sarvam_network_error",
                retryable=True,
            ) from None
        except KnowledgeGenerationError:
            raise
        except Exception as exc:  # noqa: BLE001 - wrap unexpected SDK exceptions safely
            raise KnowledgeGenerationError(
                f"Unexpected Sarvam SDK error during {operation}: "
                f"{type(exc).__name__}.",
                code="sarvam_unexpected_error",
                retryable=True,
            ) from None

        latency_seconds = round(time.perf_counter() - started, 3)
        request_id = getattr(response, "id", None)
        response_model = str(getattr(response, "model", None) or self.model)
        input_tokens, output_tokens, total_tokens = _extract_usage_tokens(response)

        choices = getattr(response, "choices", None) or []
        if not choices:
            raise KnowledgeGenerationError(
                f"Sarvam 105B returned no choices during {operation}.",
                code="empty_llm_output",
                retryable=True,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )

        choice = choices[0]
        finish_reason = getattr(choice, "finish_reason", None)
        message = getattr(choice, "message", None)
        refusal = getattr(message, "refusal", None) if message is not None else None
        content = getattr(message, "content", None) if message is not None else None

        if refusal:
            raise KnowledgeGenerationError(
                f"Sarvam 105B refused {operation} request.",
                code="llm_refusal",
                retryable=False,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
        if finish_reason == "length":
            raise KnowledgeGenerationError(
                f"Sarvam 105B output was truncated (max_tokens reached) during {operation}.",
                code="truncated_llm_output",
                retryable=True,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
        if not isinstance(content, str):
            raise KnowledgeGenerationError(
                f"Sarvam 105B returned non-text content during {operation}.",
                code="malformed_llm_output",
                retryable=True,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )

        try:
            payload = parse_structured_json(content, model_cls)
        except KnowledgeGenerationError as exc:
            exc.input_tokens = input_tokens
            exc.output_tokens = output_tokens
            raise

        return KnowledgeCallResult(
            payload=payload,
            model=response_model,
            prompt_version=prompt_version,
            request_id=str(request_id) if request_id else None,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            finish_reason=str(finish_reason) if finish_reason else None,
            latency_seconds=latency_seconds,
            used_json_object_fallback=used_fallback,
        )

    def extract_chunk_knowledge(
        self,
        *,
        recording_title: str,
        detected_language: str | None,
        chunk_index: int,
        total_chunks: int,
        formatted_transcript: str,
    ) -> KnowledgeCallResult[ChunkExtractionPayload]:
        """Extract grounded candidate topics and items from one transcript chunk."""
        messages = build_extraction_messages(
            recording_title=recording_title,
            detected_language=detected_language,
            chunk_index=chunk_index,
            total_chunks=total_chunks,
            formatted_transcript=formatted_transcript,
        )
        return self._call_structured_json(
            operation="knowledge_extraction",
            prompt_version=EXTRACTION_PROMPT_VERSION,
            messages=messages,
            json_schema=EXTRACTION_JSON_SCHEMA,
            model_cls=ChunkExtractionPayload,
        )

    def merge_knowledge(
        self,
        *,
        recording_title: str,
        detected_language: str | None,
        chunk_extractions: list[dict[str, Any]],
    ) -> KnowledgeCallResult[MergedKnowledgePayload]:
        """Consolidate per-chunk extractions into a global hierarchy and overview."""
        messages = build_merge_messages(
            recording_title=recording_title,
            detected_language=detected_language,
            chunk_extractions=chunk_extractions,
        )
        return self._call_structured_json(
            operation="knowledge_merge",
            prompt_version=MERGE_PROMPT_VERSION,
            messages=messages,
            json_schema=MERGE_JSON_SCHEMA,
            model_cls=MergedKnowledgePayload,
        )
