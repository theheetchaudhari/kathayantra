"""Recording management and two-step audio upload endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query, Response, status
from sqlalchemy.orm import Session
from supabase import Client

from app.api.auth import AuthenticatedUser, get_current_user
from app.api.dependencies import (
    provide_db_session,
    provide_settings,
    provide_supabase_client,
)
from app.core.config import Settings
from app.schemas.recordings import (
    AudioUrlResponse,
    CompleteUploadResponse,
    CreateRecordingRequest,
    CreateRecordingResponse,
    KnowledgeResponse,
    RecordingListResponse,
    RecordingResponse,
    RecordingStatusResponse,
    RetryRecordingRequest,
    RetryRecordingResponse,
    TranscriptListResponse,
)
from app.services import recordings as recording_service
from app.services.storage import SupabaseStorageService

router = APIRouter(prefix="/recordings", tags=["recordings"])


def _build_storage_service(
    supabase_client: Annotated[Client, Depends(provide_supabase_client)],
    settings: Annotated[Settings, Depends(provide_settings)],
) -> SupabaseStorageService:
    return SupabaseStorageService(
        supabase_client, bucket_name=settings.storage_bucket_recordings
    )


@router.post(
    "",
    response_model=CreateRecordingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create recording metadata and issue a signed upload URL",
)
def create_recording_endpoint(
    payload: CreateRecordingRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(provide_db_session)],
    storage_service: Annotated[SupabaseStorageService, Depends(_build_storage_service)],
    settings: Annotated[Settings, Depends(provide_settings)],
) -> CreateRecordingResponse:
    return recording_service.create_recording(
        session,
        user_id=current_user.id,
        payload=payload,
        storage_service=storage_service,
        settings=settings,
    )


@router.get(
    "",
    response_model=RecordingListResponse,
    summary="List authenticated user's recordings",
)
def list_recordings_endpoint(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(provide_db_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RecordingListResponse:
    return recording_service.list_recordings(
        session,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{recording_id}",
    response_model=RecordingResponse,
    summary="Retrieve a recording owned by the authenticated user",
)
def get_recording_endpoint(
    recording_id: uuid.UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(provide_db_session)],
) -> RecordingResponse:
    return recording_service.get_recording(
        session,
        recording_id=recording_id,
        user_id=current_user.id,
    )


@router.delete(
    "/{recording_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a recording and remove its audio object from private Storage",
)
def delete_recording_endpoint(
    recording_id: uuid.UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(provide_db_session)],
    storage_service: Annotated[SupabaseStorageService, Depends(_build_storage_service)],
) -> Response:
    recording_service.delete_recording(
        session,
        recording_id=recording_id,
        user_id=current_user.id,
        storage_service=storage_service,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{recording_id}/complete-upload",
    response_model=CompleteUploadResponse,
    summary="Verify direct Storage upload and enqueue asynchronous processing",
)
def complete_upload_endpoint(
    recording_id: uuid.UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(provide_db_session)],
    storage_service: Annotated[SupabaseStorageService, Depends(_build_storage_service)],
    settings: Annotated[Settings, Depends(provide_settings)],
) -> CompleteUploadResponse:
    return recording_service.complete_upload(
        session,
        recording_id=recording_id,
        user_id=current_user.id,
        storage_service=storage_service,
        settings=settings,
    )


@router.get(
    "/{recording_id}/audio-url",
    response_model=AudioUrlResponse,
    summary="Issue a short-lived signed download URL for private audio playback",
)
def get_audio_url_endpoint(
    recording_id: uuid.UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(provide_db_session)],
    storage_service: Annotated[SupabaseStorageService, Depends(_build_storage_service)],
    settings: Annotated[Settings, Depends(provide_settings)],
) -> AudioUrlResponse:
    return recording_service.get_recording_audio_url(
        session,
        recording_id=recording_id,
        user_id=current_user.id,
        storage_service=storage_service,
        settings=settings,
    )


@router.get(
    "/{recording_id}/status",
    response_model=RecordingStatusResponse,
    summary="Retrieve recording processing status and per-stage job progress",
)
def get_recording_status_endpoint(
    recording_id: uuid.UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(provide_db_session)],
) -> RecordingStatusResponse:
    return recording_service.get_recording_status(
        session,
        recording_id=recording_id,
        user_id=current_user.id,
    )


@router.post(
    "/{recording_id}/retry",
    response_model=RetryRecordingResponse,
    summary="Safely retry a failed processing stage without resetting completed stages",
)
def retry_recording_endpoint(
    recording_id: uuid.UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(provide_db_session)],
    payload: Annotated[RetryRecordingRequest | None, Body()] = None,
) -> RetryRecordingResponse:
    return recording_service.retry_recording(
        session,
        recording_id=recording_id,
        user_id=current_user.id,
        requested_stage=payload.stage if payload is not None else None,
    )


@router.get(
    "/{recording_id}/transcript",
    response_model=TranscriptListResponse,
    summary="Retrieve paginated authoritative transcript segments for a recording",
)
def get_recording_transcript_endpoint(
    recording_id: uuid.UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(provide_db_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TranscriptListResponse:
    return recording_service.get_recording_transcript(
        session,
        recording_id=recording_id,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{recording_id}/knowledge",
    response_model=KnowledgeResponse,
    summary="Retrieve recording overview, hierarchical topics, items, and resolved evidence",
)
def get_recording_knowledge_endpoint(
    recording_id: uuid.UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[Session, Depends(provide_db_session)],
) -> KnowledgeResponse:
    return recording_service.get_recording_knowledge(
        session,
        recording_id=recording_id,
        user_id=current_user.id,
    )
