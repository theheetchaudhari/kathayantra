# Kathayantra — Product Runtime & Readiness Audit

**Audit Date:** 2026-12-28  
**Repository:** `F:\kathayantra`  
**Audit Mode:** Read-only runtime, security, reliability, and QA audit (no source files, schemas, configs, or user data modified; no paid Sarvam API calls made; no Git mutations)

**Final Verdict:** **`FUNCTIONALLY WORKING BUT NOT PRODUCT READY`**

---

## 1. Executive Summary

Kathayantra's **foundation (Phases 0–7)** runs cleanly on local startup, passes all automated quality gates (including live PostgreSQL integration tests), and enforces strong database/RLS/Storage security boundaries. Both FastAPI (`uvicorn`) and Vite start without errors, `GET /api/v1/health` and `GET /api/v1/ready` return `200 OK` against Supabase Cloud (PostgreSQL `17.12` over active TLS), and the standalone Python worker executes a single poll pass (`--once`) cleanly.

However, the product is **not yet product-ready or ready for an unassisted/production release** for five concrete reasons:

1. **Authenticated E2E & Continuous AI Pipeline Unverified in Runtime:** The database currently holds `0` recordings, `0` jobs, `0` transcripts, and `0` Storage objects (only `1` Supabase Auth user exists, whose credentials are rightly not hardcoded). Full authenticated browser workflow execution and a **single continuous 5-minute audio-to-knowledge run** (worker + `saaras:v4` + multi-chunk `sarvam-105b` merge) remain **unverified** (authorizing Sarvam API credits and providing demo credentials are required to test live).
2. **Core Product Capabilities Missing (Phase 8):** Evidence-backed Question Answering (`POST /ask`, `GET /qa`, QA UI), structured exports (`markdown`/`json`), transcript viewer search, backend recording search/filtering, and global search indexing are not implemented.
3. **Operational & Reliability Gaps:** `GET /api/v1/ready` does not check worker liveness or `SARVAM_API_KEY`; there is no TTL sweeper for abandoned `'uploading'` rows or orphaned Storage objects; there is no API rate limiting; `SARVAM_DIARIZATION_ENABLED` defaults to `false`; and `SUPABASE_DB_URL` lacks explicit `?sslmode=require`.
4. **Frontend UX & Edge-Case Bugs:** Dashboard hardcodes `limit: 100` with no pagination UI; `AudioPlayer` only sees the current 50-segment transcript page; `ProcessingTimeline` does not display `next_retry_at` during backoff waits; `RecordingWorkspacePage` has a metadata-refresh effect race; `KnowledgePanel` hides item counts when `overview` is null; and `AppShell` `handleSignOut` lacks error handling.
5. **Release Hygiene:** All Phase 7 backend/frontend/doc changes remain uncommitted in the working tree (`19` modified tracked files + `11` untracked entries). Deployment, production env config, and 30-minute recording validation (Phase 9) are pending.

### Verification Status Legend

- **Verified:** Directly executed and observed during this audit.
- **Partially Verified:** Verified via code inspection and/or automated/mocked tests, or unauthenticated runtime only; not exercised live end-to-end.
- **Unverified:** Not executed in this audit (e.g., requires demo credentials, existing recording data, or authorized paid Sarvam API credits).
- **Failed:** Executed and produced an error or failed expectation.

---

## 2. Actual Application Startup Status

| Component | Command / Target | Status | Result & Observations |
| --- | --- | --- | --- |
| FastAPI Backend | `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000` | **Verified** | Started cleanly (`Application startup complete`). Structured JSON startup config logged with booleans only (zero secret values). |
| Liveness Probe | `GET /api/v1/health` | **Verified** | `200 OK`, `status: "ok"`, `environment: "development"`, `version: "0.1.0"`. Included `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`. |
| Readiness Probe | `GET /api/v1/ready` | **Verified** | `200 OK`, `database: "ok"` (`654.08 ms`), `supabase: "ok"` (`1195.43 ms`). **Gap:** Does not report worker liveness or `SARVAM_API_KEY`. |
| OpenAPI Schema | `GET /openapi.json` | **Verified** | `200 OK`, exposes all `10` implemented `/api/v1/*` paths. |
| Background Worker | `.\.venv\Scripts\python.exe -m app.worker --once` | **Verified** | Exited `0` in ~1.5s with `outcome: "idle"`, `recovered_retried: 0`, `recovered_failed: 0`, and clean pool disposal. |
| Frontend Dev Server | `npm run dev -- --host localhost --port 5173` | **Verified** | Vite `v8.4.6` ready in `1261 ms` at `http://localhost:5173/`. |
| Frontend Initial Processes | Port scan `8000`, `5173` | **Verified** | Neither server was running before the audit; both audit daemon servers were stopped cleanly after testing. |

### Environment & Git State (Secrets Redacted)

