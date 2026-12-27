"""Tests for SupabaseStorageService wrapper and metadata normalization."""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock

import pytest
from storage3.exceptions import StorageApiError

from app.core.errors import AppError
from app.services.storage import SupabaseStorageService


def _make_path() -> str:
    return f"{uuid.uuid4()}/{uuid.uuid4()}/sample.mp3"


def test_create_signed_upload_url_without_upsert() -> None:
    path = _make_path()
    bucket = MagicMock()
    bucket.create_signed_upload_url.return_value = {
        "signed_url": f"https://example.supabase.co/storage/v1/object/upload/sign/recordings/{path}?token=tok123",
        "signedUrl": f"https://example.supabase.co/storage/v1/object/upload/sign/recordings/{path}?token=tok123",
        "token": "tok123",
        "path": path,
    }
    client = MagicMock()
    client.storage.from_.return_value = bucket

    service = SupabaseStorageService(client, bucket_name="recordings")
    result = service.create_signed_upload_url(path)

    bucket.create_signed_upload_url.assert_called_once_with(path)
    assert result.token == "tok123"
    assert result.path == path
    assert "tok123" in result.upload_url


def test_create_signed_upload_url_handles_incomplete_payload_and_errors() -> None:
    path = _make_path()
    bucket = MagicMock()
    bucket.create_signed_upload_url.return_value = {"path": path}
    client = MagicMock()
    client.storage.from_.return_value = bucket
    service = SupabaseStorageService(client)

    with pytest.raises(AppError) as exc_info:
        service.create_signed_upload_url(path)
    assert exc_info.value.status_code == 502

    bucket.create_signed_upload_url.side_effect = StorageApiError(
        "secret upstream error", "InternalError", 500
    )
    with pytest.raises(AppError) as exc_info:
        service.create_signed_upload_url(path)
    assert exc_info.value.status_code == 503
    assert "secret upstream error" not in exc_info.value.message


def test_get_object_info_normalizes_nested_metadata_and_handles_404() -> None:
    path = _make_path()
    bucket = MagicMock()
    bucket.info.return_value = {
        "name": "sample.mp3",
        "metadata": {"size": 4096, "mimetype": "audio/mpeg"},
    }
    client = MagicMock()
    client.storage.from_.return_value = bucket
    service = SupabaseStorageService(client)

    info = service.get_object_info(path)
    assert info is not None
    assert info.size_bytes == 4096
    assert info.content_type == "audio/mpeg"
    assert info.raw_name == "sample.mp3"

    bucket.info.return_value = {
        "size": "8192",
        "contentType": "Audio/X-WAV; charset=binary",
    }
    info2 = service.get_object_info(path)
    assert info2 is not None
    assert info2.size_bytes == 8192
    assert info2.content_type == "audio/x-wav"

    bucket.info.side_effect = StorageApiError("Object not found", "not_found", 404)
    assert service.get_object_info(path) is None

    bucket.info.side_effect = StorageApiError("Permission denied", "Unauthorized", 403)
    with pytest.raises(AppError) as exc_info:
        service.get_object_info(path)
    assert exc_info.value.status_code == 503


def test_remove_object_returns_bool_and_handles_404() -> None:
    path = _make_path()
    bucket = MagicMock()
    bucket.remove.return_value = [{"name": path}]
    client = MagicMock()
    client.storage.from_.return_value = bucket
    service = SupabaseStorageService(client)

    assert service.remove_object(path) is True
    bucket.remove.assert_called_once_with([path])

    bucket.remove.side_effect = StorageApiError("Not found", "not_found", 404)
    assert service.remove_object(path) is False
