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