- **`backend/.env` keys present:** `SUPABASE_URL` (set), `SUPABASE_SECRET_KEY` (set), `SUPABASE_DB_URL` (set), `SARVAM_API_KEY` (set).
  - Effective config observed via safe introspection: `environment = development`, `cors_allowed_origins = ["http://localhost:5173"]`, `driver = postgresql`, `host_suffix = pooler.supabase.com`, `port = 5432`, `db = postgres`, `query_keys = []` (**no explicit `sslmode=require`**), `sarvam_transcription_model = saaras:v4`, `sarvam_transcription_mode = transcribe`, `sarvam_language_code = None`, `sarvam_diarization_enabled = False`, `sarvam_knowledge_model = sarvam-105b`, `sarvam_knowledge_reasoning_effort = medium`.
- **`frontend/.env.local` keys present:** `VITE_SUPABASE_URL` (set), `VITE_SUPABASE_PUBLISHABLE_KEY` (set). **`VITE_API_BASE_URL` is omitted** (relies on `http://localhost:8000` fallback in `src/lib/apiClient.js`).
- **Git secret hygiene:** Only `backend/.env.example` and `frontend/.env.example` are tracked; `.env` and `.env.local` are untracked/ignored.
- **Git branch & uncommitted state:** On `main` (`HEAD` = `9e8f0c0 feat(ai): complete Phase 6 knowledge extraction pipeline`). **19 modified tracked files** and **11 untracked paths** (Phase 7 backend APIs, tests, frontend app, and doc updates) are uncommitted.
- **Frontend extension rule (`AGENTS.md`):** Verified `0` `.ts`/`.tsx` files under `frontend/src/`.

### Documentation vs. Actual Implementation

- `docs/PROJECT_STATUS.md` accurately claims Phase 7 is implemented and matches the codebase on disk, including deferred SaaS signup/reset and Phase 8 QA/export.
- **Minor drift found:**
  - `docs/ARCHITECTURE.md` line 3 still states *"Interactive browser QA and Phases 8–9 remain pending"*, contradicting `docs/PROJECT_STATUS.md` (which records interactive browser QA as completed on `2026-12-27`).
  - `docs/API_SPECIFICATION.md` says `GET /audio-url` does not expose `storage_path`, which is true, **but `RecordingResponse` (`backend/app/schemas/recordings.py:41`) does expose `storage_path`** on `POST /recordings`, `GET /recordings`, `GET /recordings/{id}`, `complete-upload`, and `retry`.

---

## 3. Backend Readiness

- **Status:** **Verified (core APIs, contracts, middleware, error handling, auth)** / **Partially Verified (live authenticated HTTP flows)**
- **Architecture:** Clean modular monolith under `backend/app/` (`api/`, `core/`, `db/`, `schemas/`, `services/`, `worker/`). Pydantic Settings wraps secrets in `SecretStr`, enables `hide_input_in_errors=True`, and parses `SUPABASE_DB_URL` via SQLAlchemy `make_url()`.
- **Endpoints Implemented (`10` routes under `/api/v1`):**
  - `GET /health`, `GET /ready`
  - `POST /recordings`, `GET /recordings`, `GET /recordings/{recording_id}`, `DELETE /recordings/{recording_id}`
  - `POST /recordings/{recording_id}/complete-upload`
  - `GET /recordings/{recording_id}/audio-url`, `GET /recordings/{recording_id}/status`, `POST /recordings/{recording_id}/retry`
  - `GET /recordings/{recording_id}/transcript`, `GET /recordings/{recording_id}/knowledge`
- **Live HTTP Checks Verified:**
  - Standard `{ "error": { "code", "message", "details" } }` envelope verified on `401`, `404`, and `413`.
  - Oversized body (`1.1 MB` > `1 MiB` limit) returned `413 payload_too_large` **with** `Access-Control-Allow-Origin: http://localhost:5173`.
  - CORS preflight: `http://localhost:5173` allowed (`200`, `ACAO: http://localhost:5173`); `http://127.0.0.1:5173` rejected (`400`, `ACAO: None`).
  - All `10` recording-scoped endpoints returned `401 unauthorized` without a token; malformed/invalid JWT returned `401 unauthorized`.
- **Reliability Highlights:**
  - 3-phase `complete-upload` releases the DB lock before external Storage HTTP I/O, then re-locks `FOR UPDATE` and idempotently enqueues `transcription`.
  - `GET /knowledge` executes constant `4` DB queries (no N+1) with explicit same-recording evidence joins and cycle-safe tree assembly.
  - `POST /retry` locks `recordings` and `processing_jobs` (`ORDER BY stage ASC FOR UPDATE`), resets only the earliest failed stage (`attempts = 0`), preserves completed stages and cached payloads, and rejects invalid/running/completed states with `409`.
  - `DELETE /recordings/{id}` deletes DB row (cascade) then attempts best-effort Storage removal, logging any orphaned `storage_path`.
