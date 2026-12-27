# API Specification — Kathayantra

**Status:** Partially Implemented (`GET /api/v1/health` and `GET /api/v1/ready` implemented & verified; all other endpoints proposed/pending)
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

## 4. Recordings & Upload Handshake

### Two-Step Direct Upload Flow
1. `POST /recordings`
   - **Purpose:** Create a recording record and return a short-lived signed upload URL for private Supabase Storage.
   - **Request:** `title`, `original_filename`, `mime_type`, `file_size_bytes`.
   - **Validation:** Allowlist `mime_type` / extension (`MP3`, `WAV`, `M4A`), enforce max upload size (`MAX_UPLOAD_SIZE_MB`, default 50 MB).
   - **Behavior:** Inserts `recordings` row with `status = 'uploading'` and `storage_path = '{user_id}/{recording_id}/{sanitized_filename}'`, generates signed upload URL via Supabase Storage admin/service client, and returns `recording` + `upload_url`.
2. **Client Direct Upload:** Frontend uploads the audio file directly to private Supabase Storage using `upload_url`.
3. `POST /recordings/{recording_id}/complete-upload`
   - **Purpose:** Verify the uploaded object and enqueue asynchronous processing.
   - **Checks:**
     - **Ownership:** Verify `recording.user_id == current_user.id`.
     - **Idempotency:** If `recording.status` is already `'queued'`, `'processing'`, or `'completed'`, return the current recording/job state (`200 OK`) without creating duplicate jobs.
     - **Object Existence:** Verify the object at `recording.storage_path` exists in the private `recordings` Storage bucket and passes basic size/type checks. If missing, return `400`/`404` and keep `status = 'uploading'`.
   - **Behavior:** Updates `recordings.status = 'queued'` and inserts the initial `transcription` job into `processing_jobs` with `idempotency_key = '{recording_id}:transcription:1'`.
   - **Abandoned Uploads:** Recordings remaining in `'uploading'` past a cleanup TTL never enter the job queue and may be cleaned up safely.

### Other Recording Endpoints
- `GET /recordings` — List authenticated user's recordings (paginated).
- `GET /recordings/{recording_id}` — Fetch recording metadata, `overview`, and processing status.
- `DELETE /recordings/{recording_id}` — Verify ownership, delete DB record (cascading to child tables via `ON DELETE CASCADE`), and remove the Storage object from the private `recordings` bucket.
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
