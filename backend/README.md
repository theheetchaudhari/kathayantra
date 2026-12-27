# Kathayantra Backend

FastAPI REST API and PostgreSQL-backed background worker for Kathayantra.

## Tech Stack

- **API:** FastAPI, Uvicorn, Pydantic v2, Pydantic Settings
- **Database:** Supabase PostgreSQL via SQLAlchemy 2.x + `psycopg[binary]`
- **Storage & Auth:** Supabase Python SDK (backend-only `SUPABASE_SECRET_KEY`)
- **Transcription:** Official `sarvamai` Python SDK (`>=0.1.52,<0.2.0`), Saaras V4 (`saaras:v4`) Batch API
- **Migrations:** `supabase/migrations/` is the sole migration source (no Alembic)
- **Queue:** PostgreSQL `public.processing_jobs` with `FOR UPDATE SKIP LOCKED` and lease heartbeats (no Redis/Celery)
- **Quality:** Pytest, Ruff

## Environment Configuration

Copy `backend/.env.example` to `backend/.env` and configure:

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `ENVIRONMENT` | No | `development` | `development`, `staging`, `production`, or `test` |
| `LOG_LEVEL` | No | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `CORS_ALLOWED_ORIGINS` | No | `http://localhost:5173` | Comma-separated origins (wildcard rejected in production) |
| `SUPABASE_URL` | Yes | — | Supabase project URL |
| `SUPABASE_SECRET_KEY` | Yes | — | Backend-only Supabase secret/service-role key |
| `SUPABASE_DB_URL` | Yes | — | Session pooler URI formatted as `postgresql+psycopg://...` |
| `SARVAM_API_KEY` | For transcription | — | Sarvam AI credential (missing key does not break health/startup; transcription jobs fail cleanly) |
| `SARVAM_TRANSCRIPTION_MODEL` | No | `saaras:v4` | Sarvam STT model (`saaras:v3` rejected) |
| `SARVAM_TRANSCRIPTION_MODE` | No | `transcribe` | `transcribe`, `translate`, `verbatim`, `translit`, or `codemix` |
| `SARVAM_LANGUAGE_CODE` | No | Auto-detect | Optional BCP-47 language code (blank/`auto`/`unknown` triggers auto-detection) |
| `SARVAM_TIMESTAMP_GRANULARITY` | No | `segment` | `segment` or `word` (`word` rejected when mode is `translate`) |
| `SARVAM_DIARIZATION_ENABLED` | No | `false` | Enables speaker diarization (`with_diarization`) |
| `SARVAM_NUM_SPEAKERS` | No | — | Optional speaker count hint (`1–20`) when diarization is enabled |
| `SARVAM_POLL_INTERVAL_SECONDS` | No | `5.0` | Delay between Sarvam Batch status polls |
| `SARVAM_POLL_TIMEOUT_SECONDS` | No | `900.0` | Max time to wait for a batch job before retryable timeout |
| `SARVAM_HTTP_TIMEOUT_SECONDS` | No | `60.0` | Sarvam API control-plane HTTP timeout |
| `SARVAM_UPLOAD_TIMEOUT_SECONDS` | No | `300.0` | Streaming audio upload timeout to Sarvam signed URL |
| `SARVAM_DOWNLOAD_TIMEOUT_SECONDS` | No | `120.0` | Transcript JSON download timeout from Sarvam signed URL |
| `SARVAM_STORAGE_DOWNLOAD_TIMEOUT_SECONDS` | No | `120.0` | Streaming audio download timeout from private Supabase Storage |
| `STORAGE_BUCKET_RECORDINGS` | No | `recordings` | Private Supabase Storage bucket name |
| `MAX_UPLOAD_SIZE_MB` | No | `50` | Maximum allowed audio upload size (MiB) |
| `WORKER_ID` | No | `<hostname>-<pid>` | Worker lease identifier |
| `WORKER_POLL_INTERVAL_SECONDS` | No | `2.0` | Idle poll delay |
| `WORKER_LEASE_TIMEOUT_SECONDS` | No | `600` | Lease expiration threshold for abandoned jobs |
| `WORKER_HEARTBEAT_INTERVAL_SECONDS` | No | `30.0` | Background lease renewal interval (auto-capped at `lease_timeout / 3`) |
| `WORKER_MAX_ATTEMPTS` | No | `3` | Maximum attempts per job before terminal failure |
| `WORKER_RETRY_BASE_DELAY_SECONDS` | No | `30` | Base exponential backoff delay |
| `WORKER_RETRY_MAX_DELAY_SECONDS` | No | `900` | Cap on exponential backoff delay |

