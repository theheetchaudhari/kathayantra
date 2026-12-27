"""Supabase JWT authentication dependency for protected backend endpoints."""

from __future__ import annotations

import logging
import uuid
from typing import Annotated

import httpx
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from supabase import Client
from supabase_auth.errors import AuthApiError, AuthError, AuthRetryableError

from app.api.dependencies import provide_supabase_client
from app.core.errors import AppError

logger = logging.getLogger(__name__)

_bearer_scheme = HTTPBearer(auto_error=False)


class AuthenticatedUser(BaseModel):
    """Verified Supabase user identity extracted from a validated access token."""

    id: uuid.UUID
    email: str | None = None
    role: str | None = None


def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)
    ],
    supabase_client: Annotated[Client, Depends(provide_supabase_client)],
) -> AuthenticatedUser:
    """Validate the Bearer JWT against Supabase Auth and return the user identity."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        raise AppError(
            status_code=401,
            code="unauthorized",
            message="Missing or invalid Authorization Bearer token.",
        )

    token = credentials.credentials.strip()
    try:
        response = supabase_client.auth.get_user(jwt=token)
    except AuthRetryableError as exc:
        logger.warning(
            "Supabase Auth service temporarily unavailable",
            extra={"error_type": type(exc).__name__},
        )
        raise AppError(
            status_code=503,
            code="service_unavailable",
            message="Authentication service is temporarily unavailable.",
        ) from None
    except (AuthApiError, AuthError) as exc:
        logger.info(
            "Rejected invalid authentication token",
            extra={"error_type": type(exc).__name__},
        )
        raise AppError(
            status_code=401,
            code="unauthorized",
            message="Invalid or expired authentication token.",
        ) from None
    except (httpx.HTTPError, OSError) as exc:
        logger.warning(
            "Network error while validating authentication token",
            extra={"error_type": type(exc).__name__},
        )
        raise AppError(
            status_code=503,
            code="service_unavailable",
            message="Authentication service is temporarily unavailable.",
        ) from None

    if response is None or response.user is None:
        raise AppError(
            status_code=401,
            code="unauthorized",
            message="Invalid or expired authentication token.",
        )

    try:
        user_id = uuid.UUID(str(response.user.id))
    except ValueError:
        logger.warning("Supabase Auth returned a non-UUID user identifier.")
        raise AppError(
            status_code=401,
            code="unauthorized",
            message="Invalid authentication token payload.",
        ) from None

    return AuthenticatedUser(
        id=user_id,
        email=getattr(response.user, "email", None),
        role=getattr(response.user, "role", None),
    )
