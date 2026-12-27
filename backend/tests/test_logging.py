"""Tests for structured JSON logging, request context, and secret redaction."""

from __future__ import annotations

import json
import logging

from app.core.logging import (
    SecretRedactingFilter,
    StructuredJsonFormatter,
    redact_secrets,
    request_id_var,
)


def test_redact_secrets_masks_known_patterns_and_values() -> None:
    raw = (
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.secret "
        "apikey=myapikey123 "
        "sb_secret_abcDEF123456 "
        "postgresql+psycopg://postgres:myDbPass@host:5432/postgres "
        "https://storage.local/object?token=signedTokenXYZ "
        "custom_secret_token"
    )
    cleaned = redact_secrets(raw, extra_secrets=("custom_secret_token",))
    assert "eyJhbGciOiJIUzI1NiJ9.secret" not in cleaned
    assert "myapikey123" not in cleaned
    assert "abcDEF123456" not in cleaned
    assert "myDbPass" not in cleaned
    assert "signedTokenXYZ" not in cleaned
    assert "custom_secret_token" not in cleaned
    assert "[REDACTED]" in cleaned


def test_redact_secrets_handles_special_chars_and_multiple_db_urls() -> None:
    raw = (
        "primary=postgresql+psycopg://postgres.ref:p@ss/w:1@aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require "
        "secondary=postgresql://user:other%2Fpw@db.example.local:5432/postgres"
    )
    cleaned = redact_secrets(raw)
    assert "p@ss/w:1" not in cleaned
    assert "ss/w:1" not in cleaned
    assert "other%2Fpw" not in cleaned
    assert cleaned.count("[REDACTED]") == 2
    assert "aws-0-ap-south-1.pooler.supabase.com:5432/postgres" in cleaned
    assert "db.example.local:5432/postgres" in cleaned


def test_structured_json_formatter_includes_required_fields_and_request_id() -> None:
    formatter = StructuredJsonFormatter(secrets=("top_secret_value",))
    log_filter = SecretRedactingFilter(secrets=("top_secret_value",))

    record = logging.LogRecord(
        name="app.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Processing request with %s",
        args=("top_secret_value",),
        exc_info=None,
    )
    token = request_id_var.set("req-12345")
    try:
        assert log_filter.filter(record) is True
        output = formatter.format(record)
    finally:
        request_id_var.reset(token)

    payload = json.loads(output)
    assert payload["level"] == "INFO"
    assert payload["logger"] == "app.test"
    assert payload["request_id"] == "req-12345"
    assert "timestamp" in payload
    assert "top_secret_value" not in payload["message"]
    assert "[REDACTED]" in payload["message"]