- **Gaps / Risks:**
  - No API rate limiting (per-IP/per-user) on auth, upload initiation, retry, or future LLM endpoints.
  - No worker heartbeat/queue-depth check or `SARVAM_API_KEY` check in `/api/v1/ready`.
  - No automated cleanup for abandoned `status='uploading'` rows or orphaned Storage objects after failed post-delete cleanup.
  - `RecordingResponse` leaks internal `storage_path`.
  - `GET /recordings` lacks server-side `q` (search) and `status` filters.
  - Uses Python 3.14-only PEP 758 multi-exception syntax (`except A, B:` in `app/worker/runner.py:354`, `app/worker/knowledge_handlers.py:284`, `app/core/logging.py:74`) — consistent with `requires-python = ">=3.14"`, but incompatible with Python 3.12/3.13 hosts.

---

## 4. Database and Storage Readiness

- **Status:** **Verified (live read-only inspection + live PostgreSQL integration tests)**
- **PostgreSQL:** Version `17.12` via Supabase Session pooler (`*.pooler.supabase.com:5432`). **TLS verified active** (`ssl_in_use = True`).
- **Migrations:** All `4` local SQL files in `supabase/migrations/` match applied versions in `supabase_migrations.schema_migrations`:
  - `20261226113800`, `20261226113801`, `20261226113802`, `20261226113803`.
- **Current Data State (Read-Only Snapshot):**
  - `recordings`: `0`, `processing_jobs`: `0`, `transcript_segments`: `0`, `topics`: `0`, `knowledge_items`: `0`, `evidence_links`: `0`, `qa_messages`: `0`, `qa_message_evidence`: `0`, `api_usage_logs`: `0`.
  - `storage.objects` in `recordings`: `0`.
  - `auth.users`: `1` (existing user untouched).
- **RLS & Grants (Live Verified):**
  - RLS enabled (`rowsecurity = True`) on **all 9 public tables**.
  - `anon_table_grants = 0`; `auth_api_usage_grants = 0`; `13` RLS policies in `public`; `3` `recordings_storage_*` policies on `storage.objects`.
  - Live Supabase `anon` REST probes returned **`401` on all 9 tables** and **`400` on private bucket `recordings`**.
- **Storage Bucket (Live Verified via SQL & Storage API):**
  - Bucket `recordings`: `public = False`, `file_size_limit = 52428800` (50 MiB), `9` allowlisted audio MIME types.
- **Gaps:**
  - `SUPABASE_DB_URL` lacks explicit `?sslmode=require` (recommended hardening before production).
  - No search indexes (`tsvector` + GIN or `pgvector`) yet.
  - `recordings` lacks first-class `language_confidence` and `sarvam_job_id` columns (currently stored inside `processing_jobs.payload`).

---

## 5. Worker and Processing Readiness

- **Status:** **Verified (startup, unit tests, live PostgreSQL concurrency/fencing tests)** / **Unverified (continuous real-audio 5-stage live run)**
- **Stages Wired (`app/worker/__main__.py`):** `transcription`, `chunking`, `extraction`, `merging`, `validation`.
- **Verified Mechanisms (via code inspection + 5 live PostgreSQL tests):**
  - Atomic `claim_next_job` using `FOR UPDATE SKIP LOCKED` with concurrent multi-worker isolation.
  - Idempotent `enqueue_job` (`INSERT ... ON CONFLICT DO NOTHING`).
  - `LeaseHeartbeat` daemon thread renewing `locked_at` every `30s` (lease timeout `600s`, capped safely to `lease_timeout / 3`).
  - Attempt & worker fencing `(status='running', locked_by, attempts)` on lease renewal, payload patching, transcript persistence, validation persistence, `complete_job`, `complete_job_and_enqueue_next`, and `fail_job`.
  - Expired lease recovery (`recover_expired_leases`) with bounded exponential backoff (`30s` base, `900s` max) and terminal failure after `max_attempts = 3`.
  - Per-chunk extraction result caching and single-chunk merge passthrough.
  - `sarvam_job_id` resume/recovery support in `TranscriptionJobHandler`.
  - Empty-transcript short-circuit (completes without burning LLM calls).
  - Deterministic evidence validation (same-recording UUID verification, cross-recording hallucination dropping, cycle breaking, empty-leaf topic pruning, deduplication with evidence union).
- **Operational Gaps:**
  - No worker health/heartbeat table or HTTP endpoint for monitoring.
  - Single-threaded synchronous poll loop (1 job at a time per worker process; acceptable for MVP, requires scaling plan for concurrent demos).
  - No graceful handling or alerting when a background worker stops running (recordings simply stay `queued` indefinitely in the UI).

---

## 6. AI Integration Readiness

