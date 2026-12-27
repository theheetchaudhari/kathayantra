# Development Plan — Kathayantra

**Status:** Active (Phase 4 — Recording Management & Processing Queue Implemented; ready for Phase 5 approval)

## Phases

| Phase | Name | Scope | Status |
| --- | --- | --- | --- |
| 0 | Project Foundation & Documentation | Repository structure, architecture review, doc alignment, Sarvam docs check | Completed |
| 1 | Environment & Connectivity Setup | Frontend/backend scaffolds, `pyproject.toml`, Supabase CLI link, client connectivity verification | Completed |
| 2 | Database & Security Implementation | `supabase/config.toml`, 4 SQL migrations in `supabase/migrations/`, 9 tables + composite FKs + CHECKs + indexes, RLS + explicit grants, private `recordings` bucket & policies, verification tests | Completed |
| 3 | Backend Foundation | FastAPI app factory, Pydantic Settings, structured JSON logging & secret redaction, centralized error handling, CORS & security middleware, SQLAlchemy 2.x + `psycopg[binary]` engine/session layer, reusable Supabase client, `GET /api/v1/health` & `GET /api/v1/ready`, pytest & Ruff checks, live PostgreSQL & Supabase readiness verification | Completed |
| 4 | Recording Management & Processing Queue | SQLAlchemy ORM models (`recordings`, `processing_jobs`, `api_usage_logs`), Supabase JWT auth dependency, state transition guards, two-step signed-URL upload (`POST /recordings` + `complete-upload`), recording CRUD, PostgreSQL `FOR UPDATE SKIP LOCKED` queue with retries/backoff/lease recovery, separate background worker with Phase 4 placeholder handler, unit + live PG concurrency verification | Completed |
| 5 | Transcription Pipeline | Worker loop (`FOR UPDATE SKIP LOCKED`), lease/retry handling, Sarvam `saaras:v4` Batch API integration (5-min test) | Pending |
| 6 | Knowledge Extraction & Validation | Chunking, Sarvam `sarvam-105b` structured extraction, global merge, `recordings.overview`, deterministic evidence validation | Pending |
| 7 | Frontend Foundation, Knowledge Explorer & Audio Sync | Install Tailwind CSS v4, apply approved design tokens, auth/routing shell, hierarchical topic UI, WaveSurfer.js playback, jump-to-timestamp evidence links | Pending |
| 8 | Evidence-Backed QA & Exports | Retrieval + Sarvam `sarvam-105b` QA (`qa_message_evidence`) with citations/uncertainty handling, Markdown/JSON export | Pending |
| 9 | Testing, Polish & Deployment | Pytest/Ruff/ESLint checks, 30-min recording verification, Vercel + Python host deployment | Pending |

## Dependencies & Risks

- **Sarvam Python 3.14.3 compatibility (Unresolved):** Official docs and model IDs (`saaras:v4`, `sarvam-105b`) are verified, and PyPI `Requires-Python` is `>=3.8, <4.0`, but `sarvamai` installation/runtime on Python `3.14.3` (Windows 11) and `SARVAM_API_KEY` smoke tests must be verified in Phase 1/4.
- **Design inputs:** Logo, color palette, typography, and visual references are pending from the user before Phase 2 UI work.
- **Supabase Cloud DB & Security:** Applied and verified in Phase 2 (`xajiqyxkaidnoyzywqyl`). `SUPABASE_DB_URL` (Session pooler) is configured and live-verified via SQLAlchemy 2.x + `psycopg[binary] 3.3.11` in Phase 3 (`SELECT 1`, TLS active, pool lifecycle/disposal, and HTTP `200` on `GET /api/v1/ready`). Recommend adding explicit `?sslmode=require` to `SUPABASE_DB_URL` (especially in production) and percent-encoding special characters in the `.env` URI.
