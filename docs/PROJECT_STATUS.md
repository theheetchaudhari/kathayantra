# Project Status — Kathayantra

**Last Updated:** 2026-12-28
**Current Phase:** Frontend Experience & Product Presentation Milestone Complete (Phases 0–7 complete; ready for Phase 8)

## Status Summary

| Area | Status | Notes |
| --- | --- | --- |
| Repository structure | Completed | Root `AGENTS.md` (authoritative; duplicate `.agents/AGENTS.md` removed), `docs/`, `frontend/`, `backend/`, `supabase/`, `.env.example`, `.gitignore`, `README.md`. Empty `.agents/` directory remains. |
| Documentation & Architecture Review | Completed | All review findings resolved in `docs/`. `supabase/migrations/` established as sole migration source (no Alembic). |
| Frontend (`frontend/`) | Phase 7 Complete & E2E Verified | React 19 + Vite 8 + Tailwind CSS v4 (`@tailwindcss/vite`) + ESLint 10 + Vitest/RTL. Implemented Supabase Auth controlled demo access (operator-provisioned login/logout/session restoration/protected routes; signup/registration/password reset/multi-user onboarding deferred as future SaaS work), centralized Bearer API client with Zod v4 response validation, TanStack Query server state, Zustand workspace state, recordings library, direct-to-Storage upload (`XMLHttpRequest` progress + cancel + orphan cleanup), 5-stage processing timeline & retry UI, hierarchical Topic Tree + Knowledge Explorer, Unicode/Indic transcript viewer with selective active-segment highlighting and cross-page evidence pagination sync, and WaveSurfer.js v8 playback with evidence-to-audio sync and single auto-refresh on expired/failed URL. `npm run lint` clean (0 errors/warnings); `npm test`: `4` test files / `15 passed`; `npm run build` clean (`726ms`, 0 `.ts`/`.tsx` files). Full authenticated browser QA passed end-to-end on `http://localhost:5173`. |
| Backend (`backend/`) | Phase 7 Complete & Live Verified | Phases 4–6 plus 5 Phase 7 endpoints (`GET /audio-url`, `GET /status`, `POST /retry`, `GET /transcript`, `GET /knowledge`), `SupabaseStorageService.create_signed_download_url()`, `SIGNED_AUDIO_URL_EXPIRES_SECONDS`, transactional safe retry preserving completed stages and cached payloads, non-N+1 joined evidence resolution, and live PostgreSQL concurrency/tenant-isolation tests. `RUN_DB_INTEGRATION_TESTS=1 pytest -v --tb=short`: `135 passed, 1 warning in 27.31s` (including all 5 live PostgreSQL tests); `ruff check` & `ruff format --check` clean (56 files). Live Phase 7 Auth/Storage/DB E2E HTTP smoke test (with real `demo_recoording.mp3` direct PUT + Range GET) passed all 11 checks with full cleanup. |
| Supabase (`supabase/`) | Phase 2 Complete & Verified | CLI `3.8.0` linked to `kathayantra` (`xajiqyxkaidnoyzywqyl`, Postgres `17.12`, `ap-south-1`). `supabase/config.toml` created and valid. All 4 ordered migrations applied in `supabase/migrations/`: 9 tables, composite FKs, CHECKs, `updated_at` triggers, indexes, RLS + least-privilege grants, private `recordings` bucket (50 MiB, MP3/WAV/M4A MIME allowlist) & scoped `storage.objects` policies. Zero advisor warnings/errors, transactional RLS/storage/integrity suite passed (0 test rows remaining), live `service_role` & `anon` Data API checks passed. `SUPABASE_DB_URL` is configured in `backend/.env` using the Session pooler URI and live-verified via SQLAlchemy + `psycopg`. |
| Sarvam AI integration | `saaras:v4` & `sarvam-105b` Live Verified | Official model IDs (`saaras:v4`, `sarvam-105b`) and API contracts verified on `sarvamai 0.1.52` / Python `3.14.3` (Windows 11). Real `saaras:v4` Batch E2E succeeded (`40` persisted segments, cleanup; `hi-IN` at `0.996` confidence with an Odia-script segment observed; Marathi/Gujarati accuracy not claimed). Live `sarvam-105b` structured extraction (`2.267s`, `1249/629` tokens) and merge (`2.664s`, `1060/467` tokens) succeeded with `response_format=json_schema`, concrete JSON example, and compact `S0`/`E0` segment aliases (`fallback: False`, `0` dropped refs). |
| Design system | Warm Editorial Palette Implemented | Tailwind CSS v4 `@theme` tokens mapped to the supplied Coolors palette (Golden Sand `#E1CE7A`, Cream `#FBFFB9`, Apricot Cream `#FDD692`, Burnt Peach `#EC7357`, Mauve Bark `#754F44`) with WCAG AA-verified contrast, `Instrument Serif` + `Manrope` + `Noto Sans Devanagari` typography, actual `frontend/public/logo.png` integrated via `<BrandMark />`, and GSAP + `ScrollTrigger` motion in `src/lib/motion.js`. See `docs/DESIGN_SYSTEM.md`. |
| Frontend Experience & Public Demo | Complete & Verified | Separated public routes (`/`, `/demo`, `/demo/recordings/:demoId`, `/login`, `/signup` → `/login`) from protected app routes (`/recordings`, `/recordings/:recordingId`). Built editorial homepage (`HomePage`, `HeroPreview`, `PublicHeader`, `PublicFooter`) with interactive preview, transformation stage tabs, and ScrollTrigger reveal choreography. Built static, strictly isolated read-only demo (`src/data/demoRecordings.js` + locally synthesized 2:10 two-speaker WAV `public/demo/architecture-review-demo.wav` with frame-exact timestamps; zero RLS weakening, zero service-role keys, zero Sarvam calls). Refined authenticated UI styling and fixed minor QA notes (`AudioPlayer` spinner guard, `KnowledgePanel` counts without overview, `AppShell` sign-out error banner, `ProcessingTimeline` `next_retry_at` display). `npm run lint`: `0` errors/warnings; `npm test`: `5` files / `19 passed`; `npm run build`: `1.85s`; browser QA verified at `1440px`, `1280px`, `768px`, `390px`, `360px` with zero overflow or console errors. See `FRONTEND_EXPERIENCE_REPORT.md`. |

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

