"""Reusable backend-only Supabase client configured from application settings."""

from __future__ import annotations

import logging
import time
from functools import lru_cache

from supabase import Client, ClientOptions, create_client

from app.core.config import ConfigurationError, get_settings
from app.schemas.health import DependencyStatus

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_supabase_client() -> Client:
    """Return a cached backend-only Supabase client configured from Settings."""
    settings = get_settings()
    supabase_url, supabase_secret_key = settings.require_supabase_config()

    timeout_seconds = max(1, int(settings.supabase_health_timeout_seconds))
    options = ClientOptions(
        postgrest_client_timeout=timeout_seconds,
        storage_client_timeout=timeout_seconds,
        function_client_timeout=timeout_seconds,
    )
    logger.info("Initializing backend Supabase client.")
    return create_client(supabase_url, supabase_secret_key, options=options)


def reset_supabase_client_cache() -> None:
    """Clear the cached Supabase client instance (intended for tests)."""
    get_supabase_client.cache_clear()


def check_supabase_health() -> DependencyStatus:
    """Verify Supabase connectivity and secret-key access without leaking credentials."""
    settings = get_settings()
    missing = settings.missing_supabase_vars()
    if missing:
        return DependencyStatus(
            status="not_configured",
            latency_ms=None,
            detail=f"Missing configuration: {', '.join(missing)}.",
        )

    started = time.perf_counter()
    try:
        client = get_supabase_client()
        client.storage.list_buckets()
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        return DependencyStatus(
            status="ok",
            latency_ms=latency_ms,
            detail="Supabase connectivity verified.",
        )
    except ConfigurationError as exc:
        return DependencyStatus(
            status="not_configured",
            latency_ms=None,
            detail=str(exc),
        )
    except Exception as exc:  # noqa: BLE001 - readiness probe must report unavailable without crashing
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        logger.warning(
            "Supabase readiness check failed",
            extra={"error_type": type(exc).__name__, "latency_ms": latency_ms},
        )
        return DependencyStatus(
            status="unavailable",
            latency_ms=latency_ms,
            detail="Supabase connectivity check failed.",
        )