- **Status:** **Partially Verified (code & mocked tests verified; live Sarvam NOT re-run in this audit to avoid unauthorized credit spend)**
- **Configuration Verified:**
  - `SARVAM_API_KEY`: **set** (redacted).
  - `sarvam_transcription_model = saaras:v4` (deprecated `saaras:v3` explicitly rejected by validator).
  - `sarvam_transcription_mode = transcribe`, `sarvam_timestamp_granularity = segment`, `sarvam_language_code = None` (auto-detect).
  - **`sarvam_diarization_enabled = False`** — speaker labels will NOT be produced unless explicitly enabled.
  - `sarvam_knowledge_model = sarvam-105b`, `sarvam_knowledge_reasoning_effort = medium`, `knowledge_chunk_max_tokens = 3000`, `knowledge_chunk_overlap_tokens = 300`.
- **Code Quality & Mitigations Confirmed:**
  - Direct streaming `httpx.Client.put` upload with actual MIME type (avoids `sarvamai 0.1.52` hardcoding `Content-Type: audio/wav`).
  - `SarvamReasoningEffort` restricted to `low`/`medium`/`high` (live API rejects `none`).
  - Compact `S0`/`E0` segment aliases + deterministic UUID resolution + `json_object` fallback + `Retry-After` handling + secret redaction + `api_usage_logs` tracking.
- **Unverified / Authorization Required for Fresh Live Test:**
  - To run a **fresh continuous end-to-end Sarvam test** on `demo_recoording.mp3` (`9,308,204` bytes, ~9m 41s per prior docs; ideally start with a 5-minute clip per `AGENTS.md`), user authorization is required for:
    - **Estimated API usage:** `1` Saaras V4 Batch transcription job (~5–10 minutes of audio), `~1–3` Sarvam 105B extraction calls (depends on transcript token length vs `3000` token chunks), and `0–1` Sarvam 105B merge call (~`1k–4k` input tokens / `500–1.5k` output tokens each).
  - **Regional-language & diarization risk:** Prior `PROJECT_STATUS.md` noted `hi-IN` (`0.996` confidence) with an Odia-script segment observed. Marathi, Gujarati, and speaker diarization accuracy remain **unverified**.
  - **Phase 8 QA LLM flow** (`sarvam-105b` retrieval + grounded citation answer generation) is **not yet implemented**.

---

## 7. Frontend Screen-by-Screen Audit

| Screen / Component | Verification Method | Status | Findings |
| --- | --- | --- | --- |
| **Login (`/login`)** | Live Browser (desktop `1280x800` & mobile `390x844`) + Vitest + Code | **Verified** | Redirects `/`, `/signup`, `/recordings`, `/recordings/:id` → `/login`. Clean brand mark, `Prototype · Controlled Demo` badge, vertical stacking, zero signup/password-reset controls. Empty submit shows `role="alert"` *"Please enter both your assigned demo email and password."* Zero console errors, zero HTTP `>= 400`, zero horizontal overflow. |
| **AppShell & Navigation** | Code Inspection | **Partially Verified** | Clean sticky header, `Prototype Demo` pill, user email truncation, `Sign out` button. **Bug (Medium):** `handleSignOut` lacks a `catch` block if `signOut()` rejects. |
| **Recordings Dashboard (`/recordings`)** | Code Inspection | **Partially Verified** | Has loading, error+retry, empty, filtered-empty, status badges, search, status pills, delete confirm dialog, polling every `5s` while active. **Bug (High/Medium):** Hardcodes `limit: 100, offset: 0` with **no pagination UI**; filtering/search is client-side only. |
| **Upload Modal (`UploadModal.jsx`)** | Code Inspection | **Partially Verified** | Drag/drop + click browse, MP3/WAV/M4A + 50 MiB validation, `XMLHttpRequest` byte progress, cancel abort, completion retry, orphan discard button. **Gaps:** Closing after cancel without clicking *Remove incomplete entry* leaves an orphaned `'uploading'` DB row. Missing modal focus trap / focus restoration. |
| **Processing Timeline (`ProcessingTimeline.jsx`)** | Code Inspection | **Partially Verified** | Clear 5-stage grid, attempt counter (`x/y`), progress bar, retry button & error alert. **Bug (Medium):** Does not display `next_retry_at` when a job is waiting in retry backoff (`pending`), making backoff delays look stalled. |
| **Recording Workspace (`RecordingWorkspacePage.jsx`)** | Code Inspection + Vitest | **Partially Verified** | Responsive split layout + mobile `Knowledge` / `Transcript` tabs, error boundaries per pane, conditional polling (`3s`), cross-page pagination sync on evidence click. **Bug (Medium):** `recordingQuery.refetch()` effect omits `recording`/`recordingQuery` (`eslint-disable`), risking stale header metadata if `statusQuery` resolves `completed` before `recordingQuery`. **Bug (Medium):** Passes only current 50-segment transcript page to `AudioPlayer`. |
| **Knowledge Explorer (`KnowledgePanel.jsx`)** | Code Inspection + Vitest | **Partially Verified** | Overview card, semantic type pills (`fact`/`decision`/`question`/`action_item`), evidence-aware search, confidence %, clickable timestamp chips. **Bug (Low/Medium):** Counts (`topics · items · evidence links`) are hidden whenever `knowledge.overview` is null/empty. |
| **Topic Tree (`TopicTree.jsx`)** | Code Inspection + Vitest | **Partially Verified** | Recursive hierarchy, Expand/Collapse all, per-node chevron, descendant item counts, `All topics` reset. **A11y Gap (Low):** Missing `aria-expanded` on expand/collapse buttons and `aria-current="true"` on selected topic. |
| **Transcript Viewer (`TranscriptViewer.jsx`)** | Code Inspection + Vitest | **Partially Verified** | Memoized rows, selective Zustand subscriptions, Unicode/Indic `.indic-text`, auto-scroll toggle, pagination controls (`Previous`/`Next`), `scrollIntoView` on evidence selection. **Missing:** No in-transcript search input. |
| **Audio Player (`AudioPlayer.jsx`)** | Code Inspection | **Partially Verified** | WaveSurfer.js v8 with destroy-on-unmount, Rewind/Forward 5s, speed (`1x–2x`), mute, single silent URL refresh on load error, `reloadNonce` for manual retry. **Issues:** (1) Play button spins during `isFetchingUrl` even when audio is already decoded on manual `Refresh`; (2) no proactive URL refresh before 300s expiry; (3) highlights break when playback crosses beyond the loaded 50-segment page. |
| **Not Found (`NotFoundPage.jsx`)** | Code Inspection | **Partially Verified** | Clean 404 screen with link back to `/recordings`. |