## Completed in Phase 5

1. Tightened `sarvamai>=0.1.52,<0.2.0` in `backend/pyproject.toml` and verified installed `sarvamai 0.1.52` SDK signatures/types (including identifying that `SpeechToTextJob.upload_files` hardcodes `Content-Type: audio/wav`).
2. Extended `app/core/config.py` with validated Sarvam Batch settings (`SARVAM_TRANSCRIPTION_MODEL`, `SARVAM_TRANSCRIPTION_MODE`, `SARVAM_LANGUAGE_CODE`, `SARVAM_TIMESTAMP_GRANULARITY`, `SARVAM_DIARIZATION_ENABLED`, `SARVAM_NUM_SPEAKERS`, poll/HTTP/upload/download timeouts, `WORKER_HEARTBEAT_INTERVAL_SECONDS`), rejecting deprecated `saaras:v3` and invalid `translate`+`word` combinations while keeping startup/health working without `SARVAM_API_KEY`.
3. Extended `app/core/logging.py` to redact `api-subscription-key`, `x-api-key`, and `sk_...` API key patterns.
4. Added `TranscriptSegment` ORM model in `app/db/models.py` mapped strictly to existing `public.transcript_segments` (no new migration required).
5. Added bounded streaming download `SupabaseStorageService.download_object_to_file()` in `app/services/storage.py` using short-lived signed download URLs (never logged), size enforcement, empty-object rejection, and error-path file cleanup.
6. Implemented `app/services/sarvam_transcription.py` with Saaras V4 Batch workflow (`create_job`, streaming MIME-accurate upload, `start`, cancellable/lease-checked polling, bounded UTF-8 JSON download), Hindi/Marathi/English/code-mixed Unicode preservation, `segment`/`word`/`diarized_transcript` parsing, strict timestamp validation, empty-transcript handling, malformed-response rejection, `Retry-After` parsing, and retryable vs permanent error classification.
7. Implemented `app/services/transcription.py` with single-transaction, lease-fenced `persist_transcription_result()` (atomic `DELETE`+`INSERT` segment replacement, `recordings` metadata/completion update, `processing_jobs.payload`/`model_name` update, `api_usage_logs` success entry, job completion) and best-effort error usage logging.
8. Added `renew_job_lease()`, `update_job_payload()`, `expected_attempt` fencing, and `retry_after_seconds` handling in `app/services/job_queue.py`; added `LeaseHeartbeat`, `JobContext`, `LeaseLostError`, and `TranscriptionJobHandler` (with `sarvam_job_id` resume/recovery and auto-cleaned temp dirs) wired into `app/worker/__main__.py`.
9. Added `tests/test_sarvam_transcription.py`, `tests/test_transcription_pipeline.py`, and extended `tests/test_integration_postgres.py`.
10. Verified results (2026-12-27):
    - `ruff check app tests`: `All checks passed!`.
    - `ruff format --check app tests`: `47 files already formatted`.
    - `pytest -v --tb=short` (final closure re-run): `79 passed, 2 skipped, 1 warning in 1.68s` (the `2 skipped` are opt-in `RUN_DB_INTEGRATION_TESTS=1` live PostgreSQL tests).
    - Real PostgreSQL verification history (`RUN_DB_INTEGRATION_TESTS=1 pytest -v --tb=short tests/test_integration_postgres.py` against Supabase PostgreSQL `17.12` Session pooler): Phase 4 `1 passed in 4.95s`; Phase 5 `2 passed in 6.58s` (zero residual test rows).
    - `python -m app.worker --once`: exited `0` cleanly (`outcome: "idle"`, real `TranscriptionJobHandler` wired without requiring `SARVAM_API_KEY` at startup).
    - **Real Sarvam Saaras V4 (`saaras:v4`) Batch E2E verification:** Succeeded end-to-end — successful private Supabase Storage upload, real Batch transcription, `40` persisted rows in `public.transcript_segments`, and successful cleanup.
    - **Language-detection observation:** Detected `hi-IN` at `0.996` confidence, with an Odia-script segment present in the output. Marathi and Gujarati transcription accuracy are **not** claimed or verified.

