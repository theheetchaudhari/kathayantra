# Architecture — Kathayantra

**Status:** Approved; Phase 2 Database, RLS & Storage schema applied to Supabase Cloud (`xajiqyxkaidnoyzywqyl`). Phases 3–7 (Backend Foundation, Recording Management & Queue, Sarvam Saaras V4 Transcription Pipeline, Sarvam 105B Knowledge Extraction & Validation Pipeline, Phase 7 Read/Retry APIs, and React Frontend Workspace with WaveSurfer Audio Sync) plus the Frontend Experience & Product Presentation milestone (public editorial homepage, read-only preloaded demo, warm editorial design system, and GSAP motion) are implemented and verified. Phases 8–9 remain pending.

## 1. Architectural Style

Kathayantra uses a **modular monolithic architecture** with a separate frontend, FastAPI backend, and dedicated Python background worker process.

```text
[React + Vite Frontend]
        │
        ├── 1. Auth (JWT) & Direct Upload via Signed URL ──► [Supabase Auth / Private Storage]
        │
        └── 2. REST API (JWT) ──► [FastAPI Backend]
                                      │
                                      ▼
                            [Supabase PostgreSQL]
                              (Data + Job Queue)
                                      ▲
                                      │
                              [Python Worker]
                                      │
                                      ├──► [Sarvam Saaras V4 Batch API]
                                      └──► [Sarvam 105B LLM API]
```

## 2. Core Architectural Principles

1. Modular monolithic backend with clear separation between routes, services, repositories, and processing logic.
2. Separate frontend (`frontend/`) and backend (`backend/`).
3. FastAPI for backend REST APIs.
4. Separate Python worker process for asynchronous audio processing.
5. PostgreSQL-backed job queue (`processing_jobs`) initially — no Redis, Celery, or external queue infrastructure in MVP.
6. `supabase/migrations/` is the **single authoritative source** for database schema migrations, constraints, RLS policies, and Storage policies (no Alembic).
7. Original audio files stored in **private** Supabase Storage (`recordings` bucket) under `{user_id}/{recording_id}/{filename}`.
8. Original transcript is the immutable source of truth.
9. Timestamps and speaker references are preserved throughout processing.
10. Structured JSON outputs for AI-generated knowledge, validated deterministically on the backend.
11. Stage-based retries to avoid repeating successful expensive AI calls.
12. All API credentials (`SARVAM_API_KEY`, `SUPABASE_SERVICE_ROLE_KEY`) stay strictly on the backend and worker.
13. Row Level Security (RLS) enforced on all user-owned data and child tables.

## 3. Approved Audio Upload Flow

Audio uploads use a two-step direct-to-Storage handshake so large audio files never proxy through FastAPI:

1. **Initiate (`POST /api/v1/recordings`):** Frontend sends recording metadata (`title`, `original_filename`, `mime_type`, `file_size_bytes`). FastAPI verifies the user's Supabase JWT, validates the file type/size limits, inserts a `recordings` row with `status = 'uploading'`, and generates a short-lived signed upload URL for private Supabase Storage at `{user_id}/{recording_id}/{filename}`.
2. **Direct Upload:** Frontend uploads the binary audio file directly to private Supabase Storage using the signed upload URL.
3. **Complete (`POST /api/v1/recordings/{recording_id}/complete-upload`):** Frontend notifies FastAPI that upload finished. FastAPI verifies recording ownership (`recording.user_id == current_user.id`), confirms the object exists in private Supabase Storage, validates file metadata, transitions `recordings.status` to `'queued'`, and enqueues the initial `transcription` job in `processing_jobs` (idempotently).

Abandoned uploads (recordings left in `'uploading'` past a cleanup TTL) do not trigger processing and can be pruned without affecting valid jobs.

## 4. Security Architecture