*(Note: Authenticated screens could not be driven live in the browser during this audit because no demo credentials were provided and the DB currently contains 0 recordings.)*

---

## 8. End-to-End Workflow Results

| # | Workflow Step | Status | Evidence / Reason |
| --- | --- | --- | --- |
| 1 | Login with controlled demo auth | **Unverified** (live) / **Verified** (Vitest + unauth UI) | Demo credentials not provided/hardcoded; empty-submit validation verified live. |
| 2 | Restore existing authenticated session | **Unverified** (live) / **Partially Verified** (code) | Requires live demo credentials. |
| 3 | Open recordings dashboard | **Unverified** (live) / **Verified** (redirect while unauth) | Redirects to `/login` when unauthenticated; UI code inspected. |
| 4 | Upload audio recording | **Unverified** (live) / **Partially Verified** (code) | Requires authenticated session; `UploadModal` + `XHR` inspected. |
| 5 | Direct upload to private Supabase Storage | **Unverified** (live) / **Partially Verified** (unit tests) | Not executed in this audit to avoid mutating user/bucket state. |
| 6 | Recording creation & ownership | **Verified** (live PG tests) / **Unverified** (live browser) | Covered by `test_live_postgres_phase7_read_apis_retry_and_tenant_isolation`. |
| 7 | Start processing (`complete-upload`) | **Unverified** (live) / **Verified** (unit tests) | Mocked/unit tests pass; not executed via live browser. |
| 8 | Queue execution & worker transitions | **Verified** (live PG tests + worker `--once`) | `FOR UPDATE SKIP LOCKED`, chaining, retries, lease recovery passed live PG tests; `--once` exited `0` (`idle`). |
| 9 | Sarvam transcription integration | **Unverified** (live in this audit) / **Verified** (unit tests) | Skipped fresh live call to avoid unauthorized credit spend. |
| 10 | Transcript segments, timestamps & pagination | **Verified** (live PG tests) / **Unverified** (live browser) | DB persistence & API pagination verified by live PG tests. |
| 11 | Knowledge extraction (`sarvam-105b`) | **Unverified** (live in this audit) / **Verified** (unit tests) | Skipped fresh live call to avoid unauthorized credit spend. |
| 12 | Topics, subtopics & knowledge items | **Verified** (live PG tests + Vitest) | Composite FKs, cycle safety, tree rendering verified. |
| 13 | Evidence links & transcript references | **Verified** (live PG tests + Vitest) | Same-recording join, hallucination filtering, cross-page seek verified in tests. |
| 14 | Open recording workspace | **Unverified** (live) / **Partially Verified** (code) | Requires authenticated session and an existing recording (`0` in DB). |
| 15 | Audio playback, seeking & timestamp sync | **Unverified** (live) / **Partially Verified** (Vitest + code) | `workspace.test.jsx` passed; WaveSurfer live decoding requires audio in Storage + auth. |
| 16 | Retry behavior for failed processing | **Verified** (live PG tests) / **Unverified** (live browser) | Concurrent 2-thread retry race & `409` guards verified against live PostgreSQL. |
| 17 | Recording deletion & associated cleanup | **Partially Verified** (unit tests) / **Unverified** (live) | Cascade delete + best-effort Storage removal verified in unit tests. |
| 18 | Logout & protected routes | **Verified** (protected routes live) / **Unverified** (live logout) | `/signup`, `/recordings`, `/recordings/:id` all redirect to `/login`. |

