# Architecture & Documentation Review — Kathayantra

**Review Date:** 2026-12-26  
**Scope:** `AGENTS.md`, `.agents/AGENTS.md`, `.env.example`, and all documents in `docs/`.  
**Status:** Architectural Decisions Applied — Ready for Phase 1 Approval

---

## Summary

All critical and important architectural decisions from the review have been resolved and applied across `AGENTS.md`, `README.md`, and `docs/`.

Only runtime/external items that require live credentials, package installation, or user-provided brand/hosting choices remain open.

---

## 1. Critical Issues — Resolution Status

### C-1. Missing Integrity Constraints on `evidence_links`
- **Status:** **Resolved**
- **Resolution:** Added `CHECK ((topic_id IS NOT NULL) <> (knowledge_item_id IS NOT NULL))`, composite foreign keys `(recording_id, transcript_segment_id)`, `(recording_id, topic_id)`, and `(recording_id, knowledge_item_id)` with `UNIQUE (recording_id, id)` targets, plus timestamp/index `CHECK` constraints and `UNIQUE (recording_id, segment_index)` on `transcript_segments` in `docs/DATABASE_SCHEMA.md`.

### C-2. Missing RLS Policies & Private Storage Access Controls
- **Status:** **Resolved**
- **Resolution:** Documented RLS policies on `recordings` and all child tables, private `recordings` bucket (`public = false`) with `{user_id}/{recording_id}/{filename}` path prefix policies on `storage.objects`, FastAPI ownership checks, and strict backend-only restriction on `SUPABASE_SERVICE_ROLE_KEY` in `docs/DATABASE_SCHEMA.md`, `docs/ARCHITECTURE.md`, and `docs/API_SPECIFICATION.md`.

### C-3. Unresolved Migration Ownership
- **Status:** **Resolved**
- **Resolution:** Standardized on `supabase/migrations/` as the **only** schema migration source. Removed Alembic as an architectural requirement from `AGENTS.md`, `README.md`, `docs/DATABASE_SCHEMA.md`, `docs/ARCHITECTURE.md`, `docs/DEVELOPMENT_PLAN.md`, `docs/TECHNICAL_DECISIONS.md`, and `docs/PROJECT_STATUS.md`.

### C-4. Unverified Sarvam AI API Contracts & Python 3.14 Compatibility
- **Status:** **Partially Resolved (Docs Verified; Python 3.14.3 Runtime Unresolved)**
- **Resolution:** Verified `saaras:v4` Batch API (`POST /speech-to-text/job/v1` workflow, MP3/WAV/M4A support, 2-hour limit), `sarvam-105b` Chat Completions (`128K` context, `response_format` JSON mode/schema), and `sarvamai` SDK methods (`client.speech_to_text_job`, `client.chat.completions(...)`) against official `docs.sarvam.ai` and PyPI. Runtime compatibility of `sarvamai` on Python `3.14.3` remains **unresolved** until `pip install sarvamai` is tested in `backend/.venv/`.

---

## 2. Important Issues — Resolution Status

### I-1. Duplicate `AGENTS.md` Files
- **Status:** **Resolved**
- **Resolution:** Compared `AGENTS.md` and `.agents/AGENTS.md` (0 differences), retained root `AGENTS.md` as authoritative, and removed `.agents/AGENTS.md`.

### I-2. Missing Recording Overview Column
- **Status:** **Resolved**
- **Resolution:** Added `overview` (`TEXT`, nullable) to `recordings` in `docs/DATABASE_SCHEMA.md` and referenced it in `docs/API_SPECIFICATION.md` and `docs/PROCESSING_PIPELINE.md`.

### I-3. Missing Idempotency, Caching & Job-Claiming Fields
- **Status:** **Resolved**
- **Resolution:** Added `attempts`, `max_attempts`, `locked_at`, `locked_by`, `next_retry_at`, `idempotency_key`, `prompt_version`, and `model_name` to `processing_jobs` in `docs/DATABASE_SCHEMA.md`, and documented `FOR UPDATE SKIP LOCKED` claiming, retry backoff, expired lease recovery, and duplicate prevention in `docs/PROCESSING_PIPELINE.md`.

### I-4. Upload Flow Mismatch Between Architecture and API Spec
- **Status:** **Resolved**
- **Resolution:** Standardized the two-step signed-URL flow (`POST /recordings` → direct upload to private Storage → `POST /recordings/{id}/complete-upload`) across `docs/ARCHITECTURE.md`, `docs/API_SPECIFICATION.md`, `docs/PROCESSING_PIPELINE.md`, and `docs/TECHNICAL_DECISIONS.md`, including ownership checks, object existence verification, file validation, abandoned upload handling, and idempotent completion.

### I-5. Missing API Usage Tracking Table
- **Status:** **Resolved**
- **Resolution:** Added `api_usage_logs` to `docs/DATABASE_SCHEMA.md` and referenced it in `docs/AI_INTEGRATION.md`.

### I-6. Weak Foreign-Key Enforcement on `qa_messages.evidence_segment_ids`
- **Status:** **Resolved**
- **Resolution:** Replaced `qa_messages.evidence_segment_ids UUID[]` with the relational `qa_message_evidence` join table using composite FKs to `qa_messages(recording_id, id)` and `transcript_segments(recording_id, id)` in `docs/DATABASE_SCHEMA.md`.

---

## 3. Minor & Optional Issues — Status

- **M-1 (Tailwind CSS v4 not installed):** Deferred to Phase 2 (no dependencies installed during documentation phase).
- **M-2 (Deletion cascade & Storage cleanup order):** **Resolved** — `ON DELETE CASCADE` and cleanup order documented in `docs/DATABASE_SCHEMA.md` and `docs/API_SPECIFICATION.md`.
- **M-3 (Standard error envelope & pagination):** **Resolved** — Standard error JSON envelope and `limit`/`offset` pagination documented in `docs/API_SPECIFICATION.md`.
- **M-4 (Frontend vs. backend `.env` separation):** Documented in `docs/ARCHITECTURE.md` and `docs/API_SPECIFICATION.md` (`VITE_*` only in frontend; service-role key backend-only).
- **O-1 (Full-text search index):** Kept open in `docs/DATABASE_SCHEMA.md` (`tsvector` + GIN vs. `pgvector`).
- **O-2 (On-the-fly export):** Documented in `docs/API_SPECIFICATION.md` (`GET /recordings/{id}/export?format=markdown|json`).

---

## 4. Remaining Unresolved Questions

1. **Sarvam `sarvamai` SDK on Python `3.14.3`:** Runtime wheel/dependency compatibility and live `SARVAM_API_KEY` smoke test (blocked on dependency installation and credentials).
2. **Search indexing strategy:** PostgreSQL `tsvector` + GIN full-text search vs. `pgvector` embeddings.
3. **PDF export in MVP:** Whether `export` supports Markdown + JSON only for MVP or also PDF.
4. **Backend/worker hosting provider:** Deferred; does not block Phase 1 local development.
5. **Brand/UI design inputs:** Logo, color palette, typography, and visual references for `docs/DESIGN_SYSTEM.md` (needed before Phase 2).