- **Authentication & Ownership:** Users authenticate via Supabase Auth. Every `recordings` row is owned by `user_id` (`auth.uid()`).
- **Prototype Controlled Demo Access (Phase 7 Scope Adjustment):** For controlled public demonstrations, the frontend exposes only a Supabase Auth email/password demo sign-in screen (`/login`) for operator-provisioned accounts—with no hardcoded credentials, no auto-login, and no shared unrestricted account intended for private user recordings. All backend JWT checks, recording ownership checks, and RLS policies remain unchanged. Self-service signup, registration, password reset, email verification, and full multi-user onboarding UI are **deferred as future SaaS work**, while `AuthContext`, `ProtectedRoute`, and backend auth remain ready for additive expansion later. Operators should keep public signup disabled in the Supabase Auth dashboard during controlled demos.
- **Backend Authorization:** FastAPI validates the Supabase JWT on every protected endpoint and explicitly checks `recording.user_id == current_user.id` before returning data, issuing signed URLs, or enqueuing jobs.
- **Row Level Security (RLS):** Enabled on all 9 tables in `public` (`recordings`, `processing_jobs`, `transcript_segments`, `topics`, `knowledge_items`, `evidence_links`, `qa_messages`, `qa_message_evidence`, `api_usage_logs`), with explicit least-privilege `GRANT`/`REVOKE` (zero `anon` access; `api_usage_logs` restricted to `service_role` only).
- **Private Storage:** The `recordings` Storage bucket is private (`public = false`, 50 MiB limit, MP3/WAV/M4A MIME allowlist). Playback uses short-lived signed download URLs generated by FastAPI after ownership verification; `storage.objects` policies (`SELECT`, `INSERT`, `DELETE`) restrict authenticated access to exact `{user_id}/{recording_id}/{filename}` paths matching a `public.recordings` row owned by `(SELECT auth.uid())`, with no authenticated `UPDATE` policy.
- **Secret/Service-Role Key Restrictions:** `SUPABASE_SECRET_KEY` (referred to as `SUPABASE_SERVICE_ROLE_KEY` in legacy docs) is restricted exclusively to the backend and worker environments (never in `frontend/` or `VITE_*` variables) and is used only for worker DB writes and Storage object verification/signing/cleanup. Frontend uses `VITE_SUPABASE_PUBLISHABLE_KEY`.

## 5. Implemented Backend Foundation Structure (`backend/app/`)