## Completed in Phase 6

1. Added SQLAlchemy 2.x ORM models (`Topic`, `KnowledgeItem`, `EvidenceLink`) in `app/db/models.py` aligned strictly to existing `supabase/migrations/` (zero new migrations; no Alembic).
2. Added validated `sarvam-105b` and chunking settings to `app/core/config.py`, `backend/.env.example`, and `tests/conftest.py`. Restricted `SarvamReasoningEffort` to `Literal["low", "medium", "high"]` after live API verification rejected `'none'`.
3. Implemented `app/services/chunking.py`: conservative UTF-8-aware token estimation across English and Indic scripts, contiguous segment-boundary chunking with overlap (every segment in `core_segment_ids` of exactly one chunk), payload round-trip serialization, and compact segment aliasing (`S0`, `S1`, ...) with deterministic UUID resolution.
4. Implemented `app/services/knowledge_prompts.py`: versioned prompts (`knowledge-extraction-v1`, `knowledge-merge-v1`), strict Pydantic output models, JSON Schema definitions, and concrete JSON examples in system prompts (required to prevent placeholder outputs when Sarvam structured output runs with `reasoning_tokens=0`).
5. Implemented `app/services/sarvam_knowledge.py`: `sarvamai` `client.chat.completions` wrapper for `sarvam-105b` with `json_schema` output (and `json_object` fallback if rejected), markdown-fence stripping, strict Pydantic validation, `Retry-After` propagation, error classification/secret redaction, truncation/refusal handling, and token usage extraction.
6. Implemented `app/services/knowledge.py`: deterministic evidence validation (canonical UUID check strictly against same-recording DB `transcript_segments`, dropping cross-recording/hallucinated refs and unsupported items, self-parent/cycle breaking, depth clamping, empty-leaf topic pruning, deduplication with evidence union, `NUMERIC(4,3)` confidence quantization), atomic lease-fenced `persist_validation_result()` (FK-safe delete/replace, level-by-level topic inserts, `recordings.overview` & `status='completed'`), and best-effort `record_llm_usage_log()`.
7. Added atomic `complete_job_and_enqueue_next()` in `app/services/job_queue.py`, updated `persist_transcription_result()` & `TranscriptionJobHandler` to chain non-empty transcripts directly to `chunking` (empty transcripts complete without LLM calls), caught `KnowledgeLeaseLostError` in `app/worker/runner.py`, implemented `ChunkingJobHandler`, `ExtractionJobHandler` (per-chunk payload caching for retry efficiency), `MergingJobHandler` (single-chunk passthrough + `E0`/`E1` aliasing for multi-chunk LLM merge), and `ValidationJobHandler` in `app/worker/knowledge_handlers.py`, and registered all 5 stages in `app/worker/__main__.py`.
8. Added `tests/test_chunking.py`, `tests/test_sarvam_knowledge.py`, `tests/test_knowledge_pipeline.py`, empty-transcript/chaining assertions in `tests/test_transcription_pipeline.py`, and `test_live_postgres_phase6_knowledge_pipeline_fks_and_rls_isolation` in `tests/test_integration_postgres.py`.
9. Verified results (2026-12-27):
   - `ruff check app tests`: `All checks passed!`.
   - `ruff format --check app tests`: `55 files already formatted`.
   - `pytest -v --tb=short`: `99 passed, 3 skipped, 1 warning in 4.23s`.
   - `RUN_DB_INTEGRATION_TESTS=1 pytest -v --tb=short tests/test_integration_postgres.py`: `3 passed in 18.40s` (verified full 4-stage worker chain, cross-tenant hallucination filtering, DB composite FK rejection, `authenticated` RLS isolation for User A vs User B, token usage logging, lease fencing, and zero residual test rows).
   - `python -m app.worker --once`: exit `0` (`outcome: "idle"`, all 5 stages wired).
   - **Live `sarvam-105b` verification:** Extraction (`2.267s`, `1249/629` tokens, `fallback: False`, 3 hierarchical topics, 3 grounded items: `decision`/`question`/`action_item`, 6 evidence links, 0 dropped refs) and Merge (`2.664s`, `1060/467` tokens, `fallback: False`, consolidated `t1`/`t1_1`/`t1_2`, 3 grounded items, 6 evidence links, 0 dropped refs) both passed end-to-end.

