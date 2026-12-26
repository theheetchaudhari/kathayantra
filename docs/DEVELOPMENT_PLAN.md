# Development Plan — Kathayantra

**Status:** Active (Phase 2 — Database & Security completed; Phase 3+ pending)

## Phases

| Phase | Name | Scope | Status |
| --- | --- | --- | --- |
| 0 | Project Foundation & Documentation | Repository structure, architecture review, doc alignment, Sarvam docs check | Completed |
| 1 | Environment & Connectivity Setup | Frontend/backend scaffolds, `pyproject.toml`, Supabase CLI link, client connectivity verification | Completed |
| 2 | Database & Security Implementation | `supabase/config.toml`, 4 SQL migrations in `supabase/migrations/`, 9 tables + composite FKs + CHECKs + indexes, RLS + explicit grants, private `recordings` bucket & policies, verification tests | Completed |
| 3 | Backend API & Upload Handshake | FastAPI scaffold, SQLAlchemy ORM models, `psycopg` driver & `SUPABASE_DB_URL`, auth middleware, two-step signed-URL upload (`POST /recordings` + `complete-upload`), recording CRUD, playback signed URLs | Pending |
| 4 | Transcription Pipeline | Worker loop (`FOR UPDATE SKIP LOCKED`), lease/retry handling, Sarvam `saaras:v4` Batch API integration (5-min test) | Pending |
| 5 | Knowledge Extraction & Validation | Chunking, Sarvam `sarvam-105b` structured extraction, global merge, `recordings.overview`, deterministic evidence validation | Pending |
| 6 | Frontend Foundation, Knowledge Explorer & Audio Sync | Install Tailwind CSS v4, apply approved design tokens, auth/routing shell, hierarchical topic UI, WaveSurfer.js playback, jump-to-timestamp evidence links | Pending |
| 7 | Evidence-Backed QA & Exports | Retrieval + Sarvam `sarvam-105b` QA (`qa_message_evidence`) with citations/uncertainty handling, Markdown/JSON export | Pending |
| 8 | Testing, Polish & Deployment | Pytest/Ruff/ESLint checks, 30-min recording verification, Vercel + Python host deployment | Pending |

## Dependencies & Risks

- **Sarvam Python 3.14.3 compatibility (Unresolved):** Official docs and model IDs (`saaras:v4`, `sarvam-105b`) are verified, and PyPI `Requires-Python` is `>=3.8, <4.0`, but `sarvamai` installation/runtime on Python `3.14.3` (Windows 11) and `SARVAM_API_KEY` smoke tests must be verified in Phase 1/4.
- **Design inputs:** Logo, color palette, typography, and visual references are pending from the user before Phase 2 UI work.
- **Supabase Cloud DB & Security:** Applied and verified in Phase 2 (`xajiqyxkaidnoyzywqyl`). `SUPABASE_DB_URL` (Dashboard → Project Settings → Database → Connection string → URI, Session pooler for IPv4) and `psycopg` driver are required before Phase 3 SQLAlchemy/worker implementation.
