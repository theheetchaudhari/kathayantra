"""Tests for SQLAlchemy engine config, session lifecycle, and DB health checks."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.exc import OperationalError

from app.core.config import ConfigurationError, Settings
from app.db.session import build_engine, check_database_health, get_db


def test_build_engine_configures_pooling_and_psycopg() -> None:
    with patch("app.db.session.create_engine") as mock_create_engine:
        build_engine(
            "postgresql+psycopg://postgres:secret@db.example.local:5432/postgres",
            pool_size=7,
            max_overflow=12,
            pool_timeout_seconds=15,
            pool_recycle_seconds=900,
            connect_timeout_seconds=4,
        )
    mock_create_engine.assert_called_once()
    args, kwargs = mock_create_engine.call_args
    assert args[0].startswith("postgresql+psycopg://")
    assert kwargs["pool_pre_ping"] is True
    assert kwargs["pool_size"] == 7
    assert kwargs["max_overflow"] == 12
    assert kwargs["pool_timeout"] == 15
    assert kwargs["pool_recycle"] == 900
    assert kwargs["connect_args"] == {"connect_timeout": 4}
    assert kwargs["hide_parameters"] is True


def test_check_database_health_when_url_missing(clean_env: pytest.MonkeyPatch) -> None:
    empty_settings = Settings(_env_file=None, SUPABASE_DB_URL=None)
    with patch("app.db.session.get_settings", return_value=empty_settings):
        status = check_database_health()
    assert status.status == "not_configured"
    assert status.latency_ms is None
    assert "SUPABASE_DB_URL" in status.detail


def test_check_database_health_success_mocked(clean_env: pytest.MonkeyPatch) -> None:
    configured = Settings(
        _env_file=None,
        SUPABASE_DB_URL="postgresql+psycopg://postgres:secret@db.example.local:5432/postgres",
    )
    mock_conn = MagicMock()
    mock_engine = MagicMock()
    mock_engine.connect.return_value.__enter__.return_value = mock_conn

    with (
        patch("app.db.session.get_settings", return_value=configured),
        patch("app.db.session.get_engine", return_value=mock_engine),
    ):
        status = check_database_health()

    assert status.status == "ok"
    assert status.latency_ms is not None
    assert status.latency_ms >= 0
    mock_conn.execute.assert_called_once()


def test_check_database_health_failure_does_not_leak_credentials(
    clean_env: pytest.MonkeyPatch,
) -> None:
    secret_password = "very_secret_password_999"
    configured = Settings(
        _env_file=None,
        SUPABASE_DB_URL=f"postgresql+psycopg://postgres:{secret_password}@db.example.local:5432/postgres",
    )
    mock_engine = MagicMock()
    mock_engine.connect.side_effect = OperationalError(
        "SELECT 1",
        None,
        Exception(f"password authentication failed for {secret_password}"),
    )

    with (
        patch("app.db.session.get_settings", return_value=configured),
        patch("app.db.session.get_engine", return_value=mock_engine),
    ):
        status = check_database_health()

    assert status.status == "unavailable"
    assert secret_password not in status.detail
    assert "db.example.local" not in status.detail


def test_get_db_closes_session_and_rolls_back_on_error() -> None:
    mock_session = MagicMock()
    mock_factory = MagicMock(return_value=mock_session)

    with patch("app.db.session.get_session_factory", return_value=mock_factory):
        gen = get_db()
        yielded = next(gen)
        assert yielded is mock_session
        with pytest.raises(RuntimeError, match="boom"):
            gen.throw(RuntimeError("boom"))

    mock_session.rollback.assert_called_once()
    mock_session.close.assert_called_once()


def test_get_db_raises_when_db_url_missing(clean_env: pytest.MonkeyPatch) -> None:
    empty_settings = Settings(_env_file=None, SUPABASE_DB_URL=None)
    with (
        patch("app.db.session.get_settings", return_value=empty_settings),
        pytest.raises(ConfigurationError, match="SUPABASE_DB_URL"),
    ):
        gen = get_db()
        next(gen)