## Completed in Phase 7

1. **Backend Read, Audio URL, Status & Safe Retry APIs (zero new DB migrations):**
   - Added `signed_audio_url_expires_seconds` (`SIGNED_AUDIO_URL_EXPIRES_SECONDS`, default `300`, range `30–3600`) to `app/core/config.py`.
   - Added `SupabaseStorageService.create_signed_download_url(storage_path, expires_in_seconds=300)` (never logs signed URLs or tokens) and refactored `download_object_to_file()` to reuse it.
   - Added Pydantic response/request schemas (`AudioUrlResponse`, `StageStatusSummary`, `RecordingStatusResponse`, `RetryRecordingRequest`, `RetryRecordingResponse`, `TranscriptSegmentResponse`, `TranscriptListResponse`, `EvidenceReferenceResponse`, `KnowledgeItemResponse`, `TopicNodeResponse`, `KnowledgeCountsResponse`, `KnowledgeResponse`) in `app/schemas/recordings.py`.
   - Implemented service functions in `app/services/recordings.py` and routes in `app/api/routes/recordings.py` (all reusing `get_current_user` and returning `404 recording_not_found` for missing or non-owned IDs):
     - `GET /api/v1/recordings/{recording_id}/audio-url`
     - `GET /api/v1/recordings/{recording_id}/status`
     - `POST /api/v1/recordings/{recording_id}/retry` (transactional row locking, preserves completed earlier stages and cached `payload`/`idempotency_key`/`prompt_version`/`model_name`, resets failed job `attempts=0` so worker re-claims cleanly, returns `409` on invalid/running/completed states)
     - `GET /api/v1/recordings/{recording_id}/transcript` (`limit` 1–200, `offset` >= 0, `segment_index ASC`)
     - `GET /api/v1/recordings/{recording_id}/knowledge` (constant 4 DB queries, no N+1, same-recording join for evidence links, cycle-safe topic tree, deduplicated evidence)
   - Added `tests/test_phase7_apis.py` and `test_live_postgres_phase7_read_apis_retry_and_tenant_isolation` in `tests/test_integration_postgres.py`.
