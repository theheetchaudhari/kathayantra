"""SQLAlchemy 2.x engine and session management for Supabase PostgreSQL.

Note: supabase/migrations/ is the sole source of schema migrations (no Alembic).
Do not create or alter database tables from Python code.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import ConfigurationError, get_settings
from app.schemas.health import DependencyStatus

logger = logging.getLogger(__name__)


def build_engine(
    database_url: str,
    *,
    pool_size: int = 5,
    max_overflow: int = 10,
    pool_timeout_seconds: int = 30,
    pool_recycle_seconds: int = 1800,
    connect_timeout_seconds: int = 5,
) -> Engine:
    """Create a configured SQLAlchemy 2.x engine using the psycopg driver."""
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout_seconds,
        pool_recycle=pool_recycle_seconds,
        connect_args={"connect_timeout": connect_timeout_seconds},
        hide_parameters=True,
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return the cached SQLAlchemy engine built from application settings."""
    settings = get_settings()
    database_url = settings.require_database_url()
    logger.info("Initializing PostgreSQL engine connection pool.")
    return build_engine(
        database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout_seconds=settings.db_pool_timeout_seconds,
        pool_recycle_seconds=settings.db_pool_recycle_seconds,
        connect_timeout_seconds=settings.db_connect_timeout_seconds,
    )


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Return the cached SQLAlchemy sessionmaker bound to the active engine."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session]:
    """Yield a managed SQLAlchemy session with rollback on exception and cleanup."""
    session = get_session_factory()()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def dispose_engine() -> None:
    """Dispose the cached engine pool (if initialized) and reset caches."""
    if get_engine.cache_info().currsize > 0:
        engine = get_engine()
        engine.dispose()
        logger.info("Disposed PostgreSQL engine connection pool.")
    get_session_factory.cache_clear()
    get_engine.cache_clear()


def check_database_health() -> DependencyStatus:
    """Verify PostgreSQL connectivity via SELECT 1 without leaking credentials."""
    settings = get_settings()
    if not settings.normalized_db_url:
        return DependencyStatus(
            status="not_configured",
            latency_ms=None,
            detail="SUPABASE_DB_URL is not configured.",
        )

    started = time.perf_counter()
    try:
        engine = get_engine()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        return DependencyStatus(
            status="ok",
            latency_ms=latency_ms,
            detail="Database connection verified.",
        )
    except ConfigurationError:
        return DependencyStatus(
            status="not_configured",
            latency_ms=None,
            detail="SUPABASE_DB_URL is not configured.",
        )
    except (SQLAlchemyError, OSError) as exc:
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        logger.warning(
            "Database readiness check failed",
            extra={"error_type": type(exc).__name__, "latency_ms": latency_ms},
        )
        return DependencyStatus(
            status="unavailable",
            latency_ms=latency_ms,
            detail="Database connectivity check failed.",
        )
