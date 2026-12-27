"""Shared pytest fixtures for Kathayantra backend tests."""

from __future__ import annotations

from collections.abc import Generator

import pytest

from app.core.config import reset_settings_cache
from app.db.session import dispose_engine
from app.services.supabase_client import reset_supabase_client_cache

_ENV_KEYS = (
    "ENVIRONMENT",
    "LOG_LEVEL",
    "CORS_ALLOWED_ORIGINS",
    "SUPABASE_URL",
    "SUPABASE_SECRET_KEY",
    "SUPABASE_DB_URL",
    "SARVAM_API_KEY",
)


@pytest.fixture(autouse=True)
def reset_caches() -> Generator[None]:
    """Ensure settings, DB engine, and Supabase client caches never leak across tests."""
    reset_settings_cache()
    reset_supabase_client_cache()
    dispose_engine()
    yield
    reset_settings_cache()
    reset_supabase_client_cache()
    dispose_engine()


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Clear backend env vars so tests run deterministically without backend/.env."""
    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    return monkeypatch