2. **Frontend Foundation, Auth, Library, Upload & Knowledge Explorer (`frontend/`):**
   - Installed Tailwind CSS v4 (`tailwindcss`, `@tailwindcss/vite`) and Vitest/React Testing Library/jsdom; added `VITE_API_BASE_URL` to `frontend/.env.example`.
   - Added `@theme` design tokens, Indic-friendly typography (`Inter`, `Noto Sans Devanagari`, `JetBrains Mono`), and custom scrollbars in `src/index.css`.
   - Implemented Zod v4 schemas (`src/lib/schemas.js`), centralized Bearer API client (`src/lib/apiClient.js`), recording API + `XMLHttpRequest` direct-upload client (`src/lib/recordingsApi.js`), upload/formatting helpers (`src/lib/format.js`), Zustand workspace store (`src/stores/workspaceStore.js`), Supabase `AuthContext` (`src/contexts/AuthContext.jsx`), and TanStack Query hooks (`src/hooks/useRecordings.js`).
   - Built UI primitives (`BrandMark`, `Button`, `Badge`, `Spinner`, `ConfirmDialog`, `ErrorBoundary`), `ProtectedRoute`, `AppShell` (with `Prototype Demo` indicator), `LoginPage` (controlled demo access for operator-provisioned Supabase Auth accounts; `SignupPage`, `/signup` route, and `AuthContext.signUp` removed for prototype scope), `RecordingsPage`, `NotFoundPage`, `UploadModal` (two-step direct upload, progress, cancel, completion retry/orphan discard), `ProcessingTimeline`, `AudioPlayer` (WaveSurfer.js v8 with destroy-on-unmount, accurate seeking, and single auto-refresh on load error), `TopicTree`, `KnowledgePanel`, `TranscriptViewer` (selective Zustand subscriptions for active-segment highlighting), and `RecordingWorkspacePage`.
   - Added automated frontend tests in `src/test/` (`format.test.js`, `apiClient.test.js`, `workspace.test.jsx`, `demoAccess.test.jsx`).
   - **Deferred to future SaaS work:** Self-service signup, registration, password reset, email verification, and full multi-user onboarding UI. Existing Supabase Auth, backend JWT validation, recording ownership checks, and RLS remain intact with zero database changes.
