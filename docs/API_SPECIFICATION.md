# API Specification — Kathayantra

**Status:** Partially Implemented (`GET /api/v1/health`, `GET /api/v1/ready`, and Phase 4 `/api/v1/recordings` + `complete-upload` endpoints implemented & verified; Phase 5 worker processes queued `transcription` jobs via Sarvam Saaras V4 Batch API; audio playback URL, status/retry, transcript, knowledge, QA, and export HTTP endpoints remain pending)
**Base URL:** `/api/v1`
**Authentication:** Supabase JWT (`Authorization: Bearer <token>`) on all protected endpoints (health/readiness endpoints require no auth).

## 1. Security & Authorization Rules

- Every authenticated endpoint validates the Supabase JWT and extracts `current_user.id`.
- Every recording-scoped endpoint verifies ownership (`recording.user_id == current_user.id`) before reading, signing URLs, mutating state, or queuing jobs.
- Service-role credentials (`SUPABASE_SERVICE_ROLE_KEY`) remain strictly on the backend/worker and are never returned to clients.

## 2. Standard Conventions

- **Error Envelope:**
  ```json
  {
    "error": {
      "code": "string_error_code",
      "message": "Human-readable description",
      "details": null
    }
  }
  ```
- **Pagination:** List endpoints (`GET /recordings`, `GET /recordings/{recording_id}/transcript`, `GET /recordings/{recording_id}/qa`) accept `limit` (default `50`, max `200`) and `offset` (default `0`), returning `items`, `total`, `limit`, and `offset`.

## 3. Health & Readiness (Implemented)

- `GET /api/v1/health` — Liveness probe (no auth required). Always returns `200 OK` while the FastAPI process is running:
  ```json
  {
    "status": "ok",
    "service": "kathayantra-backend",
    "environment": "development",
    "version": "0.1.0",
    "timestamp": "2026-12-26T12:57:01.443272+00:00"
  }
  ```
- `GET /api/v1/ready` — Readiness probe (no auth required). Checks PostgreSQL (`database`) and backend Supabase Storage/service connectivity (`supabase`). Returns `200 OK` when all required checks are `"ok"`, or `503 Service Unavailable` with `"status": "not_ready"` when any check is `"not_configured"` or `"unavailable"`. Never exposes URLs, hostnames, keys, or raw exception text (example from live verification on `2026-12-27`):
  ```json
  {
    "status": "ready",
    "service": "kathayantra-backend",
    "timestamp": "2026-12-27T05:51:08.848018+00:00",
    "checks": {
      "database": {
        "status": "ok",
        "latency_ms": 1664.22,
        "detail": "Database connection verified."
      },
      "supabase": {
        "status": "ok",
        "latency_ms": 1353.03,
        "detail": "Supabase connectivity verified."
      }
    }
  }
  ```

All responses include `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: no-referrer`.

## 4. Recordings & Upload Handshake (Phase 4 Implemented)

All `/api/v1/recordings` endpoints require `Authorization: Bearer <supabase-jwt>`. Missing, malformed, or invalid tokens return `401 unauthorized`; upstream Auth outages return `503 service_unavailable`. Missing **and** non-owned recording IDs consistently return `404 recording_not_found` to avoid cross-tenant UUID enumeration.

### Implemented Endpoints

1. **`POST /api/v1/recordings`** (`201 Created`)
   - **Request:**
     ```json
     {
       "title": "System Design Lecture",
       "original_filename": "lecture 1.mp3",
       "mime_type": "audio/mpeg",
       "file_size_bytes": 1048576
     }
     ```
   - **Validation:** Non-empty trimmed strings, allowlisted audio MIME type (`audio/mpeg`, `audio/mp3`, `audio/wav`, `audio/x-wav`, `audio/wave`, `audio/mp4`, `audio/x-m4a`, `audio/m4a`, `audio/aac`), extension matches MIME format family (`.mp3`, `.wav`, `.m4a`), `0 < file_size_bytes <= MAX_UPLOAD_SIZE_MB * 1024 * 1024` (default 50 MiB). Filenames are strictly sanitized (path traversal, control chars, and unsafe symbols removed).
   - **Behavior:** Inserts `recordings` row with `status = 'uploading'` and server-controlled `storage_path = '{user_id}/{recording_id}/{sanitized_filename}'`, then issues a short-lived signed upload URL (`upsert` disabled so original audio remains immutable). If Storage URL generation fails, performs a compensating delete on the newly inserted `recordings` row.
   - **Response:** `{ "recording": { ... }, "upload": { "bucket": "recordings", "path": "...", "upload_url": "...", "token": "...", "method": "PUT", "content_type": "audio/mpeg", "max_file_size_bytes": 52428800 } }`. (Note: Supabase Storage controls signed upload URL expiry server-side, default 2 hours.)
