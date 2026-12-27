"""Reusable FastAPI dependency providers."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy.orm import Session
from supabase import Client

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.services.supabase_client import get_supabase_client


def provide_settings() -> Settings:
    """Provide cached application settings."""
    return get_settings()


def provide_supabase_client() -> Client:
    """Provide the cached backend-only Supabase client."""
    return get_supabase_client()


def provide_db_session() -> Generator[Session]:
    """Provide a request-scoped SQLAlchemy database session."""
    yield from get_db()
