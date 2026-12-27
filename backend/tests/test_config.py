"""Tests for Pydantic Settings configuration, validation, and secret redaction."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import ConfigurationError, Settings


def test_settings_defaults_and_optional_sarvam_key(
    clean_env: pytest.MonkeyPatch,
) -> None:
    settings = Settings(_env_file=None)
    assert settings.environment == "development"
    assert settings.log_level == "INFO"
    assert settings.cors_origins_list == ["http://localhost:5173"]
    assert settings.supabase_url is None
    assert settings.supabase_secret_key is None
    assert settings.supabase_db_url is None
    assert settings.sarvam_api_key is None


def test_settings_parses_comma_and_json_cors_origins(
    clean_env: pytest.MonkeyPatch,
) -> None:
    csv_settings = Settings(
        _env_file=None,
        CORS_ALLOWED_ORIGINS="http://localhost:5173, https://app.example.com/ , http://localhost:5173",
    )
    assert csv_settings.cors_origins_list == [
        "http://localhost:5173",
        "https://app.example.com",
    ]

    json_settings = Settings(
        _env_file=None,
        CORS_ALLOWED_ORIGINS='["http://localhost:5173", "https://staging.example.com"]',
    )
    assert json_settings.cors_origins_list == [
        "http://localhost:5173",
        "https://staging.example.com",
    ]


def test_settings_rejects_wildcard_cors_in_production(
    clean_env: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValidationError, match="production"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            CORS_ALLOWED_ORIGINS="*",
        )


def test_settings_rejects_wildcard_mixed_with_explicit_origin(
    clean_env: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValidationError, match="cannot be combined"):
        Settings(
            _env_file=None,
            CORS_ALLOWED_ORIGINS="*,http://localhost:5173",
        )


def test_settings_rejects_invalid_supabase_url(clean_env: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="SUPABASE_URL"):
        Settings(_env_file=None, SUPABASE_URL="ftp://invalid.local")


def test_settings_normalizes_and_validates_db_url(
    clean_env: pytest.MonkeyPatch,
) -> None:
    pg_settings = Settings(
        _env_file=None,
        SUPABASE_DB_URL="postgresql://postgres:supersecret@db.example.local:5432/postgres",
    )
    assert (
        pg_settings.normalized_db_url
        == "postgresql+psycopg://postgres:supersecret@db.example.local:5432/postgres"
    )

    legacy_settings = Settings(
        _env_file=None,
        SUPABASE_DB_URL="postgres://postgres:supersecret@db.example.local:5432/postgres",
    )
    assert (
        legacy_settings.normalized_db_url
        == "postgresql+psycopg://postgres:supersecret@db.example.local:5432/postgres"
    )

    with pytest.raises(ValidationError, match="SUPABASE_DB_URL"):
        Settings(_env_file=None, SUPABASE_DB_URL="sqlite:///local.db")


def test_settings_encodes_special_chars_in_db_url_and_preserves_query_params(
    clean_env: pytest.MonkeyPatch,
) -> None:
    # Unencoded slash and colon in password + uppercase scheme + sslmode query param.
    raw_special = (
        "POSTGRESQL://postgres.projref:ab/cd:ef@"
        "aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    settings = Settings(_env_file=None, SUPABASE_DB_URL=raw_special)
    assert settings.normalized_db_url == (
        "postgresql+psycopg://postgres.projref:ab%2Fcd%3Aef@"
        "aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    secrets = settings.secret_values()
    assert "ab/cd:ef" in secrets
    assert "ab%2Fcd%3Aef" in secrets
    assert settings.normalized_db_url in secrets

    # Already percent-encoded password must not be double-encoded.
    already_encoded = (
        "postgresql://postgres.projref:ab%40cd%2Fef@"
        "aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    )
    encoded_settings = Settings(_env_file=None, SUPABASE_DB_URL=already_encoded)
    assert encoded_settings.normalized_db_url == (
        "postgresql+psycopg://postgres.projref:ab%40cd%2Fef@"
        "aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    )
    encoded_secrets = encoded_settings.secret_values()
    assert "ab@cd/ef" in encoded_secrets
    assert "ab%40cd%2Fef" in encoded_secrets


def test_settings_invalid_db_url_error_does_not_leak_secret(
    clean_env: pytest.MonkeyPatch,
) -> None:
    secret_pw = "leak_guard_secret_pw"
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, SUPABASE_DB_URL=f"mysql://user:{secret_pw}@host/db")
    assert secret_pw not in str(exc_info.value)


def test_empty_strings_treated_as_unconfigured(clean_env: pytest.MonkeyPatch) -> None:
    settings = Settings(
        _env_file=None,
        SUPABASE_URL="   ",
        SUPABASE_SECRET_KEY="",
        SUPABASE_DB_URL="   ",
        SARVAM_API_KEY="",
    )
    assert settings.supabase_url is None
    assert settings.supabase_secret_key is None
    assert settings.supabase_db_url is None
    assert settings.sarvam_api_key is None


def test_require_helpers_report_missing_configuration(
    clean_env: pytest.MonkeyPatch,
) -> None:
    settings = Settings(_env_file=None)
    with pytest.raises(ConfigurationError, match="SUPABASE_URL, SUPABASE_SECRET_KEY"):
        settings.require_supabase_config()

    with pytest.raises(ConfigurationError, match="SUPABASE_DB_URL"):
        settings.require_database_url()


def test_validate_startup_warns_in_dev_and_raises_in_production(
    clean_env: pytest.MonkeyPatch,
) -> None:
    dev_settings = Settings(_env_file=None, ENVIRONMENT="development")
    warnings = dev_settings.validate_startup()
    assert len(warnings) == 1
    assert "SUPABASE_DB_URL" in warnings[0]

    prod_settings = Settings(_env_file=None, ENVIRONMENT="production")
    with pytest.raises(ConfigurationError, match="SUPABASE_URL"):
        prod_settings.validate_startup()


def test_secrets_are_redacted_in_repr_and_safe_summary(
    clean_env: pytest.MonkeyPatch,
) -> None:
    secret_key = "sb_secret_test_value_should_never_leak"
    db_password = "ultra_secret_db_password"
    db_url = (
        f"postgresql+psycopg://postgres:{db_password}@db.example.local:5432/postgres"
    )
    sarvam_key = "sarvam_test_secret_key"

    settings = Settings(
        _env_file=None,
        SUPABASE_URL="https://example.supabase.co",
        SUPABASE_SECRET_KEY=secret_key,
        SUPABASE_DB_URL=db_url,
        SARVAM_API_KEY=sarvam_key,
    )

    rendered = repr(settings)
    assert secret_key not in rendered
    assert db_password not in rendered
    assert sarvam_key not in rendered

    summary = settings.safe_summary()
    summary_str = str(summary)
    assert secret_key not in summary_str
    assert db_password not in summary_str
    assert sarvam_key not in summary_str
    assert summary["supabase_url_configured"] is True
    assert summary["supabase_secret_key_configured"] is True
    assert summary["supabase_db_url_configured"] is True
    assert summary["sarvam_api_key_configured"] is True

    secret_values = settings.secret_values()
    assert secret_key in secret_values
    assert db_password in secret_values
    assert sarvam_key in secret_values
