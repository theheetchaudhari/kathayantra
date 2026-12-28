# Development Plan — Kathayantra

**Status:** Active (Phases 0–7 Complete & End-to-End Verified; ready for Phase 8)

## Phases

| Phase | Name | Scope | Status |
| --- | --- | --- | --- |
| 0 | Project Foundation & Documentation | Repository structure, architecture review, doc alignment, Sarvam docs check | Completed |
| 1 | Environment & Connectivity Setup | Frontend/backend scaffolds, `pyproject.toml`, Supabase CLI link, client connectivity verification | Completed |
| 2 | Database & Security Implementation | `supabase/config.toml`, 4 SQL migrations in `supabase/migrations/`, 9 tables + composite FKs + CHECKs + indexes, RLS + explicit grants, private `recordings` bucket & policies, verification tests | Completed |
| 3 | Backend Foundation | FastAPI app factory, Pydantic Settings, structured JSON logging & secret redaction, centralized error handling, CORS & security middleware, SQLAlchemy 2.x + `psycopg[binary]` engine/session layer, reusable Supabase client, `GET /api/v1/health` & `GET /api/v1/ready`, pytest & Ruff checks, live PostgreSQL & Supabase readiness verification | Completed |
| 4 | Recording Management & Processing Queue | SQLAlchemy ORM models (`recordings`, `processing_jobs`, `api_usage_logs`), Supabase JWT auth dependency, state transition guards, two-step signed-URL upload (`POST /recordings` + `complete-upload`), recording CRUD, PostgreSQL `FOR UPDATE SKIP LOCKED` queue with retries/backoff/lease recovery, separate background worker with Phase 4 placeholder handler, unit + live PG concurrency verification | Completed |
| 5 | Transcription Pipeline | Worker lease heartbeat & attempt fencing, private Storage streaming download, Sarvam `saaras:v4` Batch API integration, `sarvam_job_id` resume/recovery, atomic transcript persistence, `api_usage_logs` tracking, unit + live PG + real Sarvam E2E verification | Completed |
| 6 | Knowledge Extraction & Validation | Chunking, Sarvam `sarvam-105b` structured extraction, global merge, `recordings.overview`, deterministic evidence validation | Completed |
| 7 | Frontend Foundation, Knowledge Explorer & Audio Sync | Backend read/audio-url/status/retry APIs, Tailwind CSS v4 + design tokens, Supabase Auth controlled demo access & protected routing (signup/password reset/multi-user onboarding deferred as future SaaS work), recordings library & direct upload, processing timeline/retry UI, hierarchical Knowledge Explorer, WaveSurfer.js playback, evidence-to-audio timestamp sync | Completed (automated, live PG/Storage/API E2E, and authenticated browser QA verified in Zero-Sarvam-cost mode with full cleanup) |
| 8 | Evidence-Backed QA & Exports | Retrieval + Sarvam `sarvam-105b` QA (`qa_message_evidence`) with citations/uncertainty handling, Markdown/JSON export | Pending |
| 9 | Testing, Polish & Deployment | Pytest/Ruff/ESLint checks, 30-min recording verification, Vercel + Python host deployment | Pending |

## Dependencies & Risks

- **Sarvam Python 3.14.3 compatibility (Resolved):** `sarvamai 0.1.52` is installed and verified on Python `3.14.3` (Windows 11) for both real `saaras:v4` Batch E2E transcription (private Storage upload, `40` persisted `transcript_segments`, cleanup; `hi-IN` detected at `0.996` confidence with an Odia-script segment observed — Marathi/Gujarati accuracy is not claimed) and live `sarvam-105b` structured extraction + merge (`json_schema` with concrete JSON example and compact segment aliases `S0`/`E0`; `fallback: False`, `0` dropped evidence refs). Note: `sarvam-105b` HTTP API rejects `reasoning_effort='none'` (accepts `low`, `medium`, `high`), and `response_format` runs with `reasoning_tokens=0` (requiring an explicit JSON example in the prompt to prevent placeholder stubs).
- **Design inputs:** Provisional warm-stone/deep-indigo Tailwind CSS v4 `@theme` tokens and a minimal SVG `<BrandMark />` are implemented in Phase 7 so the workspace is usable end-to-end; final logo/palette/typography inputs from the user can swap into `frontend/src/index.css` cleanly without component churn.
- **Supabase Cloud DB & Security:** Applied and verified in Phase 2 (`xajiqyxkaidnoyzywqyl`). `SUPABASE_DB_URL` (Session pooler) is configured and live-verified via SQLAlchemy 2.x + `psycopg[binary] 3.3.11` in Phase 3 (`SELECT 1`, TLS active, pool lifecycle/disposal, and HTTP `200` on `GET /api/v1/ready`). Recommend adding explicit `?sslmode=require` to `SUPABASE_DB_URL` (especially in production) and percent-encoding special characters in the `.env` URI.
