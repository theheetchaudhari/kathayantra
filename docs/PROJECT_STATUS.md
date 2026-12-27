# Project Status — Kathayantra

**Last Updated:** 2026-12-27
**Current Phase:** Phase 4 — Recording Management & Processing Queue (Complete & Verified; ready for Phase 5 approval)

## Status Summary

| Area | Status | Notes |
| --- | --- | --- |
| Repository structure | Completed | Root `AGENTS.md` (authoritative; duplicate `.agents/AGENTS.md` removed), `docs/`, `frontend/`, `backend/`, `supabase/`, `.env.example`, `.gitignore`, `README.md`. Empty `.agents/` directory remains. |
| Documentation & Architecture Review | Completed | All review findings resolved in `docs/`. `supabase/migrations/` established as sole migration source (no Alembic). |
| Frontend (`frontend/`) | Foundation Verified | React 19 + Vite 8 + ESLint 10 with core deps installed; `src/lib/supabase.js` initialized & live-verified (Auth health HTTP 200, `getSession()` OK). `npm run lint` and `npm run build` pass. **Missing:** Tailwind CSS v4 (deferred to Phase 2). |
| Backend (`backend/`) | Phase 4 Complete & Verified | Phase 3 foundation plus Phase 4 ORM models (`recordings`, `processing_jobs`, `api_usage_logs`), Supabase JWT auth (`app/api/auth.py`), lifecycle/sanitization guards (`app/core/lifecycle.py`), private Storage wrapper (`app/services/storage.py`), recording CRUD & 3-phase `complete-upload` handshake (`app/services/recordings.py`, `app/api/routes/recordings.py`), PostgreSQL `FOR UPDATE SKIP LOCKED` queue (`app/services/job_queue.py`), and background worker (`python -m app.worker`, placeholder `transcription` handler only). `pytest`: `57 passed, 1 skipped` (default suite); opt-in live PostgreSQL queue concurrency test: `1 passed`; `python -m app.worker --once`: exit `0` (`idle`, clean pool disposal); `ruff check` & `ruff format --check` clean. |
| Supabase (`supabase/`) | Phase 2 Complete & Verified | CLI `3.8.0` linked to `kathayantra` (`xajiqyxkaidnoyzywqyl`, Postgres `17.12`, `ap-south-1`). `supabase/config.toml` created and valid. All 4 ordered migrations applied in `supabase/migrations/`: 9 tables, composite FKs, CHECKs, `updated_at` triggers, indexes, RLS + least-privilege grants, private `recordings` bucket (50 MiB, MP3/WAV/M4A MIME allowlist) & scoped `storage.objects` policies. Zero advisor warnings/errors, transactional RLS/storage/integrity suite passed (0 test rows remaining), live `service_role` & `anon` Data API checks passed. `SUPABASE_DB_URL` is configured in `backend/.env` using the Session pooler URI and live-verified via SQLAlchemy + `psycopg`. |
| Sarvam AI integration | Docs Verified / Import Verified / Live Test Pending | Official model IDs (`saaras:v4`, `sarvam-105b`) and API contracts verified. `sarvamai 0.1.52` installed and imports cleanly on Python `3.14.3` (`SarvamAI` verified). `SARVAM_API_KEY` in `backend/.env` is empty; live API test pending. |
| Design system | Pending | Awaiting logo, color palette, typography, and visual references from user before Phase 2. |

## Completed in Phase 0

1. Inspected repository scaffold, `frontend/package.json`, `.env.example`, and all docs.
2. Verified `AGENTS.md` and `.agents/AGENTS.md` were identical and removed the duplicate `.agents/AGENTS.md`.
3. Applied all architectural review decisions across `AGENTS.md`, `README.md`, and `docs/`:
   - `supabase/migrations/` as single migration source (removed Alembic).
   - Two-step signed-URL audio upload flow (`POST /recordings` → direct upload → `complete-upload`).
   - Relational `qa_message_evidence`, `api_usage_logs`, `recordings.overview`, composite FKs, and `CHECK` constraints.
   - PostgreSQL job queue reliability (`attempts`, `locked_at`, `locked_by`, `next_retry_at`, `idempotency_key`, `FOR UPDATE SKIP LOCKED`, lease recovery).
   - Security model (RLS, private Storage bucket policies, backend-only `SUPABASE_SERVICE_ROLE_KEY`).
4. Verified Sarvam `saaras:v4` Batch API and `sarvam-105b` contracts against official Sarvam documentation.

## Completed in Phase 2