3. **Verified Results (2026-12-27):**
   - Backend Ruff: `ruff check app tests` (`All checks passed!`), `ruff format --check app tests` (`56 files already formatted`).
   - Backend full suite + live PostgreSQL integration tests: `RUN_DB_INTEGRATION_TESTS=1 pytest -v --tb=short` → **`135 passed, 1 warning in 27.31s`** (all 5 live PG tests passed, including concurrent 2-thread retry race and cross-tenant `404` isolation).
   - Live Supabase Auth + Private Storage + PostgreSQL HTTP E2E smoke test: **all 11 checks passed** (temp operator users, unauth `401` + CORS preflight for `http://localhost:5173`, `demo_recoording.mp3` `9.3 MB` direct `PUT` upload with `ACAO: *`, idempotent `complete-upload`, list/status, signed audio URL byte-accurate `206` Range fetch, failed-stage retry + `409` conflict guard, `50+5` Unicode Devanagari transcript pagination, nested knowledge + evidence resolution, 7-endpoint cross-tenant `404` isolation, owner `DELETE`, and zero residual DB rows/Storage objects/temp users).
   - Frontend: `npm run lint` (`0` errors, `0` warnings), `npm test` (`4` test files, `15` tests passed), `npm run build` (`vite build` succeeded in `726ms`, `0` `.ts`/`.tsx` files).
   - **Bug fixes applied in Phase 7 QA & finalization:**
     - Cleared cached `transcript` query entries when deleting a recording (`src/hooks/useRecordings.js`).
     - Added cross-page evidence-to-transcript pagination sync via `segmentIndex` on `pendingSeekRequest` using a Zustand subscription (`src/stores/workspaceStore.js`, `src/components/workspace/KnowledgePanel.jsx`, `src/pages/RecordingWorkspacePage.jsx`, asserted in `src/test/workspace.test.jsx`).
     - Fixed `AudioPlayer.jsx` cross-page evidence seek so the authoritative target `segmentId` is preserved across `seeking` events while a new page loads (and `findActiveSegmentId` no longer falsely highlights the last segment of page 1 when playback time is past page bounds), plus added a `reloadNonce` so manual `Reload audio` always retries `ws.load()` even when the signed URL string is unchanged (`src/components/workspace/AudioPlayer.jsx`, regression test in `src/test/workspace.test.jsx`).
     - Fixed `TranscriptViewer.jsx` to scroll the selected evidence segment into view even when audio auto-scroll is disabled (`src/components/workspace/TranscriptViewer.jsx`, regression test in `src/test/workspace.test.jsx`).
     - Refreshed recording metadata when polling detects a terminal `completed` or `failed` transition (`src/pages/RecordingWorkspacePage.jsx`).
     - Fixed `/login` header stacking so `<BrandMark />` and the `Prototype · Controlled Demo` badge stack vertically with centered `16px` spacing instead of sitting side-by-side (`src/pages/LoginPage.jsx`).
   - **Unauthenticated browser verification (`http://localhost:5173`):** Verified root `/` → `/login`, `/signup` → `/login`, `/recordings` → `/login`, absence of signup/password-reset UI, empty-submit `role="alert"` validation, zero console errors, and desktop/mobile layout alignment with zero horizontal overflow.
   - **Authenticated interactive browser QA (`http://localhost:5173`, Option 2 Zero-Sarvam-cost mode using `hello@testing.com`):**
     - **Login & session persistence:** Confirmed signed-in `/recordings` stayed authenticated across full page reload (`hello@testing.com` retained in header).
     - **Direct Supabase Storage upload:** Uploaded `demo_recoording.mp3` (`8.9 MB`, `audio/mpeg`) titled `Phase 7 QA हिंदी Demo` through `UploadModal` → `POST /recordings` (`201`), direct `PUT` to private Storage (`200`), `POST /complete-upload` (`200`), appeared in library as `Queued`.
     - **WaveSurfer.js audio playback:** Decoded real `9:41` waveform (also exercised automatic single retry on a transient `net::ERR_QUIC_PROTOCOL_ERROR`), tested Play/Pause, Rewind/Forward 5s, speed `1x` → `1.25x`, and Mute/Unmute toggle.
     - **Processing pipeline & failed-stage retry UI:** Seeded completed `transcription` + `chunking`, failed `extraction` (`3/3`), and 55 Unicode Devanagari/English segments; verified `Failed` (`2 of 5 · 40%`) banner and transcript preview, clicked `Retry extraction`, verified transition to `Queued` with earlier completed stages preserved and error/retry controls cleared (zero HTTP `>= 400` responses).
     - **Knowledge Explorer, topic hierarchy, filters & search:** Seeded `completed` state with 3 nested topics, 4 items (`fact`/`decision`/`question`/`action_item`), and 5 evidence links (no Sarvam API calls); verified `Pipeline` expand/collapse toggle, Devanagari overview & counts (`3 topics · 4 items · 5 evidence links`), topic tree `Collapse`/`Expand` and subtree filtering (`Job Queue & Retry` → 1 decision, `All topics` → 4 items including unassigned action item), type filter pills, and evidence-aware search (`SKIP LOCKED` matched both decision and evidence-linked question).
     - **Transcript pagination, Unicode & cross-page evidence timestamp sync:** Verified Devanagari/English segments on `Page 1 of 2 (1–50 of 55)`, clicked `8:40 · Speaker 1` on the `Question` item → WaveSurfer jumped to `8:42 / 9:41`, Transcript auto-switched to `Page 2 of 2 (51–55 of 55)`, Segment 52 became active (`data-active="true"`, `activeCount: 1`) and scrolled into view; manually paginated back to Page 1 and clicked `0:10` → jumped player to `0:10 / 9:41`.
     - **UI delete, logout & protected routes:** Deleted `Phase 7 QA हिंदी Demo` via `ConfirmDialog` (`204`, persisted across `Refresh` with `No recordings yet`), clicked `Sign out` → redirected to `/login`, verified direct navigation to `/recordings`, `/recordings/<id>`, and `/signup` all redirect to `/login` with zero signup/password-reset controls.
     - **Zero console errors; cleanup verified:** DB counts confirmed `recordings=0, jobs=0, segments=0, topics=0, items=0, evidence=0`, Storage prefix under `hello@testing.com` is empty (`[]`), and only `hello@testing.com` remains in Supabase Auth.

## Completed in Frontend Experience & Product Presentation Milestone (2026-12-28)