- `app/main.py`: `create_app()` FastAPI factory, startup/shutdown lifespan (config validation, safe summary logging, SQLAlchemy engine disposal), `CORSMiddleware` (explicit origin list; wildcard rejected in production), `MaxBodySizeMiddleware` (1 MiB default API limit), `RequestContextMiddleware` (`X-Request-ID`, security headers, structured access logging).
- `app/core/config.py`: Pydantic Settings (`ENVIRONMENT`, `LOG_LEVEL`, `CORS_ALLOWED_ORIGINS`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SUPABASE_DB_URL`, `SARVAM_API_KEY`), `SecretStr` wrapping, `hide_input_in_errors=True`, safe startup summary, URL/CORS validators, and SQLAlchemy `make_url()`-based PostgreSQL URL validation/normalization/secret extraction.
- `app/core/logging.py`: Single-line structured JSON formatter with `request_id` context and regex/value secret redaction (including PostgreSQL URIs with special password characters).
- `app/core/errors.py`: `AppError` and centralized handlers producing the standard `{ "error": { "code", "message", "details" } }` envelope without leaking internal details.
- `app/db/session.py`: SQLAlchemy 2.x engine (`psycopg` driver, `pool_pre_ping=True`, `hide_parameters=True`, configurable pooling/timeouts), `get_db()` session dependency, `dispose_engine()`, and `check_database_health()`. Schema migrations remain exclusively in `supabase/migrations/`.
- `app/services/supabase_client.py`: Cached backend-only Supabase client backed by `Settings` with explicit timeouts and `check_supabase_health()`.
- `app/schemas/`: Pydantic models for error envelopes (`common.py`) and health/readiness (`health.py`).
- `app/api/`: `/api/v1` router (`router.py`), shared dependencies (`dependencies.py`), Supabase JWT auth (`auth.py`), `routes/health.py` (`GET /api/v1/health`, `GET /api/v1/ready`), and `routes/recordings.py` (`POST/GET/DELETE /api/v1/recordings`, `POST /api/v1/recordings/{recording_id}/complete-upload`, `GET /audio-url`, `GET /status`, `POST /retry`, `GET /transcript`, `GET /knowledge`).
- `app/db/models.py`: SQLAlchemy 2.x ORM mappings for `public.recordings`, `public.processing_jobs`, `public.transcript_segments`, `public.topics`, `public.knowledge_items`, `public.evidence_links`, and `public.api_usage_logs` (aligned to `supabase/migrations/`; never calls `create_all()`).
- `app/core/lifecycle.py`: State transition matrices (`recordings`, `processing_jobs`), MIME/extension allowlists, filename sanitization, server-controlled `{user_id}/{recording_id}/{filename}` path validation, and error message sanitization.
- `app/services/storage.py`: `SupabaseStorageService` wrapper for private bucket signed upload URLs (no upsert), short-lived signed download URLs (`create_signed_download_url`, never logged), object metadata normalization, removal, and bounded streaming downloads (`download_object_to_file`).
- `app/services/job_queue.py`: PostgreSQL-backed queue service using `FOR UPDATE SKIP LOCKED`, `INSERT ... ON CONFLICT DO NOTHING` idempotency, exponential backoff with `Retry-After` support, lease renewal (`renew_job_lease`), payload patching (`update_job_payload`), atomic stage chaining (`complete_job_and_enqueue_next`), `(status, locked_by, attempts)` fencing, and expired lease recovery.
- `app/services/sarvam_transcription.py`: Official `sarvamai` SDK wrapper for Saaras V4 (`saaras:v4`) Batch API (`create_job` → streaming `upload` with real MIME type → `start` → cancellable/lease-checked `poll` → bounded JSON download → deterministic timestamp/Unicode/diarization parsing and error classification).
- `app/services/transcription.py`: Atomic, lease-fenced `persist_transcription_result` (replaces `transcript_segments`, updates `recordings.detected_language`/`duration_seconds`/`status`, stores metadata in `processing_jobs.payload`/`model_name`, logs `api_usage_logs`, atomically enqueues `chunking` for non-empty transcripts, and marks job completed in one DB transaction) plus best-effort error usage logging.
- `app/services/chunking.py`: Conservative UTF-8-aware token estimation across English and Indic scripts, contiguous segment-boundary chunking with overlap, payload serialization, and compact segment aliasing (`S0`/`S1`) with deterministic UUID resolution.
- `app/services/knowledge_prompts.py`: Versioned prompts (`knowledge-extraction-v1`, `knowledge-merge-v1`), strict Pydantic models, JSON Schema definitions, and concrete JSON output examples for Sarvam 105B.
- `app/services/sarvam_knowledge.py`: Official `sarvamai` SDK wrapper for `sarvam-105b` Chat Completions (`json_schema` structured outputs with `json_object` fallback, fence stripping, Pydantic validation, error classification, `Retry-After` handling, and token usage tracking).
- `app/services/knowledge.py`: Deterministic evidence validation (same-recording UUID checks, cross-tenant ref rejection, unsupported item pruning, cycle breaking, depth clamping, empty-leaf topic pruning, dedup with evidence union, `NUMERIC(4,3)` confidence quantization), atomic lease-fenced `persist_validation_result`, and `record_llm_usage_log`.
- `app/services/recordings.py`: Recording CRUD, compensating cleanup on signed-URL failure, best-effort Storage cleanup on delete, and lock-free 3-phase `complete-upload` handshake.
- `app/worker/`: Dedicated background worker (`python -m app.worker`, optional `--once`) with `handlers.py` (`JobContext`, `LeaseLostError`, `JobHandlerError`), `transcription_handler.py` (Phase 5 Sarvam Batch handler with temp-dir cleanup and `sarvam_job_id` resume/recovery), `knowledge_handlers.py` (Phase 6 `chunking`, `extraction`, `merging`, `validation` handlers with per-chunk caching and single-chunk merge passthrough), `runner.py` (`LeaseHeartbeat` daemon thread, per-job isolation, graceful shutdown), and `__main__.py` (all 5 stages registered).

## 6. Implemented Frontend Architecture (`frontend/src/`)

- **Design System & Styling:** Tailwind CSS v4 (`@tailwindcss/vite`) with unified warm editorial tokens in `src/index.css` (supplied Coolors palette: Golden Sand `#E1CE7A`, Cream `#FBFFB9`, Apricot Cream `#FDD692`, Burnt Peach `#EC7357`, Mauve Bark `#754F44`; typography: `Instrument Serif`, `Manrope`, `Noto Sans Devanagari`), actual brand asset `frontend/public/logo.png` via `components/ui/BrandMark.jsx`, and reduced-motion-safe GSAP + `ScrollTrigger` orchestration in `lib/motion.js`.
- **Routing Separation (`src/App.jsx`):**
  - Public routes: `/` (`HomePage`), `/demo` (`DemoLibraryPage`), `/demo/recordings/:demoId` (`DemoWorkspacePage`), `/login` (`LoginPage`), `/signup` (redirects to `/login`).
  - Authenticated routes (wrapped in `ProtectedRoute` + `AppShell`): `/recordings` (`RecordingsPage`), `/recordings/:recordingId` (`RecordingWorkspacePage`).
- **Preloaded Public Demo Isolation:** Because all 9 Supabase tables enforce RLS with zero `anon` grants and the `recordings` Storage bucket is private (`public = false`), the public read-only demo does **not** weaken RLS or expose service-role keys. Instead, it uses a dedicated static dataset (`src/data/demoRecordings.js`) paired with a locally synthesized two-speaker sample recording (`frontend/public/demo/architecture-review-demo.wav`, `2:10`, frame-exact timestamps), namespaced in Zustand as `demo:<id>` and completely isolated from authenticated API calls and React Query caches. Zero Sarvam API calls occur when visitors browse the demo.
- **Auth & API Layer:** `contexts/AuthContext.jsx` manages Supabase session restoration, `onAuthStateChange`, logout, expired-session recovery, and clears TanStack Query + Zustand state on sign-out. `lib/apiClient.js` attaches Bearer JWTs against `VITE_API_BASE_URL`, parses standardized `{ error }` envelopes, and validates responses via Zod v4 (`lib/schemas.js`).
- **State Separation:** TanStack Query (`hooks/useRecordings.js`) owns server state (including conditional status polling while `queued`/`processing` that stops on terminal status/unmount). Zustand (`stores/workspaceStore.js`) owns client workspace state (`selectedTopicId`, `expandedTopicIds`, `knowledgeTypeFilter`, `searchQuery`, `selectedSegmentId`, `highlightedEvidenceKey`, `activeAudioTimeMs`, `activeSegmentId`, `pendingSeekRequest`).
- **Audio Sync:** `components/workspace/AudioPlayer.jsx` manages a single WaveSurfer.js v8 instance with clean `destroy()` on unmount, consumes authoritative `start_ms / 1000` seek requests, emits throttled active-segment updates, avoids spinning during background URL refreshes when already decoded, and attempts a single automatic signed-URL refresh on load error. `TranscriptViewer.jsx` uses memoized rows with selective Zustand selectors and optional client-side transcript search (`searchable`, enabled in the public demo workspace).

## 7. Unresolved Decisions

- Hosting provider for FastAPI backend and Python worker (does not block Phase 1 local development).
- Export formats for MVP (Markdown and JSON planned; PDF deferred/unconfirmed).
- Search implementation (PostgreSQL `tsvector` + GIN full-text index vs. `pgvector` embeddings).