## Local Startup

From `backend/`:

```powershell
# Activate virtual environment (Windows PowerShell)
.\.venv\Scripts\Activate.ps1

# Install dependencies (includes psycopg[binary], sarvamai, and dev tools)
pip install -e ".[dev]"

# Start FastAPI server
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Start background worker (separate terminal)
python -m app.worker

# Optional: run a single recovery + claim/execute pass and exit
python -m app.worker --once
```

## Implemented Endpoints

- `GET /api/v1/health` — liveness probe (no auth)
- `GET /api/v1/ready` — readiness probe (no auth)
- `POST /api/v1/recordings` — create recording metadata (`uploading`) and issue short-lived signed upload URL
- `GET /api/v1/recordings` — paginated list of authenticated user's recordings
- `GET /api/v1/recordings/{recording_id}` — retrieve owned recording
- `DELETE /api/v1/recordings/{recording_id}` — delete owned recording and clean up private Storage object
- `POST /api/v1/recordings/{recording_id}/complete-upload` — verify Storage object metadata and atomically enqueue `transcription` job

All `/api/v1/recordings` endpoints require `Authorization: Bearer <supabase-jwt>`.

## Phase 5 Transcription Worker Behavior

- `app/worker/transcription_handler.py` replaces the Phase 4 placeholder with real Sarvam Saaras V4 Batch transcription (`app/services/sarvam_transcription.py`).
- Streams audio from private Supabase Storage (`SupabaseStorageService.download_object_to_file`) into an auto-cleaned temporary directory (removed on success, failure, cancellation, and exceptions).
- Uploads to Sarvam using the recording's real MIME `Content-Type` (working around `sarvamai 0.1.52`'s hardcoded `audio/wav` in `SpeechToTextJob.upload_files`).
- Persists `sarvam_job_id` and state transitions immediately in `processing_jobs.payload` so retries/crash recovery resume without submitting duplicate paid jobs.
- Runs a `LeaseHeartbeat` daemon thread during job execution using short-lived dedicated DB sessions and enforces `(status='running', locked_by, attempts)` fencing on every lease renewal, payload update, completion, failure, and atomic transcript persistence transaction (`app/services/transcription.py`).
- Classifies transient (`429` with `Retry-After`, `5xx`, network timeouts, poll timeout) vs permanent (`401`/`403`, `402`, invalid audio/format, malformed provider response, missing `SARVAM_API_KEY`) failures.
- **Verification:** Phase 5 is complete and verified via unit tests (`79 passed, 2 skipped`), live Supabase PostgreSQL integration tests (Phase 5 history: `2 passed in 6.58s`), and real Sarvam Saaras V4 Batch E2E transcription (successful private Storage upload, `40` persisted `transcript_segments` rows, and successful cleanup). Language-detection observation: detected `hi-IN` at `0.996` confidence, with an Odia-script segment observed (Marathi/Gujarati accuracy is not claimed).

## Testing & Linting

```powershell
pytest -v --tb=short
ruff check app tests
ruff format --check app tests
```

Opt-in live PostgreSQL queue, lease-fencing, and transcript persistence tests (creates and deletes temporary synthetic users inside `auth.users`):

```powershell
$env:RUN_DB_INTEGRATION_TESTS = "1"
pytest -v tests/test_integration_postgres.py
```

## Notes

- Do not add `alembic`, Redis, Celery, or Kafka.
- Do not commit credentials, signed URLs, or `backend/.env`.