1. **Design System & Brand Asset:** Unified `frontend/src/index.css`, `frontend/index.html`, and UI primitives around the supplied Coolors palette (`#E1CE7A`, `#FBFFB9`, `#FDD692`, `#EC7357`, `#754F44`), warm archival neutrals (`#FFFDF6`, `#FAF4E4`, `#241B18`, `#766D66`), `Instrument Serif` + `Manrope` + `Noto Sans Devanagari` typography, and the actual `frontend/public/logo.png` via `<BrandMark />` (zero redraw/recolor).
2. **Public Homepage (`/`):** Built `HomePage.jsx`, `HeroPreview.jsx`, `PublicHeader.jsx`, and `PublicFooter.jsx` with editorial hero typography, interactive sample preview card, 5-stage Audio → Transcript → Topics → Knowledge → Evidence explorer, GSAP + `ScrollTrigger` choreography (`src/lib/motion.js` with `gsap.context()` cleanup and `prefers-reduced-motion` support), 4-step How It Works, Mauve Bark demo banner, 4 real use cases (zero fake testimonials/metrics), closing CTA, and footer.
3. **Preloaded Read-Only Demo (`/demo`, `/demo/recordings/:demoId`):** Added `frontend/public/demo/architecture-review-demo.wav` (2:10 two-speaker synthesized WAV with frame-exact timestamps) and isolated `src/data/demoRecordings.js` (zero RLS changes, zero service-role exposure, zero Sarvam calls). Reuses real `AudioPlayer`, `KnowledgePanel`, `TopicTree`, and `TranscriptViewer` (with optional `searchable` client-side filtering enabled for demo).
4. **Authenticated UI Polish & Fixes:** Preserved all Supabase Auth/API/RLS behavior and `demoAccess.test.jsx` contracts while updating styling across `LoginPage`, `AppShell`, `RecordingsPage`, `RecordingWorkspacePage`, `ProcessingTimeline`, `UploadModal`, `ConfirmDialog`, `ErrorBoundary`, and `NotFoundPage`. Fixed: `AudioPlayer` spinner during background refetch when already decoded, `KnowledgePanel` hiding counts without `overview`, `AppShell` sign-out error handling, `ProcessingTimeline` displaying `next_retry_at`, plus 4 visual QA fixes (`768px` header nav breakpoint, `360px` hero right-edge overflow, dangling mobile middots, and `2:10` duration consistency).
5. **Skill Availability Note:** The requested *Impeccable* skill by `pbakaus` was not found installed in local skill directories or the Agent Marketplace; design, critique, responsive audit, motion, and polish were executed directly against `docs/Kathayantra_Frontend_Design_Brief.md`.
6. **Verified Results:** `npm run lint` (`0` errors, `0` warnings), `npm test` (`5` files, `19 passed`), `npm run build` (`vite build` in `1.85s`, `0` `.ts`/`.tsx` files), and full browser QA + targeted polish re-verification across `1440px`, `1280px`, `768px`, `390px`, and `360px`. Full details in `FRONTEND_EXPERIENCE_REPORT.md`.

## Blockers / Pending Decisions

- **No Phase 7 blockers remaining.** Controlled demo-access, live API/Storage/DB E2E, and authenticated browser QA (Option 2 Zero-Sarvam-cost mode) all passed with full cleanup.
- **Minor non-blocking visual polish notes observed during QA:** (1) On `Retry extraction`, the progress bar and `Extraction` card border briefly animate from red to indigo mid-transition (`transition-all duration-300`); (2) clicking `Refresh` spins the Play button briefly while `audioUrlQuery.isFetching` is true even when audio is already decoded.
- **Optional environment hygiene:** Consider adding `VITE_API_BASE_URL=http://localhost:8000` explicitly to `frontend/.env.local` (currently relies on the `http://localhost:8000` default in `apiClient.js`), and access the frontend via `http://localhost:5173` (not `127.0.0.1:5173`) to match backend `CORS_ALLOWED_ORIGINS`.
- **User approval / final brand assets** (optional swap of provisional Tailwind `@theme` tokens and `<BrandMark />` in `docs/DESIGN_SYSTEM.md`).
- **Full audio-to-knowledge E2E on a 5-minute recording** (live worker + Sarvam `saaras:v4` + `sarvam-105b`) and multi-chunk real-recording quality tuning remain recommended before scaling to the 30-minute cap.
- **Recommended hardening:** Add explicit `?sslmode=require` to `SUPABASE_DB_URL` in `backend/.env` (TLS is currently negotiated by default and verified active) and percent-encode special characters (e.g., `/`, `@`) directly in the `.env` URI.
- **Language/script review follow-up:** Real E2E detected `hi-IN` (`0.996` confidence) with an Odia-script segment; evaluate whether explicit `SARVAM_LANGUAGE_CODE` hints or script handling are needed before claiming regional-language accuracy (Marathi/Gujarati remain unverified).
- **Exact search indexing strategy** (`tsvector` + GIN vs. `pgvector`) remains open.
