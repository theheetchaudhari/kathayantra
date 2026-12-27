"""Health and readiness endpoint schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

DependencyState = Literal["ok", "not_configured", "unavailable"]


class HealthResponse(BaseModel):
    """Liveness response indicating the API process is running."""

    status: Literal["ok"]
    service: str
    environment: str
    version: str
    timestamp: str


class DependencyStatus(BaseModel):
    """Readiness check result for a single backend dependency."""

    status: DependencyState
    latency_ms: float | None = None
    detail: str


class ReadinessResponse(BaseModel):
    """Readiness response aggregating required dependency checks."""

    status: Literal["ready", "not_ready"]
    service: str
    timestamp: str
    checks: dict[str, DependencyStatus]