1. Initialized and converted `supabase/config.toml` (validated with `supabase config validate`, `major_version = 17`, `project_id = "kathayantra"`).
2. Created and applied 4 ordered SQL migrations in `supabase/migrations/` (`20261226113800`–`20261226113803`):
   - `20261226113800_create_core_schema.sql`: `public.set_updated_at()` trigger function, 9 tables (`recordings`, `processing_jobs`, `transcript_segments`, `topics`, `knowledge_items`, `evidence_links`, `qa_messages`, `qa_message_evidence`, `api_usage_logs`), composite FKs (including `ON DELETE SET NULL (topic_id)` on `knowledge_items` and `(recording_id, user_id)` on `qa_messages`), `UNIQUE` constraints, and `CHECK` constraints (including `{user_id}/{recording_id}/{filename}` `storage_path` format check).
   - `20261226113801_create_indexes.sql`: query, RLS, non-partial FK, partial worker-queue, and partial unique evidence indexes.
   - `20261226113802_configure_rls_and_grants.sql`: RLS enabled on all 9 tables, explicit least-privilege grants (zero `anon` access; `api_usage_logs` restricted to `service_role`; `qa_messages` client inserts limited to `role = 'user'`), and scoped `TO authenticated` / `(SELECT auth.uid())` policies.
   - `20261226113803_configure_storage_bucket_and_policies.sql`: private `recordings` bucket (`public = false`, 50 MiB limit, MP3/WAV/M4A MIME allowlist) and scoped `SELECT`/`INSERT`/`DELETE` `storage.objects` policies verifying path depth and ownership in `public.recordings` (no authenticated `UPDATE`).
3. Verified remote state:
   - `supabase migration list --remote`: all 4 local/remote migrations match.
   - `supabase db advisors --remote --type all --level warn`: 0 warnings, 0 errors (only expected INFO items: `rls_enabled_no_policy` on service-role-only `api_usage_logs` and `unused_index` on empty tables).
   - Unindexed FK audit: 0 unindexed foreign keys in `public`.
   - `pg_class.relacl` audit: exact least-privilege grants verified for `anon`, `authenticated`, and `service_role`.
   - Transactional SQL verification suite (`BEGIN ... ROLLBACK`): passed all constraint, trigger, idempotency, composite FK, topic `SET NULL`, cascade delete, cross-user RLS, `anon` denial, `qa_messages` anti-spoofing, and `storage.objects` policy checks; 0 test rows left in remote database.
   - Live Data API / Storage verification: `service_role` reads all 9 tables and private `recordings` bucket (`public=False`, `52428800`); `anon` receives HTTP `401` on all tested REST endpoints and HTTP `400` on private bucket metadata.

## Completed in Phase 3