---

## 9. Security and Tenant-Isolation Results

| Check | Status | Result |
| --- | --- | --- |
| Backend JWT validation (all 10 endpoints) | **Verified** | All return `401 unauthorized` without token; bad JWT returns `401`. |
| Recording ownership & anti-enumeration (`404`) | **Verified** | Live PG test confirms cross-tenant requests return `404 recording_not_found`. |
| RLS enabled on all 9 `public` tables | **Verified** | Live SQL query confirmed `rowsecurity = True` on all 9 tables; live PG RLS test passed. |
| `anon` / publishable key table denial | **Verified** | Live SQL confirmed `0` grants; live REST probes returned `401` on all 9 tables. |
| `api_usage_logs` restricted from `authenticated` | **Verified** | Live SQL confirmed `0` grants for `authenticated`. |
| Private `recordings` Storage bucket | **Verified** | `public = False`, 50 MiB limit, 9 MIME types, 3 `storage.objects` policies; `anon` API returned `400`. |
| CORS allowlist enforcement | **Verified** | `http://localhost:5173` allowed; `http://127.0.0.1:5173` blocked (`400`, no `ACAO`). |
| Security headers & request ID | **Verified** | `X-Request-ID`, `nosniff`, `DENY`, `no-referrer` verified on live HTTP responses. |
| Body size limit (`1 MiB`) | **Verified** | Live `1.1 MB` POST returned `413 payload_too_large` with CORS header preserved. |
| Secret exposure check | **Verified** | `.env` / `.env.local` untracked; startup logs print booleans only; no secrets in responses. |
| Explicit DB TLS pinning (`?sslmode=require`) | **Warning** | TLS is currently active (`ssl_in_use = True`), but `?sslmode=require` is not explicit in `SUPABASE_DB_URL`. |
| Internal `storage_path` exposure | **Gap (Low)** | `RecordingResponse` returns `storage_path` even though `GET /audio-url` deliberately omits it. |
| API rate limiting | **Missing (High for prod)** | No request throttling on API endpoints. |

---

## 10. Automated Test Results

| Suite / Check | Exact Command | Result | Warnings / Notes |
| --- | --- | --- | --- |
| Backend Pytest (incl. 5 live PG tests) | `cd F:\kathayantra\backend; $env:RUN_DB_INTEGRATION_TESTS='1'; .\.venv\Scripts\python.exe -m pytest -v --tb=short` | **PASS** — `135 passed, 1 warning in 29.58s` | `StarletteDeprecationWarning`: `httpx` with `starlette.testclient` deprecated (`httpx2`). |
| Backend Ruff Lint | `cd F:\kathayantra\backend; .\.venv\Scripts\ruff.exe check app tests` | **PASS** — `All checks passed!` (`exit 0`) | None. |
| Backend Ruff Format | `cd F:\kathayantra\backend; .\.venv\Scripts\ruff.exe format --check app tests` | **PASS** — `56 files already formatted` (`exit 0`) | None. |
| Frontend ESLint | `cd F:\kathayantra\frontend; npm run lint` | **PASS** (`exit 0`) | `0` errors, `0` warnings. |
| Frontend Vitest | `cd F:\kathayantra\frontend; npm test` | **PASS** — `4` test files, `15 passed` (`7.33s`) | None. |
| Frontend Production Build | `cd F:\kathayantra\frontend; npm run build` | **PASS** (`1.63s`, `exit 0`) | Warning: `dist/assets/index-DoY79wM_.js` is `739.16 kB` (`211.36 kB` gzip) > `500 kB` chunk warning. |

*(All 5 live PostgreSQL tests passed: queue concurrency/recovery, lease heartbeat fencing/transcript persistence, Phase 6 knowledge pipeline FKs/RLS isolation, heartbeat completion vs lease loss, and Phase 7 read APIs/retry race/tenant isolation. Post-test DB counts confirmed `0` residual test rows.)*

---

## 11. Bugs and Blockers

### Critical
- *None observed in the currently implemented scope.* (Servers start, DB/Storage/RLS work, and all 135 backend + 15 frontend tests pass.)

