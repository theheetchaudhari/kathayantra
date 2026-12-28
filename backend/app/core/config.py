"""Centralized application settings loaded via Pydantic Settings."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urlparse

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

_BACKEND_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"

EnvironmentType = Literal["development", "staging", "production", "test"]
LogLevelType = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
SarvamTranscriptionMode = Literal[
    "transcribe", "translate", "verbatim", "translit", "codemix"
]
SarvamTimestampGranularity = Literal["segment", "word"]
SarvamReasoningEffort = Literal["low", "medium", "high"]

SARVAM_SUPPORTED_LANGUAGE_CODES: frozenset[str] = frozenset(
    {
        "unknown",
        "hi-IN",
        "bn-IN",
        "kn-IN",
        "ml-IN",
        "mr-IN",
        "od-IN",
        "pa-IN",
        "ta-IN",
        "te-IN",
        "en-IN",
        "gu-IN",
        "as-IN",
        "ur-IN",
        "ne-IN",
        "kok-IN",
        "ks-IN",
        "sd-IN",
        "sa-IN",
        "sat-IN",
        "mni-IN",
        "brx-IN",
        "mai-IN",
        "doi-IN",
    }
)


class ConfigurationError(ValueError):
    """Raised when required application configuration is missing or invalid."""


def _parse_db_url(raw: str) -> URL:
    """Parse a PostgreSQL URL with SQLAlchemy without leaking credentials on error."""
    try:
        parsed = make_url(raw)
    except ArgumentError:
        raise ValueError(
            "SUPABASE_DB_URL must use a postgresql://, postgres://, or "
            "postgresql+psycopg:// URL with a valid hostname."
        ) from None

    allowed_schemes = {"postgresql", "postgres", "postgresql+psycopg"}
    if parsed.drivername.lower() not in allowed_schemes or not parsed.host:
        raise ValueError(
            "SUPABASE_DB_URL must use a postgresql://, postgres://, or "
            "postgresql+psycopg:// URL with a valid hostname."
        )
    return parsed


def _parse_origins(raw: str | list[str]) -> list[str]:
    """Parse comma-separated or JSON-array CORS origins into a deduplicated list."""
    if isinstance(raw, list):
        candidates = raw
    else:
        stripped = raw.strip()
        if not stripped:
            return []
        if stripped.startswith("["):
            parsed = json.loads(stripped)
            if not isinstance(parsed, list):
                raise ValueError(
                    "CORS_ALLOWED_ORIGINS JSON value must be a list of strings."
                )
            candidates = [str(item) for item in parsed]
        else:
            candidates = stripped.split(",")

    origins: list[str] = []
    seen: set[str] = set()
    for item in candidates:
        origin = item.strip().rstrip("/")
        if not origin:
            continue
        if origin != "*":
            parsed_url = urlparse(origin)
            if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
                raise ValueError(
                    f"Invalid CORS origin '{origin}'. Expected http(s)://host[:port]."
                )
        if origin not in seen:
            seen.add(origin)
            origins.append(origin)
    return origins


class Settings(BaseSettings):
    """Validated runtime configuration for the Kathayantra backend."""

    model_config = SettingsConfigDict(
        env_file=_BACKEND_ENV_PATH,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        hide_input_in_errors=True,
    )

    app_name: str = "kathayantra-backend"
    app_version: str = "0.1.0"
    environment: EnvironmentType = "development"
    log_level: LogLevelType = "INFO"

    cors_allowed_origins: str = "http://localhost:5173"

    supabase_url: str | None = None
    supabase_secret_key: SecretStr | None = None
    supabase_db_url: SecretStr | None = None
    sarvam_api_key: SecretStr | None = None

    # Database connection pool defaults (SQLAlchemy + psycopg)
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_timeout_seconds: int = Field(default=30, ge=1, le=120)
    db_pool_recycle_seconds: int = Field(default=1800, ge=60, le=86400)
    db_connect_timeout_seconds: int = Field(default=5, ge=1, le=60)

    # HTTP security and timeout defaults
    max_request_body_bytes: int = Field(default=1_048_576, ge=1024, le=10_485_760)
    supabase_health_timeout_seconds: float = Field(default=5.0, ge=0.5, le=30.0)

    # Storage and upload handshake defaults
    storage_bucket_recordings: str = Field(
        default="recordings", min_length=1, max_length=63
    )
    max_upload_size_mb: int = Field(default=50, ge=1, le=500)
    signed_audio_url_expires_seconds: int = Field(default=300, ge=30, le=3600)

    # Sarvam Saaras V4 Batch transcription defaults
    sarvam_transcription_model: str = Field(
        default="saaras:v4", min_length=1, max_length=64
    )
    sarvam_transcription_mode: SarvamTranscriptionMode = "transcribe"
    sarvam_language_code: str | None = None
    sarvam_timestamp_granularity: SarvamTimestampGranularity = "segment"
    sarvam_diarization_enabled: bool = False
    sarvam_num_speakers: int | None = Field(default=None, ge=1, le=20)
    sarvam_poll_interval_seconds: float = Field(default=5.0, ge=0.1, le=60.0)
    sarvam_poll_timeout_seconds: float = Field(default=900.0, ge=5.0, le=7200.0)
    sarvam_http_timeout_seconds: float = Field(default=60.0, ge=5.0, le=300.0)
    sarvam_upload_timeout_seconds: float = Field(default=300.0, ge=10.0, le=1800.0)
    sarvam_download_timeout_seconds: float = Field(default=120.0, ge=10.0, le=600.0)
    sarvam_storage_download_timeout_seconds: float = Field(
        default=120.0, ge=10.0, le=600.0
    )

    # Sarvam 105B knowledge extraction, merging, and chunking defaults
    sarvam_knowledge_model: str = Field(
        default="sarvam-105b", min_length=1, max_length=64
    )
    sarvam_knowledge_reasoning_effort: SarvamReasoningEffort | None = "medium"
    sarvam_knowledge_temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    sarvam_knowledge_max_tokens: int = Field(default=8192, ge=512, le=32768)
    sarvam_knowledge_timeout_seconds: float = Field(default=120.0, ge=10.0, le=600.0)
    knowledge_chunk_max_tokens: int = Field(default=3000, ge=300, le=16000)
    knowledge_chunk_overlap_tokens: int = Field(default=300, ge=0, le=4000)

    # Background worker and PostgreSQL processing queue defaults
    worker_id: str | None = None
    worker_poll_interval_seconds: float = Field(default=2.0, ge=0.05, le=60.0)
    worker_lease_timeout_seconds: int = Field(default=600, ge=10, le=7200)
    worker_heartbeat_interval_seconds: float = Field(default=30.0, ge=0.1, le=300.0)
    worker_max_attempts: int = Field(default=3, ge=1, le=10)
    worker_retry_base_delay_seconds: int = Field(default=30, ge=1, le=3600)
    worker_retry_max_delay_seconds: int = Field(default=900, ge=1, le=86400)

    @field_validator("environment", mode="before")
    @classmethod
    def _normalize_environment(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("supabase_url", mode="before")
    @classmethod
    def _normalize_supabase_url(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise TypeError("SUPABASE_URL must be a string.")
        cleaned = value.strip().rstrip("/")
        if not cleaned:
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("SUPABASE_URL must be a valid http(s) URL.")
        return cleaned

    @field_validator("supabase_secret_key", "sarvam_api_key", mode="before")
    @classmethod
    def _empty_secret_to_none(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned if cleaned else None
        return value

    @field_validator("worker_id", mode="before")
    @classmethod
    def _empty_worker_id_to_none(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned if cleaned else None
        return value

    @field_validator("sarvam_transcription_model", mode="before")
    @classmethod
    def _validate_sarvam_model(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("SARVAM_TRANSCRIPTION_MODEL must not be empty.")
            if cleaned.lower() == "saaras:v3":
                raise ValueError(
                    "Deprecated model 'saaras:v3' is not supported; use 'saaras:v4'."
                )
            return cleaned
        return value

    @field_validator("sarvam_transcription_mode", mode="before")
    @classmethod
    def _normalize_sarvam_mode(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("sarvam_timestamp_granularity", mode="before")
    @classmethod
    def _normalize_sarvam_granularity(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("sarvam_language_code", mode="before")
    @classmethod
    def _validate_sarvam_language_code(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise TypeError("SARVAM_LANGUAGE_CODE must be a string.")
        cleaned = value.strip()
        if not cleaned or cleaned.lower() in {"auto", "unknown"}:
            return None
        if cleaned not in SARVAM_SUPPORTED_LANGUAGE_CODES:
            raise ValueError(
                f"Unsupported SARVAM_LANGUAGE_CODE '{cleaned}'. "
                "Leave blank for automatic detection or provide a supported BCP-47 code."
            )
        return cleaned

    @field_validator("sarvam_knowledge_model", mode="before")
    @classmethod
    def _validate_sarvam_knowledge_model(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("SARVAM_KNOWLEDGE_MODEL must not be empty.")
            return cleaned
        return value

    @field_validator("sarvam_knowledge_reasoning_effort", mode="before")
    @classmethod
    def _normalize_reasoning_effort(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip().lower()
            if not cleaned or cleaned in {"null", "off"}:
                return None
            return cleaned
        return value

    @field_validator("sarvam_num_speakers", mode="before")
    @classmethod
    def _empty_num_speakers_to_none(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("supabase_db_url", mode="before")
    @classmethod
    def _validate_db_url(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, SecretStr):
            raw = value.get_secret_value()
        elif isinstance(value, str):
            raw = value
        else:
            raise TypeError("SUPABASE_DB_URL must be a string.")

        cleaned = raw.strip()
        if not cleaned:
            return None

        _parse_db_url(cleaned)
        return cleaned

    @model_validator(mode="after")
    def _validate_cors_security(self) -> Settings:
        origins = self.cors_origins_list
        if "*" in origins:
            if self.environment == "production":
                raise ValueError(
                    "Wildcard '*' CORS origins are not allowed in production."
                )
            if len(origins) > 1:
                raise ValueError(
                    "Wildcard '*' cannot be combined with explicit CORS origins."
                )
        if self.worker_retry_max_delay_seconds < self.worker_retry_base_delay_seconds:
            raise ValueError(
                "WORKER_RETRY_MAX_DELAY_SECONDS must be >= WORKER_RETRY_BASE_DELAY_SECONDS."
            )
        if (
            self.sarvam_transcription_mode == "translate"
            and self.sarvam_timestamp_granularity == "word"
        ):
            raise ValueError(
                "SARVAM_TIMESTAMP_GRANULARITY='word' is not supported with "
                "SARVAM_TRANSCRIPTION_MODE='translate'."
            )
        if self.knowledge_chunk_overlap_tokens >= self.knowledge_chunk_max_tokens:
            raise ValueError(
                "KNOWLEDGE_CHUNK_OVERLAP_TOKENS must be < KNOWLEDGE_CHUNK_MAX_TOKENS."
            )
        return self

    @property
    def max_upload_size_bytes(self) -> int:
        """Return the maximum permitted audio upload size in bytes."""
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def cors_origins_list(self) -> list[str]:
        """Return validated CORS origins as a list of strings."""
        return _parse_origins(self.cors_allowed_origins)

    @property
    def normalized_db_url(self) -> str | None:
        """Return the URL-encoded SQLAlchemy psycopg URL without exposing it in logs."""
        if self.supabase_db_url is None:
            return None
        raw = self.supabase_db_url.get_secret_value()
        parsed = _parse_db_url(raw)
        return parsed.set(drivername="postgresql+psycopg").render_as_string(
            hide_password=False
        )

    def missing_supabase_vars(self) -> list[str]:
        """Return names of missing Supabase API/client environment variables."""
        missing: list[str] = []
        if not self.supabase_url:
            missing.append("SUPABASE_URL")
        if (
            self.supabase_secret_key is None
            or not self.supabase_secret_key.get_secret_value()
        ):
            missing.append("SUPABASE_SECRET_KEY")
        return missing

    def require_supabase_config(self) -> tuple[str, str]:
        """Return validated (supabase_url, supabase_secret_key) or raise ConfigurationError."""
        missing = self.missing_supabase_vars()
        if missing:
            raise ConfigurationError(
                f"Missing required Supabase environment variable(s): {', '.join(missing)}. "
                "Set them in backend/.env."
            )
        assert self.supabase_url is not None
        assert self.supabase_secret_key is not None
        return self.supabase_url, self.supabase_secret_key.get_secret_value()

    def require_database_url(self) -> str:
        """Return the normalized SQLAlchemy DB URL or raise ConfigurationError."""
        url = self.normalized_db_url
        if not url:
            raise ConfigurationError(
                "Missing required database environment variable: SUPABASE_DB_URL. "
                "Set it in backend/.env using the Supabase Session pooler URI "
                "formatted as postgresql+psycopg://..."
            )
        return url

    def require_sarvam_api_key(self) -> str:
        """Return the configured Sarvam API key or raise ConfigurationError."""
        if (
            self.sarvam_api_key is None
            or not self.sarvam_api_key.get_secret_value().strip()
        ):
            raise ConfigurationError(
                "Missing required AI service environment variable: SARVAM_API_KEY. "
                "Set it in backend/.env before running transcription jobs."
            )
        return self.sarvam_api_key.get_secret_value().strip()

    def validate_startup(self, *, strict: bool | None = None) -> list[str]:
        """Validate startup configuration.

        In production (or when strict=True), missing Supabase or database settings
        raise ConfigurationError. In non-production modes, warnings are returned
        so /api/v1/health remains usable while /api/v1/ready reports missing checks.
        """
        enforce = (self.environment == "production") if strict is None else strict
        missing: list[str] = self.missing_supabase_vars()
        if not self.normalized_db_url:
            missing.append("SUPABASE_DB_URL")

        warnings: list[str] = []
        if missing:
            message = f"Missing backend environment variable(s): {', '.join(missing)}."
            if enforce:
                raise ConfigurationError(message)
            warnings.append(message)

        if "*" in self.cors_origins_list and not enforce:
            warnings.append(
                "Wildcard '*' CORS origin is enabled in non-production mode."
            )

        return warnings

    def secret_values(self) -> list[str]:
        """Return configured secret strings for log redaction filters."""
        secrets: list[str] = []

        def _add(value: str | None) -> None:
            if value and value not in secrets:
                secrets.append(value)

        for candidate in (
            self.supabase_secret_key,
            self.supabase_db_url,
            self.sarvam_api_key,
        ):
            if candidate is not None:
                _add(candidate.get_secret_value())
        if self.supabase_db_url is not None:
            raw_db_url = self.supabase_db_url.get_secret_value()
            try:
                parsed = _parse_db_url(raw_db_url)
            except ValueError:
                parsed = None
            if parsed is not None:
                normalized = parsed.set(
                    drivername="postgresql+psycopg"
                ).render_as_string(hide_password=False)
                _add(normalized)
                if parsed.password:
                    _add(parsed.password)
                    _add(quote(parsed.password, safe=""))
        return secrets

    def safe_summary(self) -> dict[str, object]:
        """Return a non-sensitive summary safe for structured startup logs."""
        return {
            "app_name": self.app_name,
            "app_version": self.app_version,
            "environment": self.environment,
            "log_level": self.log_level,
            "cors_allowed_origins": self.cors_origins_list,
            "supabase_url_configured": bool(self.supabase_url),
            "supabase_secret_key_configured": self.supabase_secret_key is not None,
            "supabase_db_url_configured": self.supabase_db_url is not None,
            "sarvam_api_key_configured": self.sarvam_api_key is not None,
            "sarvam_transcription_model": self.sarvam_transcription_model,
            "sarvam_transcription_mode": self.sarvam_transcription_mode,
            "sarvam_knowledge_model": self.sarvam_knowledge_model,
            "sarvam_knowledge_reasoning_effort": self.sarvam_knowledge_reasoning_effort,
            "knowledge_chunk_max_tokens": self.knowledge_chunk_max_tokens,
            "knowledge_chunk_overlap_tokens": self.knowledge_chunk_overlap_tokens,
            "sarvam_language_code": self.sarvam_language_code,
            "sarvam_timestamp_granularity": self.sarvam_timestamp_granularity,
            "sarvam_diarization_enabled": self.sarvam_diarization_enabled,
            "sarvam_poll_interval_seconds": self.sarvam_poll_interval_seconds,
            "sarvam_poll_timeout_seconds": self.sarvam_poll_timeout_seconds,
            "storage_bucket_recordings": self.storage_bucket_recordings,
            "max_upload_size_mb": self.max_upload_size_mb,
            "signed_audio_url_expires_seconds": self.signed_audio_url_expires_seconds,
            "worker_poll_interval_seconds": self.worker_poll_interval_seconds,
            "worker_lease_timeout_seconds": self.worker_lease_timeout_seconds,
            "worker_heartbeat_interval_seconds": self.worker_heartbeat_interval_seconds,
            "worker_max_attempts": self.worker_max_attempts,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings loaded from backend/.env and environment."""
    return Settings()


def reset_settings_cache() -> None:
    """Clear the cached Settings instance (intended for tests)."""
    get_settings.cache_clear()
