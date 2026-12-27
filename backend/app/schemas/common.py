"""Shared API response and error envelope schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    """Structured error detail payload."""

    code: str
    message: str
    details: Any = None


class ErrorEnvelope(BaseModel):
    """Standard Kathayantra API error envelope."""

    error: ErrorDetail
