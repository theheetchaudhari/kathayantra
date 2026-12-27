"""Structured logging with request context and secret redaction."""

from __future__ import annotations

import contextvars
import json
import logging
import re
import sys
from datetime import UTC, datetime

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default="-"
)

_REDACTED = "[REDACTED]"

# Patterns covering common credential formats in URLs, headers, and key-value strings.
_SENSITIVE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,;\"']+"),
        r"\1" + _REDACTED,
    ),
    (re.compile(r"(?i)(apikey\s*[:=]\s*)[^\s,;\"']+"), r"\1" + _REDACTED),
    (
        re.compile(
            r"(?i)(api[-_]subscription[-_]key['\"]?\s*[:=]\s*['\"]?)[^\s,;\"']+"
        ),
        r"\1" + _REDACTED,
    ),
    (
        re.compile(r"(?i)(x-api-key['\"]?\s*[:=]\s*['\"]?)[^\s,;\"']+"),
        r"\1" + _REDACTED,
    ),
    (re.compile(r"(?i)(sb_secret_)[A-Za-z0-9_\-]+"), r"\1" + _REDACTED),
    (re.compile(r"\b(sk_)[A-Za-z0-9_\-]{8,}"), r"\1" + _REDACTED),
    (
        re.compile(
            r"(?i)(postgres(?:ql(?:\+psycopg)?)?://[^:/\s]+:)[^\s\"']+(@[A-Za-z0-9._\-\[\]:]+(?=[/?#\s\"',;)]|$))"
        ),
        r"\1" + _REDACTED + r"\2",
    ),
    (
        re.compile(r"(?i)([?&](?:token|sig|signature|apikey|api_key)=)[^&\s\"']+"),
        r"\1" + _REDACTED,
    ),
)


def redact_secrets(text: str, extra_secrets: tuple[str, ...] = ()) -> str:
    """Redact known secret values and credential patterns from log text."""
    sanitized = text
    for secret in extra_secrets:
        if secret and len(secret) >= 4:
            sanitized = sanitized.replace(secret, _REDACTED)
    for pattern, replacement in _SENSITIVE_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


class SecretRedactingFilter(logging.Filter):
    """Filter that scrubs secrets from log messages and formatted arguments."""

    def __init__(self, secrets: tuple[str, ...] = ()) -> None:
        super().__init__()
        self._secrets = secrets

    def update_secrets(self, secrets: tuple[str, ...]) -> None:
        self._secrets = secrets

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except TypeError, ValueError:
            message = str(record.msg)
        record.msg = redact_secrets(message, self._secrets)
        record.args = None

        request_id = request_id_var.get()
        record.request_id = request_id  # type: ignore[attr-defined]
        return True


class StructuredJsonFormatter(logging.Formatter):
    """Format log records as single-line structured JSON."""

    _STANDARD_FIELDS = frozenset(
        {
            "name",
            "msg",
            "args",
            "levelname",
            "levelno",
            "pathname",
            "filename",
            "module",
            "exc_info",
            "exc_text",
            "stack_info",
            "lineno",
            "funcName",
            "created",
            "msecs",
            "relativeCreated",
            "thread",
            "threadName",
            "processName",
            "process",
            "message",
            "taskName",
            "request_id",
        }
    )

    def __init__(self, secrets: tuple[str, ...] = ()) -> None:
        super().__init__()
        self._secrets = secrets

    def update_secrets(self, secrets: tuple[str, ...]) -> None:
        self._secrets = secrets

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", request_id_var.get()),
            "message": redact_secrets(record.getMessage(), self._secrets),
        }

        for key, value in record.__dict__.items():
            if key not in self._STANDARD_FIELDS and not key.startswith("_"):
                if isinstance(value, str):
                    payload[key] = redact_secrets(value, self._secrets)
                else:
                    payload[key] = value

        if record.exc_info:
            formatted_exc = self.formatException(record.exc_info)
            payload["exception"] = redact_secrets(formatted_exc, self._secrets)

        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO", secrets: tuple[str, ...] = ()) -> None:
    """Configure root structured JSON logging with secret redaction."""
    root_logger = logging.getLogger()
    root_logger.setLevel(level.upper())

    handler = None
    for existing in root_logger.handlers:
        if getattr(existing, "_kathayantra_handler", False):
            handler = existing
            break

    if handler is None:
        handler = logging.StreamHandler(sys.stdout)
        handler._kathayantra_handler = True  # type: ignore[attr-defined]
        handler.setFormatter(StructuredJsonFormatter(secrets=secrets))
        handler.addFilter(SecretRedactingFilter(secrets=secrets))
        root_logger.handlers = [handler]
    else:
        if isinstance(handler.formatter, StructuredJsonFormatter):
            handler.formatter.update_secrets(secrets)
        for filt in handler.filters:
            if isinstance(filt, SecretRedactingFilter):
                filt.update_secrets(secrets)

    # Keep verbose third-party loggers at WARNING unless debugging
    quiet_level = logging.INFO if level.upper() == "DEBUG" else logging.WARNING
    for noisy in ("httpx", "httpcore", "urllib3"):
        logging.getLogger(noisy).setLevel(quiet_level)
