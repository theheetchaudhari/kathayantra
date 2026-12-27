"""Tests for FastAPI app factory, routing, health/readiness, CORS, and error handling."""

from __future__ import annotations

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.errors import AppError
from app.main import create_app
from app.schemas.health import DependencyStatus


def _make_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "ENVIRONMENT": "test",
        "LOG_LEVEL": "INFO",
        "CORS_ALLOWED_ORIGINS": "http://localhost:5173",
        "SUPABASE_URL": "https://example.supabase.co",
        "SUPABASE_SECRET_KEY": "sb_secret_test_key",
        "SUPABASE_DB_URL": "postgresql+psycopg://postgres:secret@db.example.local:5432/postgres",
    }
    defaults.update(overrides)
    return Settings(_env_file=None, **defaults)  # type: ignore[arg-type]


def test_health_endpoint_and_security_headers() -> None:
    app = create_app(_make_settings())
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/health", headers={"X-Request-ID": "trace-abc-123"}
        )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "kathayantra-backend"
    assert body["environment"] == "test"
    assert "version" in body
    assert "timestamp" in body
    assert response.headers["X-Request-ID"] == "trace-abc-123"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"


def test_readiness_endpoint_returns_200_when_all_dependencies_ok() -> None:
    app = create_app(_make_settings())
    ok_db = DependencyStatus(
        status="ok", latency_ms=12.4, detail="Database connection verified."
    )
    ok_sb = DependencyStatus(
        status="ok", latency_ms=45.1, detail="Supabase connectivity verified."
    )

    with (
        patch("app.api.routes.health.check_database_health", return_value=ok_db),
        patch("app.api.routes.health.check_supabase_health", return_value=ok_sb),
        TestClient(app) as client,
    ):
        response = client.get("/api/v1/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"]["status"] == "ok"
    assert body["checks"]["supabase"]["status"] == "ok"


def test_readiness_endpoint_returns_503_when_db_not_configured() -> None:
    app = create_app(_make_settings(SUPABASE_DB_URL=None))
    missing_db = DependencyStatus(
        status="not_configured",
        latency_ms=None,
        detail="SUPABASE_DB_URL is not configured.",
    )
    ok_sb = DependencyStatus(
        status="ok", latency_ms=30.0, detail="Supabase connectivity verified."
    )

    with (
        patch("app.api.routes.health.check_database_health", return_value=missing_db),
        patch("app.api.routes.health.check_supabase_health", return_value=ok_sb),
        TestClient(app) as client,
    ):
        response = client.get("/api/v1/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"]["status"] == "not_configured"
    assert body["checks"]["supabase"]["status"] == "ok"


def test_cors_allows_configured_origin_and_blocks_unknown() -> None:
    app = create_app(_make_settings(CORS_ALLOWED_ORIGINS="http://localhost:5173"))
    with TestClient(app) as client:
        allowed = client.options(
            "/api/v1/health",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        blocked = client.options(
            "/api/v1/health",
            headers={
                "Origin": "https://evil.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert blocked.headers.get("access-control-allow-origin") is None


def test_standard_error_envelope_for_404_app_error_and_unhandled_exception() -> None:
    app = create_app(_make_settings())

    @app.get("/api/v1/_test/app-error")
    def trigger_app_error() -> None:
        raise AppError(
            status_code=409, code="conflict_test", message="Conflict detected."
        )

    @app.get("/api/v1/_test/boom")
    def trigger_boom() -> None:
        raise RuntimeError("internal secret details")

    @app.get("/api/v1/_test/validate/{item_id}")
    def trigger_validation(item_id: int) -> dict[str, int]:
        return {"item_id": item_id}

    with TestClient(app, raise_server_exceptions=False) as client:
        not_found = client.get("/api/v1/does-not-exist")
        app_err = client.get("/api/v1/_test/app-error")
        boom = client.get("/api/v1/_test/boom")
        invalid = client.get("/api/v1/_test/validate/not-an-int")

    assert not_found.status_code == 404
    assert not_found.json()["error"]["code"] == "not_found"

    assert app_err.status_code == 409
    assert app_err.json() == {
        "error": {
            "code": "conflict_test",
            "message": "Conflict detected.",
            "details": None,
        }
    }

    assert boom.status_code == 500
    assert boom.json() == {
        "error": {
            "code": "internal_server_error",
            "message": "An internal server error occurred.",
            "details": None,
        }
    }
    assert "internal secret details" not in boom.text

    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "validation_error"
    assert isinstance(invalid.json()["error"]["details"], list)
    assert "not-an-int" not in invalid.text


def test_max_body_size_middleware_rejects_oversized_payload_with_cors_header() -> None:
    app = create_app(_make_settings(max_request_body_bytes=1024))
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/health",
            content=b"x" * 2048,
            headers={"Origin": "http://localhost:5173"},
        )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"
    assert (
        response.headers.get("access-control-allow-origin") == "http://localhost:5173"
    )
