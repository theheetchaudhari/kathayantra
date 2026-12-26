# Project Status — Kathayantra

**Last Updated:** 2026-12-26  
**Current Phase:** Phase 2 — Database & Security Implementation (Completed & Verified; awaiting approval for Phase 3)

## Status Summary

| Area | Status | Notes |
| --- | --- | --- |
| Repository structure | Completed | Root `AGENTS.md` (authoritative; duplicate `.agents/AGENTS.md` removed), `docs/`, `frontend/`, `backend/`, `supabase/`, `.env.example`, `.gitignore`, `README.md`. Empty `.agents/` directory remains. |
| Documentation & Architecture Review | Completed | All review findings resolved in `docs/`. `supabase/migrations/` established as sole migration source (no Alembic). |
| Frontend (`frontend/`) | Foundation Verified | React 19 + Vite 8 + ESLint 10 with core deps installed; `src/lib/supabase.js` initialized & live-verified (Auth health HTTP 200, `getSession()` OK). `npm run lint` and `npm run build` pass. **Missing:** Tailwind CSS v4 (deferred to Phase 2). |
| Backend (`backend/`) | Foundation Verified | `backend/.venv/` (Python `3.14.3`) has approved packages installed; `backend/pyproject.toml` added; `app/services/supabase_client.py` live-verified (`storage.list_buckets()`, `auth.admin.list_users()` OK); Ruff passes from `backend/`. Note: `alembic` is installed in `.venv` (unused, excluded from `pyproject.toml`), and no PostgreSQL driver (`psycopg`) is installed yet. FastAPI app/worker not yet created. |
| Supabase (`supabase/`) | Phase 2 Complete & Verified | CLI `3.8.0` linked to `kathayantra` (`xajiqyxkaidnoyzywqyl`, Postgres `17.12`, `ap-south-1`). `supabase/config.toml` created and valid. All 4 ordered migrations applied in `supabase/migrations/`: 9 tables, composite FKs, CHECKs, `updated_at` triggers, indexes, RLS + least-privilege grants, private `recordings` bucket (50 MiB, MP3/WAV/M4A MIME allowlist) & scoped `storage.objects` policies. Zero advisor warnings/errors, transactional RLS/storage/integrity suite passed (0 test rows remaining), live `service_role` & `anon` Data API checks passed. Note: code/`.env` use `SUPABASE_SECRET_KEY` and `VITE_SUPABASE_PUBLISHABLE_KEY`; `SUPABASE_DB_URL` remains empty (required in Phase 3 for SQLAlchemy/worker, not for CLI migrations). |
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

## Blockers / Pending Decisions

- **User approval** to begin Phase 3 (Backend API & Upload Handshake).
- **`SUPABASE_DB_URL` in `backend/.env` and `psycopg` driver** for Phase 3 SQLAlchemy/worker direct Postgres connections.
- **Sarvam `SARVAM_API_KEY`** in `backend/.env` for live API smoke tests (Phase 4/5).
- **User-provided brand/design inputs** for `docs/DESIGN_SYSTEM.md` (before Phase 6 UI work).
- **Exact search indexing strategy** (`tsvector` + GIN vs. `pgvector`) remains open.