### High
1. **Unverified continuous real audio-to-knowledge E2E & regional-language accuracy** (`backend/app/worker/`, `sarvam_transcription.py`, `sarvam_knowledge.py`): A single continuous 5-minute (and 30-minute cap) recording has not been verified end-to-end across all 5 worker stages with real Sarvam calls. Prior doc notes an Odia-script segment inside a `hi-IN` transcription; Marathi/Gujarati accuracy is unverified.
2. **Core MVP Phase 8 features missing** (`POST /ask`, `GET /qa`, QA UI, Markdown/JSON export): Product vision requires evidence-backed Q&A and structured exports, neither of which exists yet.
3. **No API rate limiting or abuse protection** (`backend/app/main.py`): Before any public or production exposure, endpoints (especially upload initiation, retry, and upcoming LLM Q&A) need rate limiting.
4. **`GET /api/v1/ready` ignores worker liveness and `SARVAM_API_KEY`** (`backend/app/api/routes/health.py`): API reports `200 ready` even if the background worker is stopped (leaving uploads stuck in `queued` indefinitely) or if Sarvam credentials are missing.
5. **No abandoned-upload / orphaned-Storage cleanup job** (`backend/app/services/recordings.py`, `UploadModal.jsx`): Cancelled/abandoned uploads closed without clicking *Remove incomplete entry* leave `status='uploading'` rows (and potentially partial/complete Storage objects) permanently.
6. **Uncommitted Phase 7 changes in working tree** (Git): `19` modified files and `11` untracked entries are uncommitted, creating release/rollback risk.

### Medium
7. **Dashboard pagination missing** (`frontend/src/pages/RecordingsPage.jsx:43-46`): Hardcoded `limit: 100, offset: 0` with no pagination UI; recordings beyond 100 are silently hidden, and search/status filtering only operates client-side on the first 100 rows.
8. **`AudioPlayer` only receives current transcript page** (`frontend/src/pages/RecordingWorkspacePage.jsx:251`): Continuous playback past segment 50 stops highlighting active segments until the user manually navigates pages or clicks an evidence chip.
9. **Speaker diarization disabled by default** (`backend/app/core/config.py:163`): `SARVAM_DIARIZATION_ENABLED` defaults to `False`, so `speaker_label` is absent on newly transcribed recordings unless explicitly toggled.
10. **Retry backoff time hidden in UI** (`frontend/src/components/recordings/ProcessingTimeline.jsx`): `next_retry_at` is returned by the API but not rendered when a job is waiting in `pending` retry backoff.
11. **Metadata refresh race condition** (`frontend/src/pages/RecordingWorkspacePage.jsx:64-74`): `useEffect` uses `eslint-disable` and omits `recording`/`recordingQuery`, risking stale header metadata if `statusQuery` resolves `completed` before `recordingQuery` finishes.
12. **`handleSignOut` lacks error handling** (`frontend/src/components/layout/AppShell.jsx:13-21`): Uncaught rejection if `supabase.auth.signOut()` throws.
13. **Missing explicit `?sslmode=require` in `SUPABASE_DB_URL`** (`backend/.env`): TLS negotiates by default today, but should be pinned explicitly for production.
14. **Missing explicit `VITE_API_BASE_URL` in `frontend/.env.local`**: Relies on hardcoded `http://localhost:8000` fallback in `src/lib/apiClient.js`.

### Low
15. **`RecordingResponse` exposes internal `storage_path`** (`backend/app/schemas/recordings.py:41`): Inconsistent with `GET /audio-url`, which intentionally omits `storage_path`.
16. **Knowledge counts hidden when `overview` is null** (`frontend/src/components/workspace/KnowledgePanel.jsx:130-147`): Counts (`topics · items · evidence links`) are nested inside `{knowledge?.overview && (...)}`.
17. **Play button spinner during manual `Refresh`** (`frontend/src/components/workspace/AudioPlayer.jsx:319`): Spins while `isFetchingUrl` is true even when audio is already decoded and playable.
18. **No proactive signed-URL refresh before 300s expiry** (`AudioPlayer.jsx`): Relies on reactive playback error + single retry after pausing >5 min.
19. **Minor accessibility gaps**: Missing `aria-expanded` on `TopicTree` expand/collapse buttons, `aria-current`/`aria-pressed` on active topic & filter pills, and focus trap/restoration in `UploadModal` and `ConfirmDialog`.
20. **Frontend bundle size warning**: Single `739.16 kB` JS chunk (`> 500 kB` Vite threshold; no route/WaveSurfer code-splitting).
21. **Minor doc drift & test warning**: `docs/ARCHITECTURE.md` line 3 is stale regarding interactive browser QA; `pytest` emits `StarletteDeprecationWarning` (`httpx` vs `httpx2`); empty `.agents/` directory remains at repo root.
22. **Python 3.14-only exception syntax**: PEP 758 (`except A, B:`) requires Python `>=3.14` in production hosting.

---

## 12. Features Implemented but Not Verified (in this Audit)

- Live authenticated login, session restoration across reload, and logout in a real browser.
- Live browser upload via `UploadModal` (`XMLHttpRequest` progress, cancel abort, completion retry, orphan discard) to private Supabase Storage.
- Live continuous 5-stage worker pipeline (`transcription` → `chunking` → `extraction` → `merging` → `validation`) with real `saaras:v4` + `sarvam-105b` API calls (requires user authorization for Sarvam credits).
- Multi-chunk real-audio extraction + `sarvam-105b` LLM merge quality.
- Speaker diarization output accuracy and Marathi/Gujarati regional-language transcription accuracy.
- Live WaveSurfer.js playback, range-seeking, and expired-URL auto-refresh in the browser.
- Live UI deletion cleanup (DB + Storage object removal together) via `ConfirmDialog`.

