# Technical Decisions — Kathayantra

**Status:** Living Log

| ID | Decision | Status | Rationale |
| --- | --- | --- | --- |
| TD-001 | Modular monolithic architecture with separate frontend, FastAPI backend, and Python worker | Approved | Simple to build, debug, and deploy for MVP without microservice overhead. |
| TD-002 | JavaScript & JSX for frontend (no TypeScript) | Approved | Explicit project standard in `AGENTS.md`. |
| TD-003 | Tailwind CSS v4 for styling | Approved | Modern utility-first styling; installation pending in `frontend/` in Phase 2. |
| TD-004 | PostgreSQL-backed job queue (`processing_jobs` with `FOR UPDATE SKIP LOCKED`, leases, retries, `idempotency_key`) instead of Redis/Celery | Approved | Avoids extra infrastructure for MVP while supporting safe claiming, lease recovery, and stage-based retries. |
| TD-005 | Private Supabase Storage (`recordings` bucket) for original audio | Approved | Security and access control via short-lived signed URLs, path prefixing, and RLS. |
| TD-006 | Sarvam Saaras V4 (`saaras:v4`) Batch API & Sarvam 105B (`sarvam-105b`) | Approved (Docs & Import Verified; Live API Pending) | Model IDs and API contracts verified against official docs; `sarvamai 0.1.52` imports cleanly on Python `3.14.3`; live test pending `SARVAM_API_KEY`. |
| TD-007 | Transcript as immutable source of truth; backend-validated evidence IDs | Approved | Prevents hallucinated timestamps, speakers, and unsupported claims. |
| TD-008 | Row Level Security (RLS) on `recordings` and all user-accessible child tables | Approved | Ensures data isolation per authenticated user via `auth.uid()`. |
| TD-009 | `supabase/migrations/` as the sole schema migration source (no Alembic) | Approved | Eliminates dual-migration drift; SQL migrations own tables, constraints, RLS, and Storage policies. |
| TD-010 | Two-step signed-URL audio upload (`POST /recordings` → direct upload → `POST /recordings/{id}/complete-upload`) | Approved | Avoids proxying large audio binaries through FastAPI while ensuring object existence and idempotent queuing. |
| TD-011 | Composite foreign keys for same-recording evidence, `qa_message_evidence` join table, and `api_usage_logs` | Approved | Enforces referential evidence integrity at the DB level and tracks Sarvam API usage. |
| TD-012 | Root `AGENTS.md` as single authoritative agent instruction file | Approved | Duplicate `.agents/AGENTS.md` verified identical and removed to prevent drift. |
| TD-013 | Standardize backend env var names to `ENVIRONMENT`, `LOG_LEVEL`, and `CORS_ALLOWED_ORIGINS` | Implemented | Matches Phase 3 Pydantic Settings; replaces `APP_ENV` and `CORS_ORIGINS` in root `.env.example` (neither existed in `backend/.env`). |
| TD-014 | Separate liveness (`GET /api/v1/health`) and readiness (`GET /api/v1/ready`) probes; reject wildcard CORS in production; 1 MiB API body limit | Implemented | Honest dependency reporting (`503` when DB/Supabase unavailable or unconfigured), safe production CORS, and protection against oversized API requests (audio uploads go directly to Storage). |
| TD-015 | Use `psycopg[binary]` (`3.3.11`) as SQLAlchemy 2.x PostgreSQL driver | Implemented & Tested | Native `cp314-cp314-win_amd64` wheel installs cleanly on Python `3.14.3` Windows 11; supports `postgresql+psycopg://` URLs and verified live against Supabase Session pooler over TLS. |
| TD-016 | Use SQLAlchemy `make_url()` for DB URL parsing/normalization and `hide_input_in_errors=True` on Pydantic Settings | Implemented & Tested | `urllib.parse.urlparse()` misparsed unencoded special characters (e.g., `/`) in DB passwords and missed them in `secret_values()`, while Pydantic v2 defaulted to echoing raw `input_value` in validation errors. |
| TD-017 | Validate Supabase JWTs via `supabase.auth.get_user(jwt=...)` per request | Implemented & Tested | Authoritative verification supporting HS256/ES256/RS256 and revoked users without storing a separate JWT secret; never trusts `user_metadata`. |
| TD-018 | Return `404 recording_not_found` for both missing and non-owned recording IDs | Implemented & Tested | Prevents cross-tenant UUID enumeration while enforcing ownership in every query (`id == recording_id AND user_id == current_user.id`). |
| TD-019 | Use 3-phase `complete-upload` (read check → Storage metadata check outside DB lock → `FOR UPDATE` transition + `ON CONFLICT DO NOTHING` enqueue) | Implemented & Tested | Prevents holding PostgreSQL row locks across external Storage HTTP calls while remaining concurrency-safe and idempotent. |
| TD-020 | Separate `processing_jobs` statuses (`pending`/`running`/`completed`/`failed`) from `recordings` statuses (`uploading`/`queued`/`processing`/`completed`/`failed`), with lease-fenced `complete_job`/`fail_job` | Implemented & Tested | Matches existing Supabase CHECK constraints exactly (no new migration required) and prevents stale workers from overwriting reclaimed jobs. |
