"""Tests for backend-only Supabase client initialization and health checks."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from app.core.config import ConfigurationError, Settings
from app.services.supabase_client import check_supabase_health, get_supabase_client


def test_get_supabase_client_missing_config_raises(
    clean_env: pytest.MonkeyPatch,
) -> None:
    missing = Settings(_env_file=None, SUPABASE_URL=None, SUPABASE_SECRET_KEY=None)
    with (
        patch("app.services.supabase_client.get_settings", return_value=missing),
        pytest.raises(ConfigurationError, match="SUPABASE_URL"),
    ):
        get_supabase_client()


def test_get_supabase_client_is_cached_and_reusable(
    clean_env: pytest.MonkeyPatch,
) -> None:
    configured = Settings(
        _env_file=None,
        SUPABASE_URL="https://example.supabase.co",
        SUPABASE_SECRET_KEY="sb_secret_mock_key",
    )
    fake_client = MagicMock()

    with (
        patch("app.services.supabase_client.get_settings", return_value=configured),
        patch(
            "app.services.supabase_client.create_client", return_value=fake_client
        ) as mock_cc,
    ):
        client_one = get_supabase_client()
        client_two = get_supabase_client()

    assert client_one is fake_client
    assert client_two is fake_client
    mock_cc.assert_called_once()
    args, kwargs = mock_cc.call_args
    assert args == ("https://example.supabase.co", "sb_secret_mock_key")
    assert "options" in kwargs


def test_check_supabase_health_not_configured(clean_env: pytest.MonkeyPatch) -> None:
    missing = Settings(_env_file=None, SUPABASE_URL=None, SUPABASE_SECRET_KEY=None)
    with patch("app.services.supabase_client.get_settings", return_value=missing):
        status = check_supabase_health()
    assert status.status == "not_configured"
    assert "SUPABASE_URL" in status.detail


def test_check_supabase_health_ok_and_failure_mocked(
    clean_env: pytest.MonkeyPatch,
) -> None:
    configured = Settings(
        _env_file=None,
        SUPABASE_URL="https://example.supabase.co",
        SUPABASE_SECRET_KEY="sb_secret_mock_key",
    )
    fake_client = MagicMock()
    fake_client.storage.list_buckets.return_value = []

    with (
        patch("app.services.supabase_client.get_settings", return_value=configured),
        patch(
            "app.services.supabase_client.get_supabase_client", return_value=fake_client
        ),
    ):
        ok_status = check_supabase_health()

    assert ok_status.status == "ok"
    assert ok_status.latency_ms is not None

    failing_client = MagicMock()
    failing_client.storage.list_buckets.side_effect = RuntimeError(
        "sb_secret_mock_key denied"
    )

    with (
        patch("app.services.supabase_client.get_settings", return_value=configured),
        patch(
            "app.services.supabase_client.get_supabase_client",
            return_value=failing_client,
        ),
    ):
        fail_status = check_supabase_health()

    assert fail_status.status == "unavailable"
    assert "sb_secret_mock_key" not in fail_status.detail