1. Installed `psycopg[binary] 3.3.11` (`cp314-cp314-win_amd64` wheel + `tzdata 2026.6`) into existing `backend/.venv/` and added `psycopg[binary]>=3.3.11` to `backend/pyproject.toml`.
2. Implemented backend foundation under `backend/app/`:
   - `app/core/config.py`: Pydantic Settings (`ENVIRONMENT`, `LOG_LEVEL`, `CORS_ALLOWED_ORIGINS`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SUPABASE_DB_URL`, `SARVAM_API_KEY`), `SecretStr` wrapping, CORS wildcard guard for production, URL normalization/validation, and non-sensitive `safe_summary()`.
   - `app/core/logging.py`: structured JSON formatter with `request_id` context and regex/value secret redaction.
   - `app/core/errors.py`: `AppError` and centralized FastAPI/Starlette/validation/unexpected exception handlers returning the standard `{ "error": { "code", "message", "details" } }` envelope.
   - `app/db/session.py`: SQLAlchemy 2.x engine/session factory (`psycopg`, `pool_pre_ping=True`, `hide_parameters=True`), `get_db()`, `dispose_engine()`, and `check_database_health()`.
   - `app/services/supabase_client.py`: upgraded existing cached backend-only client to use `Settings`, explicit client timeouts, and `check_supabase_health()`.
   - `app/schemas/common.py`, `app/schemas/health.py`: Pydantic response/error schemas.
   - `app/api/dependencies.py`, `app/api/router.py`, `app/api/routes/health.py`: `/api/v1` router with `GET /api/v1/health` (liveness) and `GET /api/v1/ready` (readiness).
   - `app/main.py`: `create_app()` factory, lifespan lifecycle, `CORSMiddleware`, `MaxBodySizeMiddleware` (1 MiB), `RequestContextMiddleware` (`X-Request-ID`, security headers, structured access logging).
3. Aligned `backend/.env.example` and root `.env.example` on `ENVIRONMENT`, `LOG_LEVEL`, and `CORS_ALLOWED_ORIGINS`.
4. Added 31 unit/integration tests across `backend/tests/` (`test_config.py`, `test_logging.py`, `test_database.py`, `test_supabase_client.py`, `test_app_and_health.py`).
5. Finalization fixes (2026-12-27):
   - Replaced `urllib.parse.urlparse()` with SQLAlchemy's `make_url()` in `app/core/config.py` (`_parse_db_url`) so Session pooler URIs with special password characters (e.g., `/`, `:`) validate accurately, normalize to `postgresql+psycopg://` with proper percent-encoding (no double-encoding, query params preserved), and populate `secret_values()` with raw URL, normalized URL, decoded password, and percent-encoded password.
   - Added `hide_input_in_errors=True` to `Settings.model_config` so Pydantic v2 validation errors never echo raw credential inputs.
   - Hardened the PostgreSQL URI regex in `app/core/logging.py` so passwords containing `@` or `/` are fully redacted (including multiple URIs on one line).
   - Added 3 regression tests covering special-character DB URL encoding, secret-free validation errors, and multi-URI/special-char log redaction.
6. Verified results (2026-12-27):
   - `pytest -v`: `31 passed, 1 warning in 0.60s` (Starlette deprecation notice on `httpx` vs `httpx2` inside `TestClient`).
   - `ruff check app tests`: `All checks passed!`.
   - `ruff format --check app tests`: `25 files already formatted`.
   - Live SQLAlchemy + `psycopg` check against Supabase Session pooler (`*.pooler.supabase.com:5432`, PostgreSQL `17.12`, database `postgres`): `SELECT 1` returned `1`, TLS active (`pgconn.ssl_in_use = True`), pool checked out `1` during query / checked in `1` after close, `dispose_engine()` cleared cache to `0`, and `secret_values()` contained decoded, percent-encoded, and normalized DB credentials.
   - Live uvicorn probe: `GET /api/v1/health` returned `200 OK` (with `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`); `GET /api/v1/ready` returned `200 OK` (`status: "ready"`, `database: "ok"`, `latency_ms: 1664.22`, `supabase: "ok"`, `latency_ms: 1353.03`); `GET /api/v1/nonexistent` returned `404` standard error envelope; 7 structured JSON log lines with all 3 correlated `request_id` values; zero secrets or DB hostnames leaked in HTTP responses or logs.

## Completed in Phase 4

1. Added SQLAlchemy 2.x ORM mappings (`app/db/models.py`) for `public.recordings`, `public.processing_jobs`, and `public.api_usage_logs` aligned strictly to existing `supabase/migrations/` (zero new migrations required; no Alembic).
2. Added domain state machine, audio MIME/extension allowlists, filename sanitization, and server-controlled path validation (`app/core/lifecycle.py`).
3. Added Supabase JWT authentication dependency (`app/api/auth.py`) using `supabase.auth.get_user(jwt=...)` with clean `401` and `503` handling.
4. Added backend-only private Storage wrapper (`app/services/storage.py`) issuing signed upload URLs without `upsert`, normalizing object metadata, and handling removal/404s safely.
5. Implemented recording management APIs and lock-free 3-phase upload handshake (`app/schemas/recordings.py`, `app/services/recordings.py`, `app/api/routes/recordings.py`): `POST/GET/DELETE /api/v1/recordings`, `GET /api/v1/recordings/{recording_id}`, `POST /api/v1/recordings/{recording_id}/complete-upload`.
6. Implemented PostgreSQL processing queue (`app/services/job_queue.py`): idempotent `enqueue_job` (`ON CONFLICT DO NOTHING`), atomic `claim_next_job` (`FOR UPDATE SKIP LOCKED`), bounded exponential backoff, `recover_expired_leases`, and lease-fenced `complete_job` / `fail_job`.
7. Implemented separate background worker (`app/worker/handlers.py`, `app/worker/runner.py`, `app/worker/__main__.py`) with Phase 4 placeholder `transcription` handler, per-job exception isolation, graceful SIGINT/SIGTERM shutdown, and `--once` mode.
8. Added `backend/README.md`, updated `backend/.env.example`, and updated architecture/API/plan/decision docs.
9. Verified results (2026-12-27):
   - `ruff check app tests`: `All checks passed!`.
   - `ruff format --check app tests`: `42 files already formatted`.
   - `pytest -v`: `57 passed, 1 skipped, 1 warning in 4.39s`.
   - `RUN_DB_INTEGRATION_TESTS=1 pytest -v tests/test_integration_postgres.py` (against Supabase PostgreSQL Session pooler): `1 passed in 4.95s` (verified idempotency, concurrent 2-worker `FOR UPDATE SKIP LOCKED` claims, lease fencing, expired lease recovery, retry backoff gating, terminal failure, and zero residual test rows).
   - `python -m app.worker --once`: exited `0` with structured JSON logs (`outcome: "idle"`, clean engine pool disposal).

## Blockers / Pending Decisions

- **User approval** to begin Phase 5 (Transcription Pipeline with Sarvam `saaras:v4`).
- **Recommended hardening:** Add explicit `?sslmode=require` to `SUPABASE_DB_URL` in `backend/.env` (TLS is currently negotiated by default and verified active) and percent-encode special characters (e.g., `/`, `@`) directly in the `.env` URI.
- **Sarvam `SARVAM_API_KEY`** in `backend/.env` for live API smoke tests (Phase 5/6).
- **User-provided brand/design inputs** for `docs/DESIGN_SYSTEM.md` (before Phase 7 UI work).
- **Exact search indexing strategy** (`tsvector` + GIN vs. `pgvector`) remains open.
