# Kathayantra Backend

FastAPI REST API and PostgreSQL-backed background worker for Kathayantra.

## Tech Stack

- **API:** FastAPI, Uvicorn, Pydantic v2, Pydantic Settings
- **Database:** Supabase PostgreSQL via SQLAlchemy 2.x + `psycopg[binary]`
- **Storage & Auth:** Supabase Python SDK (backend-only `SUPABASE_SECRET_KEY`)
- **Migrations:** `supabase/migrations/` is the sole migration source (no Alembic)
- **Queue:** PostgreSQL `public.processing_jobs` with `FOR UPDATE SKIP LOCKED` (no Redis/Celery)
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
| `SARVAM_API_KEY` | No (Phase 5+) | — | Sarvam AI credential (unused in Phase 4) |
| `STORAGE_BUCKET_RECORDINGS` | No | `recordings` | Private Supabase Storage bucket name |
| `MAX_UPLOAD_SIZE_MB` | No | `50` | Maximum allowed audio upload size (MiB) |
| `WORKER_ID` | No | `<hostname>-<pid>` | Worker lease identifier |
| `WORKER_POLL_INTERVAL_SECONDS` | No | `2.0` | Idle poll delay |
| `WORKER_LEASE_TIMEOUT_SECONDS` | No | `600` | Lease expiration threshold for abandoned jobs |
| `WORKER_MAX_ATTEMPTS` | No | `3` | Maximum attempts per job before terminal failure |
| `WORKER_RETRY_BASE_DELAY_SECONDS` | No | `30` | Base exponential backoff delay |
| `WORKER_RETRY_MAX_DELAY_SECONDS` | No | `900` | Cap on exponential backoff delay |

## Local Startup

From `backend/`:

```powershell
# Activate virtual environment (Windows PowerShell)
.\.venv\Scripts\Activate.ps1

# Install dependencies (includes psycopg[binary] and dev tools)
pip install -e ".[dev]"

# Start FastAPI server
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Start background worker (separate terminal)
python -m app.worker

# Optional: run a single recovery + claim/execute pass and exit
python -m app.worker --once
```

## Implemented Endpoints (Phase 4)

- `GET /api/v1/health` — liveness probe (no auth)
- `GET /api/v1/ready` — readiness probe (no auth)
- `POST /api/v1/recordings` — create recording metadata (`uploading`) and issue short-lived signed upload URL
- `GET /api/v1/recordings` — paginated list of authenticated user's recordings
- `GET /api/v1/recordings/{recording_id}` — retrieve owned recording
- `DELETE /api/v1/recordings/{recording_id}` — delete owned recording and clean up private Storage object
- `POST /api/v1/recordings/{recording_id}/complete-upload` — verify Storage object metadata and atomically enqueue `transcription` job

All `/api/v1/recordings` endpoints require `Authorization: Bearer <supabase-jwt>`.

## Testing & Linting

```powershell
pytest -v
ruff check app tests
ruff format --check app tests
```

Opt-in live PostgreSQL queue concurrency test (creates and deletes a temporary synthetic user inside `auth.users`):

```powershell
$env:RUN_DB_INTEGRATION_TESTS = "1"
pytest -v tests/test_integration_postgres.py
```

## Notes

- Phase 4 uses a **placeholder** `transcription` handler in `app/worker/handlers.py` that demonstrates job claiming, execution, completion, retries, and lease recovery without calling Sarvam AI or fabricating transcript/knowledge records.
- Do not add `alembic`, Redis, Celery, or Kafka.
