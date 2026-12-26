# Development Plan — Kathayantra

**Status:** Proposed (awaiting user approval before Phase 1 implementation)

## Phases

| Phase | Name | Scope | Status |
| --- | --- | --- | --- |
| 0 | Project Foundation & Documentation | Repository structure, architecture review, doc alignment, Sarvam docs check | Completed (Awaiting Phase 1 Approval) |
| 1 | Backend & Database Setup | FastAPI scaffold, `pyproject.toml`/dependencies, SQLAlchemy ORM models, `supabase/migrations/` schema, constraints, RLS & Storage policies | Pending |
| 2 | Frontend Foundation & Design System | Install Tailwind CSS v4, apply approved design tokens, auth & routing shell | Pending |
| 3 | Audio Upload & Storage | Two-step signed-URL upload (`POST /recordings` + `complete-upload`), private Storage, recording CRUD, playback signed URLs | Pending |
| 4 | Transcription Pipeline | Worker loop (`FOR UPDATE SKIP LOCKED`), lease/retry handling, Sarvam `saaras:v4` Batch API integration (5-min test) | Pending |
| 5 | Knowledge Extraction & Validation | Chunking, Sarvam `sarvam-105b` structured extraction, global merge, `recordings.overview`, deterministic evidence validation | Pending |
| 6 | Knowledge Explorer & Audio Sync | Hierarchical topic UI, WaveSurfer.js playback, jump-to-timestamp evidence links | Pending |
| 7 | Evidence-Backed QA & Exports | Retrieval + Sarvam `sarvam-105b` QA (`qa_message_evidence`) with citations/uncertainty handling, Markdown/JSON export | Pending |
| 8 | Testing, Polish & Deployment | Pytest/Ruff/ESLint checks, 30-min recording verification, Vercel + Python host deployment | Pending |

## Dependencies & Risks

- **Sarvam Python 3.14.3 compatibility (Unresolved):** Official docs and model IDs (`saaras:v4`, `sarvam-105b`) are verified, and PyPI `Requires-Python` is `>=3.8, <4.0`, but `sarvamai` installation/runtime on Python `3.14.3` (Windows 11) and `SARVAM_API_KEY` smoke tests must be verified in Phase 1/4.
- **Design inputs:** Logo, color palette, typography, and visual references are pending from the user before Phase 2 UI work.
- **Supabase configuration:** Local/remote Supabase project credentials and private `recordings` bucket setup required before Phase 1/3.