---

## 13. Features Missing from the Current Product

- **Evidence-backed Question Answering (Phase 8):** `POST /api/v1/recordings/{id}/ask`, `GET /api/v1/recordings/{id}/qa`, retrieval logic, `qa_message_evidence` persistence, insufficient-evidence responses, and frontend QA chat UI.
- **Structured Note Exports (Phase 8):** `GET /api/v1/recordings/{id}/export?format=markdown|json` and download UI.
- **Search:** No transcript viewer search, no server-side recording search/filter params (`q`, `status`), and no full-text/semantic search index (`tsvector` + GIN vs `pgvector`).
- **Speaker Diarization Enabled & Validated:** Disabled by default (`SARVAM_DIARIZATION_ENABLED=false`).
- **Dashboard Pagination:** UI omits `offset`/`limit` navigation controls.
- **Worker Monitoring / Heartbeat:** No worker liveness tracking or alerting.
- **Cleanup Sweepers:** No scheduled cleanup for abandoned `'uploading'` records or orphaned Storage objects.
- **Production Deployment & Ops (Phase 9):** No Vercel config, Python API/worker hosting config, Dockerfile/Procfile, CI workflow, or 30-minute recording verification.
- **Self-Service Auth (Deferred SaaS Scope):** Signup, password reset, email verification, and multi-user onboarding.

---

## 14. Exact Steps Needed to Make the Existing Product Production-Ready

1. **Commit & stabilize Phase 7 baseline:** Review and commit the existing 19 modified + 11 untracked Phase 7 files; update `docs/ARCHITECTURE.md` line 3.
2. **Authorize and run a continuous 5-minute E2E test:** Execute upload → worker → `saaras:v4` → `chunking` → `sarvam-105b` extraction/merge → `validation` → browser Workspace playback/evidence sync → delete. Evaluate `SARVAM_DIARIZATION_ENABLED=true`, language hint handling (Odia-script observation), and Marathi/Gujarati accuracy.
3. **Fix Phase 7 Medium/Low defects:**
   - Add pagination controls to `RecordingsPage.jsx` (and server-side `q`/`status` filtering).
   - Fix `RecordingWorkspacePage.jsx` metadata-refresh `useEffect` race and `AppShell.jsx` `handleSignOut` `catch`.
   - Display `next_retry_at` in `ProcessingTimeline.jsx`.
   - Move `KnowledgePanel.jsx` counts outside `{knowledge?.overview && ...}`.
   - Fix `AudioPlayer.jsx` Play spinner during background `Refresh`, add proactive signed-URL refresh before expiry, and address cross-page active-segment sync.
   - Omit `storage_path` from `RecordingResponse` (or document explicitly if truly needed).
   - Add `aria-expanded` / `aria-current` / modal focus traps and code-split WaveSurfer/routes to clear the `> 500 kB` build warning.
4. **Implement Phase 8 (Core Product Completeness):** Evidence-backed QA (`POST /ask`, `GET /qa`, `qa_message_evidence`, QA UI) and structured exports (`markdown` / `json`). Add in-transcript search.
5. **Operational & Security Hardening:**
   - Add worker heartbeat tracking and surface worker liveness + `SARVAM_API_KEY` readiness status in `/api/v1/ready` (or dedicated ops endpoint).
   - Add scheduled TTL cleanup for abandoned `'uploading'` rows and orphaned Storage objects.
   - Add API rate limiting (auth/upload/retry/LLM).
   - Pin `?sslmode=require` in `SUPABASE_DB_URL` and configure explicit `VITE_API_BASE_URL`, `ENVIRONMENT=production`, and production `CORS_ALLOWED_ORIGINS`.
   - Confirm Python `3.14` availability on chosen API/worker host (or relax PEP 758 syntax if targeting Python 3.12/3.13).
6. **Phase 9 Scale & Deployment:** Verify a real 30-minute (`1800s`) multi-chunk recording end-to-end, set up CI (`pytest`, `ruff`, `eslint`, `vitest`, `vite build`), deploy frontend (Vercel) + backend API + worker process, and configure error tracking / log aggregation.

---

## 15. Final Verdict

**`FUNCTIONALLY WORKING BUT NOT PRODUCT READY`**

Kathayantra's Phase 0–7 engineering foundation is clean, secure, and well-tested (all automated checks and live PostgreSQL concurrency/RLS tests pass, and both API and frontend start cleanly). It is **not** ready for production or unassisted product use until the Phase 7 working tree is committed, a continuous live audio-to-knowledge E2E run (with Sarvam authorization) is verified, the listed Medium/High operational & UI gaps are fixed, Phase 8 (QA + exports) is built, and Phase 9 deployment hardening is completed.