2. **Client Direct Upload:** Frontend uploads binary audio directly to private Supabase Storage using `upload.upload_url` (or `supabase.storage.from(bucket).uploadToSignedUrl(path, token, file)`). Audio bytes never proxy through FastAPI.
3. **`POST /api/v1/recordings/{recording_id}/complete-upload`** (`200 OK`)
   - **3-Phase Safe Flow (no DB row lock held across Storage HTTP I/O):**
     1. Read recording (ownership check); if already `queued`, `processing`, or `completed`, return existing recording + `transcription` job with `already_completed: true`. If `failed`, return `409 invalid_state_transition`.
     2. Call private Storage `info()` for `recording.storage_path`. Missing object returns `404 storage_object_not_found`; zero/missing size returns `400 invalid_audio_file`; oversized returns `400 file_too_large`; disallowed content type returns `400 unsupported_audio_format`; cross-family MIME mismatch returns `400 mime_type_mismatch`. Invalid uploads leave `recording.status = 'uploading'`.
     3. Inside a locked transaction (`FOR UPDATE`), re-check status, transition `recordings.status = 'queued'`, update `file_size_bytes` to the authoritative Storage size, and idempotently enqueue `processing_jobs` (`stage = 'transcription'`, `idempotency_key = '{recording_id}:transcription:1'`).
   - **Response:** `{ "recording": { ... }, "job": { "id": "...", "recording_id": "...", "stage": "transcription", "status": "pending", "attempts": 0, "max_attempts": 3, ... }, "already_completed": false }`.
4. **`GET /api/v1/recordings`** (`200 OK`) — Paginated list (`limit` default `50`, `1–200`; `offset` default `0`, `>= 0`) ordered `created_at DESC, id DESC`, returning `{ "items": [...], "total": ..., "limit": ..., "offset": ... }`.
5. **`GET /api/v1/recordings/{recording_id}`** (`200 OK`) — Retrieve owned recording metadata, `overview`, and status.
6. **`DELETE /api/v1/recordings/{recording_id}`** (`204 No Content`) — Delete owned DB row (cascading to child tables) and attempt best-effort removal from private Storage. If Storage removal fails after DB commit, logs an orphaned `storage_path` warning for cleanup rather than failing the committed delete.

### Planned (Not Yet Implemented)
- `GET /recordings/{recording_id}/audio-url` — Verify ownership and return a short-lived signed download URL for private playback.

## 5. Processing

- `GET /recordings/{recording_id}/status` — Return recording status and per-stage `processing_jobs` progress (`transcription`, `chunking`, `extraction`, `merging`, `validation`).
- `POST /recordings/{recording_id}/retry` — Retry a `'failed'` stage without re-running completed earlier stages.

## 6. Transcript & Knowledge

- `GET /recordings/{recording_id}/transcript` — Return ordered `transcript_segments` with `start_ms`, `end_ms`, `speaker_label`, and `text`.
- `GET /recordings/{recording_id}/knowledge` — Return `overview`, hierarchical `topics` (parent-child), `knowledge_items`, and resolved `evidence_links` with authoritative timestamps/speakers.

## 7. Question Answering

- `POST /recordings/{recording_id}/ask` — Ask a question grounded in transcript evidence. Returns answer, validated `transcript_segment_id` citations (persisted in `qa_message_evidence`), resolved timestamps, or an explicit `insufficient_evidence: true` response.
- `GET /recordings/{recording_id}/qa` — List QA history with resolved evidence citations for the recording.

## 8. Exports

- `GET /recordings/{recording_id}/export?format=markdown|json` — Generate structured knowledge notes on the fly from `overview`, `topics`, `knowledge_items`, and `evidence_links`.

## 9. Unresolved Decisions

- Exact Pydantic field schemas for request/response bodies.
- Whether PDF export is required for MVP or deferred post-MVP.
