"""Liveness and readiness endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import provide_settings
from app.core.config import Settings
from app.db.session import check_database_health
from app.schemas.health import HealthResponse, ReadinessResponse
from app.services.supabase_client import check_supabase_health

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Liveness check",
)
def get_health(
    settings: Annotated[Settings, Depends(provide_settings)],
) -> HealthResponse:
    """Report that the FastAPI process is running."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        environment=settings.environment,
        version=settings.app_version,
        timestamp=datetime.now(UTC).isoformat(),
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadinessResponse,
            "description": "One or more required dependencies are unavailable or unconfigured.",
        }
    },
    summary="Readiness check",
)
def get_readiness(
    response: Response,
    settings: Annotated[Settings, Depends(provide_settings)],
) -> ReadinessResponse:
    """Check required backend dependencies and report their status honestly."""
    db_status = check_database_health()
    supabase_status = check_supabase_health()

    checks = {
        "database": db_status,
        "supabase": supabase_status,
    }
    all_ready = all(check.status == "ok" for check in checks.values())
    if not all_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ready" if all_ready else "not_ready",
        service=settings.app_name,
        timestamp=datetime.now(UTC).isoformat(),
        checks=checks,
    )
