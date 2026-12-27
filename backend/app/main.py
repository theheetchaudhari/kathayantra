"""FastAPI application factory and HTTP middleware configuration."""

from __future__ import annotations

import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import error_response, register_exception_handlers
from app.core.logging import configure_logging, request_id_var
from app.db.session import dispose_engine

logger = logging.getLogger(__name__)

_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attach a safe request ID, security headers, and structured access logs."""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        incoming_id = request.headers.get("X-Request-ID", "")
        request_id = (
            incoming_id if _SAFE_REQUEST_ID_RE.match(incoming_id) else uuid.uuid4().hex
        )
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "no-referrer"
            return response
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.info(
                "HTTP request completed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )
            request_id_var.reset(token)


class MaxBodySizeMiddleware(BaseHTTPMiddleware):
    """Reject API requests whose declared Content-Length exceeds the configured limit."""

    def __init__(self, app: FastAPI, max_body_bytes: int) -> None:
        super().__init__(app)
        self._max_body_bytes = max_body_bytes

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                length = int(content_length)
            except ValueError:
                return error_response(
                    status_code=400,
                    code="bad_request",
                    message="Invalid Content-Length header.",
                )
            if length > self._max_body_bytes:
                return error_response(
                    status_code=413,
                    code="payload_too_large",
                    message="Request body exceeds the maximum allowed size.",
                )
        return await call_next(request)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the Kathayantra FastAPI application."""
    app_settings = settings or get_settings()
    secrets = tuple(app_settings.secret_values())
    configure_logging(level=app_settings.log_level, secrets=secrets)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        configure_logging(
            level=app_settings.log_level, secrets=tuple(app_settings.secret_values())
        )
        warnings = app_settings.validate_startup()
        logger.info(
            "Starting Kathayantra backend API",
            extra={"config": app_settings.safe_summary()},
        )
        for warning in warnings:
            logger.warning(warning)
        try:
            yield
        finally:
            dispose_engine()
            logger.info("Stopped Kathayantra backend API")

    app = FastAPI(
        title="Kathayantra API",
        version=app_settings.app_version,
        description="Backend API foundation for Kathayantra.",
        lifespan=lifespan,
    )

    if settings is not None:
        from app.api.dependencies import provide_settings

        app.dependency_overrides[provide_settings] = lambda: app_settings

    app.add_middleware(
        MaxBodySizeMiddleware, max_body_bytes=app_settings.max_request_body_bytes
    )

    origins = app_settings.cors_origins_list
    if origins:
        allow_credentials = "*" not in origins
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=allow_credentials,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
            expose_headers=["X-Request-ID"],
        )

    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)
    app.include_router(api_router)

    return app


app = create_app()
