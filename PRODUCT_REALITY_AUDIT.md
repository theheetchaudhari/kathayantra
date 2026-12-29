# Kathayantra — Final Product Reality & Gap Audit

**Audit Date:** 2026-12-29  
**Repository:** `F:\kathayantra`  
**Mode:** Strictly READ-ONLY audit (no application code, schemas, migrations, configs, or Git state modified; zero Sarvam API calls executed; zero secrets exposed).  
**Submission Window:** ~4 hours remaining.

> **Verification Legend**
> - **Verified (Code):** Directly inspected in repository source files, SQL migrations, or tests during this audit.
> - **Verified (Prior Logs/Docs):** Documented as executed in `docs/PROJECT_STATUS.md` or `PRODUCT_READINESS_AUDIT.md`, **not** re-executed live during this read-only audit.
> - **Unverified / Untested:** Depends on live credentials, active background worker, existing database data, or paid Sarvam API execution not run in this audit.
> - **Missing:** Confirmed absent from backend routes, services, ORM models, migrations, and frontend UI via full source inspection and search.

---

## 1. Executive Verdict

**Verdict: STRONG KNOWLEDGE-EXTRACTION FOUNDATION — CRITICAL PRODUCT GAP: ZERO "ASK KATHAYANTRA" CONVERSATIONAL Q&A.**

Kathayantra is currently a **well-engineered audio transcription and structured knowledge extraction workspace**, not yet an interactive conversational audio knowledge intelligence platform.

- **What is genuinely strong today:** The database schema, Row Level Security (RLS), private Supabase Storage upload handshake, PostgreSQL-backed 5-stage async worker (`transcription` → `chunking` → `extraction` → `merging` → `validation`), Sarvam Saaras V4 (`saaras:v4`) integration, Sarvam 105B (`sarvam-105b`) chunked extraction/merge pipeline, deterministic evidence validation, WaveSurfer.js audio-to-transcript synchronization, and polished editorial UI (including an isolated read-only demo) are **built and well structured**.
- **What is completely missing:** **Every layer of Ask Kathayantra (Q&A)** is absent in code — there are **zero** Q&A API routes, **zero** retrieval/embedding/full-text search modules, **zero** ORM mappings for `qa_messages` / `qa_message_evidence`, **zero** frontend API clients/hooks/components for asking questions, and **zero** positioning for conversational Q&A on the homepage or workspace.
- **Crucial good news for the 4-hour window:** The **database tables, composite foreign keys, indexes, and RLS policies for single-recording Q&A (`public.qa_messages` and `public.qa_message_evidence`) already exist and are applied**. The backend already has a battle-tested `SarvamKnowledgeService._call_structured_json()` wrapper with compact alias resolution (`S0`/`S1`), deterministic evidence validation, and usage logging. The frontend already has `useWorkspaceStore.requestSeek()` for clickable timestamp citations that sync audio, cross-page transcript pagination, and highlight scrolling. **We do NOT need to rebuild transcription, knowledge extraction, or add vector/Redis infrastructure to ship a real, grounded, demo-worthy Ask Kathayantra inside 4 hours.**

---

## 2. Implemented vs. Partially Implemented vs. Missing Features

| Product Vision Step / Capability | Status | Grounded Evidence (Files / Tables / Routes) |
| --- | --- | --- |
| 1. Audio upload (MP3, WAV, M4A; ≤ 50 MiB, ≤ 1800s) | **Implemented** (Code; prior live E2E logged) | `POST /api/v1/recordings`, `POST /api/v1/recordings/{recording_id}/complete-upload` (`backend/app/api/routes/recordings.py:47-143`); direct XHR PUT (`frontend/src/lib/recordingsApi.js:102-178`); `UploadModal` (`frontend/src/components/recordings/UploadModal.jsx`). **Note:** In-browser microphone recording is **Missing** (upload-only). |
| 2. Transcription via Sarvam Saaras V4 (`saaras:v4`) | **Implemented** (Code; prior live E2E logged; NOT re-run here) | `SarvamTranscriptionService` (`backend/app/services/sarvam_transcription.py:700+`); `TranscriptionJobHandler` (`backend/app/worker/transcription_handler.py:47-396`); persists to `public.transcript_segments`. |
| 2b. Language detection & Speaker diarization | **Partially Implemented** | Language detection is wired (`detected_language` in `recordings` and `transcript_segments.language`). Diarization code exists (`_parse_diarized_entries` in `sarvam_transcription.py:322`), **but `sarvam_diarization_enabled` defaults to `False`** (`backend/app/core/config.py:163`). Unless overridden in `backend/.env`, `speaker_label` will be `None`. |
| 3. Async 5-stage analysis pipeline with safe retry | **Implemented** (Code; continuous 5-min real-audio E2E unverified per `PRODUCT_READINESS_AUDIT.md`) | `backend/app/worker/__main__.py:62-68` registers `transcription`, `chunking`, `extraction`, `merging`, `validation`; `POST /api/v1/recordings/{recording_id}/retry` (`recordings.py:184-200`); `ProcessingTimeline.jsx`. |
| 4. Extract topics, subtopics, facts, decisions, questions, action items | **Implemented** (Code; prior live `sarvam-105b` logged) | `backend/app/services/knowledge_prompts.py`, `backend/app/services/sarvam_knowledge.py`, `backend/app/worker/knowledge_handlers.py`. **Note:** No separate `important_statement` enum value — `knowledge_items_item_type_check` allows `('fact', 'decision', 'question', 'action_item')` (`20261226113800_create_core_schema.sql:170-172`). |
| 5. Deterministic evidence validation & grounding | **Implemented** (Code) | `validate_and_normalize_knowledge()` & `persist_validation_result()` (`backend/app/services/knowledge.py:245-649`); enforced by composite FKs in `public.evidence_links`. |
| 6. Structured, searchable knowledge explorer | **Partially Implemented** | Hierarchical `TopicTree.jsx`, `KnowledgePanel.jsx` (client-side item filtering by topic subtree, type pill, and keyword search within loaded knowledge items). **Missing:** Backend/global search (`GET /recordings` has no `q` or `status` params), search across full paginated transcript for authenticated workspace (`TranscriptViewer` receives `searchable` prop **only** on `DemoWorkspacePage.jsx:183`, **not** on `RecordingWorkspacePage.jsx:326-333`), and full-text/semantic DB indexing. |
| 7. Transcript + synchronized audio playback | **Implemented** (Code) | `AudioPlayer.jsx` (WaveSurfer.js v8) + `TranscriptViewer.jsx` + `workspaceStore.js` (`requestSeek` with cross-page pagination sync in `RecordingWorkspacePage.jsx:77-96`). **Caveat:** `AudioPlayer` only receives the currently loaded 50-segment page (`RecordingWorkspacePage.jsx:251`), so active highlighting stops outside the loaded page bounds (`AudioPlayer.jsx:22-24`). |
| 8. Conversational AI assistant (`Ask Kathayantra`) — single recording | **Missing (Schema Only)** | DB tables `public.qa_messages` and `public.qa_message_evidence` exist with RLS/indexes, **but zero ORM models, zero API routes, zero Q&A service/prompts, zero frontend API clients, zero UI components**. |
| 9. Evidence-backed Q&A answers with clickable timestamps | **Missing** | No endpoint returns Q&A answers or resolved `qa_message_evidence` citations. |
| 10. Multi-recording conversational Q&A | **Missing (Blocked by Current Schema)** | `public.qa_messages` has `recording_id UUID NOT NULL` and composite FK `(recording_id, user_id) -> recordings(id, user_id)`. `public.qa_message_evidence` also requires a single `recording_id`. Cross-recording Q&A requires a schema migration. |
| 11. Structured exports (Markdown / JSON) | **Missing** | Mentioned in `docs/API_SPECIFICATION.md:154-156`, not implemented in `backend/app/api/routes/recordings.py` or frontend. |
| 12. Embeddings / semantic search / vector DB | **Missing** | Zero `pgvector`, zero `embedding` columns, zero `tsvector` / GIN indexes in `supabase/migrations/`. |
| 13. Public homepage & read-only demo | **Implemented** (Uncommitted edits present) | `HomePage.jsx`, `HeroPreview.jsx`, `DemoLibraryPage.jsx`, `DemoWorkspacePage.jsx`, `data/demoRecordings.js` (`demo-architecture-review` + static WAV). **Note:** Homepage copy focuses strictly on Audio → Transcript → Topics → Knowledge → Evidence and does **not** position or showcase Ask Kathayantra yet. Also note `frontend/index.html`, `HeroPreview.jsx`, `HomePage.jsx`, and `publicExperience.test.jsx` currently have uncommitted working-tree edits. |

### Direct Answers to the 8 Product Questions

1. **What can Kathayantra genuinely do today?**  
   Sign in via operator-provisioned Supabase Auth accounts, upload MP3/WAV/M4A directly to private Supabase Storage, enqueue a 5-stage async pipeline (`saaras:v4` transcription + `sarvam-105b` chunking/extraction/merging/validation), retry failed stages without repeating completed work, inspect a recording's overview/nested topics/typed knowledge items (`fact`, `decision`, `question`, `action_item`), browse paginated Unicode transcripts, play private audio with WaveSurfer.js, and click evidence chips to jump audio + transcript to exact timestamps. Visitors without an account can explore one static, read-only sample recording at `/demo`.

2. **What happens from audio upload to completed knowledge extraction?**  
   1. `UploadModal.jsx` calls `POST /api/v1/recordings` → inserts `recordings` (`status='uploading'`), returns signed PUT URL (`backend/app/services/recordings.py:136-216`).  
   2. Browser uploads bytes directly to private Supabase Storage via `XMLHttpRequest` (`frontend/src/lib/recordingsApi.js:102-178`).  
   3. `UploadModal.jsx` calls `POST /api/v1/recordings/{recording_id}/complete-upload` → verifies Storage object metadata outside DB lock, transitions recording to `queued`, idempotently enqueues `processing_jobs(stage='transcription')` (`recordings.py:303-432`).  
   4. Separate Python worker (`python -m app.worker`, `backend/app/worker/__main__.py`) claims jobs via `FOR UPDATE SKIP LOCKED` with lease heartbeats (`backend/app/worker/runner.py`).  
   5. `TranscriptionJobHandler` downloads audio to temp dir, runs Sarvam Saaras V4 Batch (`create_job` → MIME-accurate streaming upload → `start` → poll → download/parse), atomically persists `public.transcript_segments`, logs `api_usage_logs`, and chains `chunking` (`transcription_handler.py:334-367`). Empty transcripts finish cleanly without LLM calls.  
   6. `ChunkingJobHandler` partitions segments into token-budgeted chunks with overlap (`chunking.py:134-218`) and enqueues `extraction`.  
   7. `ExtractionJobHandler` calls `sarvam-105b` per chunk with compact aliases (`S0`, `S1`, ...), caches per-chunk outputs in `processing_jobs.payload["chunk_results"]`, resolves aliases back to UUIDs, and enqueues `merging` (`knowledge_handlers.py:233-443`).  
   8. `MergingJobHandler` passes single-chunk output straight through or calls `sarvam-105b` with `E0`/`E1` aliases to consolidate multi-chunk outputs, caches `merged_result`, and enqueues `validation` (`knowledge_handlers.py:446-633`).  
   9. `ValidationJobHandler` runs `validate_and_normalize_knowledge()` (verifying every evidence UUID against same-recording `transcript_segments`, dropping unsupported items, breaking topic cycles, deduplicating with evidence union) and atomically writes `topics`, `knowledge_items`, `evidence_links`, `recordings.overview`, and `recordings.status='completed'` (`knowledge.py:245-649`).

3. **Can a user currently ask questions about their recording? Prove it from the implementation.**  
   **No.** Verified by inspecting:
   - `backend/app/api/router.py:1-11`: includes only `health.router` and `recordings.router`.
   - `backend/app/api/routes/recordings.py:1-238`: exposes 10 routes total (`POST/GET/DELETE /recordings`, `GET /{id}`, `POST /{id}/complete-upload`, `GET /{id}/audio-url`, `GET /{id}/status`, `POST /{id}/retry`, `GET /{id}/transcript`, `GET /{id}/knowledge`) — **no `/ask` or `/qa` route exists**.
   - `backend/app/db/models.py:1-355`: defines 7 ORM classes (`Recording`, `ProcessingJob`, `TranscriptSegment`, `Topic`, `KnowledgeItem`, `EvidenceLink`, `ApiUsageLog`) — **`QaMessage` and `QaMessageEvidence` are not mapped**.
   - `Select-String` across all `.py`, `.js`, `.jsx` files under `backend/app` and `frontend/src` for `qa_message|ask|embed|pgvector|vector|tsvector|to_tsvector|semantic|chat|conversation|assistant|retrieval` returned **zero** Q&A, embedding, or retrieval implementations (only `client.chat.completions` inside `sarvam_knowledge.py`).
   - `frontend/src/App.jsx` and `frontend/src/pages/RecordingWorkspacePage.jsx`: render only `ProcessingTimeline`, `AudioPlayer`, `KnowledgePanel`, and `TranscriptViewer` — no Q&A drawer, panel, input, or route.

4. **Can the system retrieve relevant transcript evidence?**  
   **Only by direct ID lookup from pre-extracted links (`evidence_links`) or paginated browsing (`GET /transcript`).** There is **no** query-driven retrieval engine (no keyword SQL search endpoint, no `tsvector`, no embeddings/vector search). Client-side filtering exists only inside `KnowledgePanel.jsx:104-123` (already-loaded knowledge items + their attached evidence quotes) and `TranscriptViewer.jsx:97-105` (only on the demo page, and only over the current loaded page).

5. **Can it produce evidence-backed conversational answers?**  
   **No.** There is no Q&A prompt, no `SarvamKnowledgeService` Q&A method, no Q&A validator, and no persistence path writing to `qa_messages` / `qa_message_evidence`.

6. **Can users ask questions across multiple recordings?**  
   **No — neither in code nor in the current DB schema.** Both `public.qa_messages` and `public.qa_message_evidence` mandate `recording_id UUID NOT NULL` with composite foreign keys tying every message and evidence row to exactly one recording (`20261226113800_create_core_schema.sql:206-241`).

7. **What is the biggest gap between the current product and the original vision?**  
   **Kathayantra is currently passive (read-and-browse extracted knowledge) rather than interactive/conversational (ask questions in natural language and get grounded answers with clickable timestamp citations).** Without Ask Kathayantra, a judge or user sees an audio-to-notes dashboard — which explicitly violates the intended product identity.

8. **Which existing components can be reused rather than rebuilt?**  
   See **Section 7** for the full file-level reuse matrix. Highlights: `SarvamKnowledgeService._call_structured_json`, `chunking.py` (`SegmentSnapshot`, `estimate_segment_tokens`, `format_timestamp_ms`), `knowledge.py` (`_canonicalize_evidence_ids`, `record_llm_usage_log`), `recordings.py` (`_get_owned_recording`), `apiClient.js`, `useWorkspaceStore.requestSeek()`, `EvidenceChips` styling/pattern, `AudioPlayer.jsx`, and `TranscriptViewer.jsx`.

---

## 3. Existing API Endpoints & Database Tables Relevant to Q&A

### Implemented Backend Routes (`backend/app/api/router.py`, `routes/health.py`, `routes/recordings.py`)

| Method | Path | Auth | Relevance to Q&A |
| --- | --- | --- | --- |
| `GET` | `/api/v1/health` | None | Liveness probe |
| `GET` | `/api/v1/ready` | None | Readiness probe (DB + Supabase only; does **not** check worker or `SARVAM_API_KEY`) |
| `POST` | `/api/v1/recordings` | Bearer JWT | Upload init |
| `GET` | `/api/v1/recordings` | Bearer JWT | User recording list (no `q` or `status` filter; returns `storage_path` — minor leak) |
| `GET` | `/api/v1/recordings/{recording_id}` | Bearer JWT | Ownership check & `overview` metadata |
| `DELETE` | `/api/v1/recordings/{recording_id}` | Bearer JWT | Cascade deletes `qa_messages` and `qa_message_evidence` automatically |
| `POST` | `/api/v1/recordings/{recording_id}/complete-upload` | Bearer JWT | Enqueues `transcription` |
| `GET` | `/api/v1/recordings/{recording_id}/audio-url` | Bearer JWT | Signed audio playback URL for cited timestamps |
| `GET` | `/api/v1/recordings/{recording_id}/status` | Bearer JWT | Pipeline stage status (determines if transcript/knowledge are ready for Q&A) |
| `POST` | `/api/v1/recordings/{recording_id}/retry` | Bearer JWT | Failed stage safe retry |
| `GET` | `/api/v1/recordings/{recording_id}/transcript` | Bearer JWT | Authoritative paginated `transcript_segments` (`limit` 1–200, `offset` ≥ 0) |
| `GET` | `/api/v1/recordings/{recording_id}/knowledge` | Bearer JWT | Overview, topic hierarchy, `knowledge_items`, and resolved evidence |
| **`POST`** | **`/api/v1/recordings/{recording_id}/ask`** | — | **NOT IMPLEMENTED** (specified in `docs/API_SPECIFICATION.md:151`) |
| **`GET`** | **`/api/v1/recordings/{recording_id}/qa`** | — | **NOT IMPLEMENTED** (specified in `docs/API_SPECIFICATION.md:152`) |

### Database Tables (`supabase/migrations/20261226113800_create_core_schema.sql`)

All 9 tables have **RLS enabled**, zero `anon` grants, and scoped `authenticated` / `service_role` policies (`20261226113802_configure_rls_and_grants.sql`).

| Table | ORM Model Mapped? | Key Q&A Constraints / Indexes |
| --- | --- | --- |
| `public.recordings` | Yes (`models.py:35`) | `UNIQUE (id, user_id)` target for `qa_messages`; `duration_seconds <= 1800`; `overview TEXT` |
| `public.processing_jobs` | Yes (`models.py:74`) | Stage job states (`transcription`, `chunking`, `extraction`, `merging`, `validation`) |
| `public.transcript_segments` | Yes (`models.py:137`) | `UNIQUE (recording_id, id)` target for `qa_message_evidence`; index `(recording_id, start_ms)`. **No `tsvector` or `embedding` column.** |
| `public.topics` | Yes (`models.py:186`) | Hierarchical `parent_topic_id` + summary; can supply concise structured context to Q&A |
| `public.knowledge_items` | Yes (`models.py:225`) | `fact`/`decision`/`question`/`action_item` + `topic_id`; can supply structured context to Q&A |
| `public.evidence_links` | Yes (`models.py:266`) | Links `topics` / `knowledge_items` → same-recording `transcript_segments` |
| **`public.qa_messages`** | **NO (missing)** | `id`, `recording_id NOT NULL`, `user_id NOT NULL`, `role IN ('user','assistant')`, `content` non-empty, `insufficient_evidence BOOLEAN DEFAULT false`, `created_at`. Composite FK `(recording_id, user_id) -> recordings(id, user_id) ON DELETE CASCADE`. Indexes: `(recording_id, created_at ASC)`, `(recording_id, user_id)`, `(user_id)`. **RLS prevents client spoofing of `assistant` rows** (`WITH CHECK (role = 'user' ...)`). |
| **`public.qa_message_evidence`** | **NO (missing)** | `id`, `recording_id NOT NULL`, `qa_message_id NOT NULL`, `transcript_segment_id NOT NULL`, `created_at`. `UNIQUE (qa_message_id, transcript_segment_id)`. Composite FKs ensure same-recording `qa_messages` and `transcript_segments`. Indexes: `(recording_id, qa_message_id)`, `(recording_id, transcript_segment_id)`. |
| `public.api_usage_logs` | Yes (`models.py:321`) | Service-role only (`0` grants for `authenticated`/`anon`). Ready to log `operation='qa_answer'` with `input_tokens`/`output_tokens`. |

> **Database Observation:** `PRODUCT_READINESS_AUDIT.md` (dated `2026-12-28`) recorded `0` rows across all 9 tables and `0` Storage objects, with `1` Supabase Auth user (`hello@testing.com` referenced in `PROJECT_STATUS.md`). Current live DB counts were **not** re-queried during this audit.

---

## 4. Current End-to-End Architecture

```mermaid
flowchart LR
  subgraph Client["Frontend (React 19 + Vite + JSX)"]
    PUB["Public: /, /demo, /demo/recordings/:demoId"]
    APP["Protected: /recordings, /recordings/:recordingId"]
    STORE["Zustand (workspaceStore.js) + TanStack Query"]
  end

  subgraph AuthStorage["Supabase Cloud"]
    AUTH["Supabase Auth (JWT)"]
    STORAGE["Private Storage bucket: recordings"]
    DB["PostgreSQL 17.12 (RLS on 9 tables)"]
  end

  subgraph Backend["FastAPI Modular Monolith"]
    API["/api/v1/recordings/* (10 routes, JWT verified)"]
    WORKER["Python Worker (app.worker)"]
  end

  subgraph Sarvam["Sarvam AI"]
    STT["saaras:v4 Batch API"]
    LLM["sarvam-105b Chat Completions"]
  end

  PUB -->|"static demoRecordings.js + WAV"| PUB
  APP -->|"Bearer JWT"| API
  APP -->|"Direct XHR PUT (signed URL)"| STORAGE
  API --> AUTH
  API --> STORAGE
  API --> DB
  WORKER -->|"FOR UPDATE SKIP LOCKED"| DB
  WORKER -->|"Signed download"| STORAGE
  WORKER --> STT
  WORKER --> LLM
  API -. "MISSING: POST /ask, GET /qa" .-> LLM
```

**Notice:** Today, FastAPI **never** calls `sarvam-105b` directly during HTTP requests — only the async worker calls Sarvam. For Ask Kathayantra, `POST /api/v1/recordings/{recording_id}/ask` should call `SarvamKnowledgeService` synchronously (live verified extraction/merge calls took ~2.3–2.7s each per `docs/AI_INTEGRATION.md:37`) so the user gets an interactive conversational response without waiting for a polling job queue.

---

## 5. Missing Components Required for Ask Kathayantra

### P0 — Single-Recording Grounded Q&A (Zero DB Migration Needed!)

1. **ORM Mappings (`backend/app/db/models.py`):**
   - Add `QaMessage` mapped to `public.qa_messages` and `QaMessageEvidence` mapped to `public.qa_message_evidence` matching `20261226113800_create_core_schema.sql:206-241`.
2. **Versioned Q&A Prompts & JSON Schema (`backend/app/services/qa_prompts.py` or section in `knowledge_prompts.py`):**
   - Prompt version `qa-answer-v1`.
   - Strict `QA_JSON_SCHEMA` + Pydantic `QaModelPayload`: `answer: str`, `insufficient_evidence: bool`, `evidence_segment_ids: list[str]`.
   - Must include a **concrete JSON example** in the system prompt and **compact segment aliases (`S0`, `S1`, ...)** (verified requirement for `sarvam-105b` structured output per `docs/AI_INTEGRATION.md:37`).
   - Explicit grounding rule: answer **only** from provided transcript/knowledge context; if unsupported, set `insufficient_evidence: true`, return `evidence_segment_ids: []`, and clearly explain that the recording does not contain enough evidence.
3. **Sarvam Q&A Method (`backend/app/services/sarvam_knowledge.py`):**
   - Add `answer_question(...)` reusing existing `_call_structured_json()` (gains `json_schema`→`json_object` fallback, fence stripping, Pydantic validation, error classification, secret redaction, and token usage extraction automatically).
4. **Evidence Retrieval & Q&A Service (`backend/app/services/qa.py`):**
   - Verify recording ownership via `_get_owned_recording(session, recording_id=..., user_id=...)`.
   - Reject unready recordings (e.g., no transcript segments yet) with clear `409` error.
   - **Deterministic Context Builder (no vector DB needed):**
     - Since `recordings.duration_seconds <= 1800` (30 min max, typically ~3k–6k tokens; `sarvam-105b` supports 128K context):
       - Estimate total transcript tokens using `estimate_segment_tokens()` from `chunking.py`.
       - If total transcript fits safely in a configured Q&A token budget (e.g., `<= 12,000` tokens — covers virtually all 5–30 min recordings!), pass the **entire alias-tagged transcript** (`S0`, `S1`, ...) plus concise recording `overview`, topic titles, and extracted knowledge items (with their supporting aliases) for high-recall, zero-miss retrieval!
       - If longer than budget, run deterministic lexical scoring (normalized token overlap across question terms, including Unicode/Indic words + extracted `knowledge_items` & `topics` matches + ±1 neighboring segment expansion) to select top segments within the token budget, ordered chronologically.
   - Validate returned `evidence_segment_ids` strictly via `_canonicalize_evidence_ids()` (same-recording DB segments only).
   - **Server-enforced reliability:** If the model returns `insufficient_evidence=False` **with zero valid evidence IDs**, downgrade to `insufficient_evidence=True` (never persist an ungrounded citationless factual claim — or mark honestly).
   - Resolve authoritative `start_ms`, `end_ms`, `speaker_label`, `segment_index`, `text`, and `language` from PostgreSQL `transcript_segments`.
   - Persist `user` message + `assistant` message + `qa_message_evidence` rows in one transaction, and log `api_usage_logs(operation='qa_answer')` via `record_llm_usage_log()`.
   - Provide `list_qa_messages()` returning chronological messages with joined `qa_message_evidence` → `transcript_segments` (single non-N+1 query mirroring `get_recording_knowledge()`).
5. **Pydantic Schemas & FastAPI Routes (`backend/app/schemas/qa.py` or `recordings.py`, `backend/app/api/routes/recordings.py`):**
   - `POST /api/v1/recordings/{recording_id}/ask` — body `{ "question": str (1..1000 chars) }` (optionally optional short history context capped server-side from DB). Returns `{ user_message, assistant_message }` with resolved `evidence: list[EvidenceReferenceResponse]` and `insufficient_evidence: bool`.
   - `GET /api/v1/recordings/{recording_id}/qa` — paginated `{ items, total, limit, offset }`.
6. **Frontend API Client, Schemas & Hooks (`frontend/src/lib/schemas.js`, `recordingsApi.js`, `hooks/useRecordings.js`):**
   - Add Zod schemas (`qaMessageSchema`, `qaListResponseSchema`, `askQuestionResponseSchema`).
   - Add `getRecordingQa(recordingId)` and `askRecordingQuestion(recordingId, question)`.
   - Add `useRecordingQa(recordingId)` and `useAskRecordingQuestion(recordingId)` TanStack Query hooks (and clear `recordingKeys.qa(recordingId)` inside `useDeleteRecording()`!).
7. **Ask Kathayantra UI (`frontend/src/components/workspace/AskPanel.jsx` + integration in `RecordingWorkspacePage.jsx`):**
   - Visible, first-class conversational tab/drawer or workspace pane labeled **"Ask Kathayantra"** (with mobile tab support alongside `Knowledge` and `Transcript`).
   - Suggested starter questions (e.g., *"What were the key decisions?"*, *"List all action items"*, *"What open questions remain?"*).
   - Scrollable Q&A thread showing user question, grounded assistant answer, explicit **"Insufficient evidence"** amber/neutral badge when `insufficient_evidence === true`, and **clickable timestamp evidence chips** (`Play · 0:37 · Speaker 2`) calling `useWorkspaceStore.getState().requestSeek(...)`.
   - Explicit loading state (*"Searching transcript and checking evidence..."*), empty state, disabled state if transcript isn't ready, and inline retryable error state (handling `401`, `409`, `429`, `502`/`503`, and network errors cleanly).
   - **Quick win (2 minutes):** Pass `searchable` prop to `<TranscriptViewer searchable ... />` inside `RecordingWorkspacePage.jsx:326` (it already exists and works on the demo page!).
   - **Bonus honesty polish:** Keep `/demo` isolated with zero paid Sarvam API calls; optionally show a read-only preview of Ask Kathayantra on `/demo` using pre-authored static Q&A strictly labeled `Sample data`, **or** keep Ask Kathayantra clearly positioned on the authenticated workspace + homepage preview.

### P1 — Only If Time Permits (Multi-Recording Q&A & Better Retrieval)

- **Multi-recording schema migration (`supabase/migrations/`):** `qa_messages.recording_id` is currently `NOT NULL` and `qa_message_evidence` mandates a single `recording_id`. Supporting cross-recording Q&A cleanly requires either a new additive migration for `qa_threads`/`qa_thread_messages` + `qa_thread_evidence(recording_id, transcript_segment_id)` (preserving existing single-recording RLS) **or** making `recording_id` nullable with careful RLS rewrite.
- **Cross-recording endpoint:** `POST /api/v1/ask` querying top-k segments across all `completed` recordings owned by `current_user.id` (strictly filtered by `recordings.user_id = current_user.id`), returning citations that include `recording_id` + `recording_title` + `start_ms`.
- **Full-text search index:** PostgreSQL `tsvector` generated column + GIN index on `transcript_segments.text` (`simple` config for multilingual/Indic safety) for faster multi-recording lexical retrieval.
- **Conversation follow-up context:** Pass the last 2–4 persisted Q&A turns from `public.qa_messages` (never trust client-supplied assistant history).
- **Audio/transcript page gap fix:** Load transcript around seeked segment or increase page limit (`limit: 200`) for recordings under 30 min.

### P2 — Defer Past Submission

- Vector DB / `pgvector` / external embedding service (unnecessary overhead for 30-min recordings and adds new API dependencies).
- Multi-step autonomous agents or tool-calling workflows.
- Complex visual knowledge graphs or canvas node editors.
- Structured exports (PDF/Markdown/JSON) unless specifically prioritized after P0 Q&A is complete and demo-tested.
- Major homepage redesign or visual token changes.
- In-browser microphone recording (WebRTC/MediaRecorder + format transcoding risk).

---

## 6. Security & Evidence-Grounding Considerations

1. **Tenant Isolation (Must Hold for Both Single- and Multi-Recording Q&A):**
   - Backend connects with privileged database access (`SUPABASE_DB_URL` / `service_role`), which **bypasses RLS**. Therefore every query in `qa.py` **must** explicitly filter by `Recording.user_id == current_user.id` (using `_get_owned_recording()` for single-recording Q&A, or `.join(Recording).where(Recording.user_id == current_user.id)` for multi-recording).
   - Missing and non-owned `recording_id` values must continue returning `404 recording_not_found` (matching existing API contract to prevent UUID enumeration).
   - Never rely on client-supplied `user_id` or `transcript_segment_id`s.
2. **Preventing Hallucinated Answers & Fake Timestamps:**
   - Use compact prompt aliases (`S0`, `S1`, ...) and resolve them server-side back to DB UUIDs — **never** accept timestamps, quotes, or speaker labels generated by the LLM.
   - Validate every resolved ID via `_canonicalize_evidence_ids()` against same-recording rows loaded from `public.transcript_segments`.
   - If the LLM claims `insufficient_evidence: false` but produces `0` valid segment IDs, force `insufficient_evidence: true` (or strip unsupported claim guarantees) so the UI never displays an ungrounded answer as verified.
   - Database composite FKs on `qa_messages(recording_id, user_id)` and `qa_message_evidence(recording_id, transcript_segment_id)` provide a hard safety net against cross-recording or cross-user corruption.
3. **LLM Cost & Abuse Control:**
   - Cap `question` length (e.g., `1..1000` chars) and LLM `max_tokens` (e.g., `1024–2048` tokens for Q&A — concise answers save latency and credits).
   - Cap transcript context token budget explicitly (`qa_max_context_tokens`, e.g., `12000`).
   - Add `api_usage_logs` entry (`operation='qa_answer'`) on both success and error.
   - Keep `/demo` strictly free of live Sarvam calls (zero paid API spend from public visitors).
   - Note: There is currently no API rate limiter in `backend/app/main.py` — acceptable for controlled hackathon demo access (operator-provisioned accounts), worth noting as a post-hackathon hardening item.
4. **Prompt Injection Hygiene:**
   - Treat transcript text and user questions as untrusted data delimited cleanly in the user message.
   - Do not expose system prompts, secrets, or internal stack traces in responses; reuse `KnowledgeGenerationError` + `redact_secrets`.
5. **Minor Pre-existing Note (Not a Q&A Blocker):**
   - `RecordingResponse` (`backend/app/schemas/recordings.py:41`) exposes `storage_path`, whereas `docs/API_SPECIFICATION.md:97` only notes its omission on `/audio-url`. Do not block the 4-hour sprint on this.

---

## 7. Reusable Existing Code

| Existing Artifact | Location | Exact Reuse for Ask Kathayantra |
| --- | --- | --- |
| Structured JSON LLM caller | `backend/app/services/sarvam_knowledge.py:299-433` (`SarvamKnowledgeService._call_structured_json`) | Reuse directly for `answer_question()` — gets `json_schema`→`json_object` fallback, fence stripping, Pydantic validation, error classification, refusal/truncation checks, and token usage tracking. |
| Token estimator & timestamp formatter | `backend/app/services/chunking.py:18-132` (`SegmentSnapshot`, `estimate_segment_tokens`, `format_timestamp_ms`) | Reuse to budget transcript context across English & Indic scripts and format `[S0 time=00:37-00:48 speaker=...]`. |
| Evidence UUID validation & usage logger | `backend/app/services/knowledge.py:136-176` (`_canonicalize_evidence_ids`), `652-689` (`record_llm_usage_log`) | Reuse directly to validate Q&A citations against DB segments and record `operation='qa_answer'` usage logs. |
| Ownership check & evidence serializer | `backend/app/services/recordings.py:61-81` (`_get_owned_recording`), `backend/app/schemas/recordings.py:197-206` (`EvidenceReferenceResponse`) | Reuse verbatim for 404 cross-tenant isolation and consistent citation response payloads. |
| Authenticated API client & Zod validation | `frontend/src/lib/apiClient.js`, `frontend/src/lib/schemas.js` | Reuse `apiRequest()` (auto Bearer JWT, `401` handling, error envelope parsing) and existing `evidenceReferenceSchema`. |
| Audio + Transcript + Citation sync | `frontend/src/stores/workspaceStore.js:75-97` (`requestSeek`), `RecordingWorkspacePage.jsx:77-96`, `AudioPlayer.jsx`, `TranscriptViewer.jsx` | Clicking any timestamp chip in Ask Kathayantra calls `requestSeek({ timeMs, autoPlay: true, segmentId, segmentIndex, evidenceKey })` and **automatically** jumps WaveSurfer audio, switches transcript page, scrolls into view, and highlights the segment! |
| Evidence chip styling & UI primitives | `KnowledgePanel.jsx:42-85` (`EvidenceChips`), `Button.jsx`, `Badge.jsx`, `Spinner.jsx`, `ErrorBoundary.jsx` | Extract or replicate `EvidenceChips` in `AskPanel.jsx` for cohesive editorial styling. |
| Read-only sample data & audio | `frontend/src/data/demoRecordings.js`, `frontend/public/demo/architecture-review-demo.wav` | If showing a read-only Ask preview on `/demo`, reuse the exact verified segment IDs and timestamps (zero Sarvam cost). |
| Applied DB schema & RLS | `supabase/migrations/20261226113800–02` | `qa_messages`, `qa_message_evidence`, composite FKs, indexes, and anti-spoofing RLS are **already deployed**. |

---

## 8. Prioritized Four-Hour Implementation Plan

| Block | Time | Priority | Deliverable & Key Files |
| --- | --- | --- | --- |
| **1. Backend Q&A Core** | **0:00 – 1:15** (75 min) | **P0** | Add `QaMessage`/`QaMessageEvidence` ORM models (`models.py`); add `qa_prompts.py` (`qa-answer-v1` + concrete JSON example + `S0` alias instructions); add `SarvamKnowledgeService.answer_question()` (`sarvam_knowledge.py`); build `backend/app/services/qa.py` (ownership check, token-budgeted full/lexical retrieval + knowledge context, strict UUID validation, insufficient-evidence enforcement, atomic persistence, `api_usage_logs`); add Pydantic schemas and `POST /recordings/{id}/ask` + `GET /recordings/{id}/qa` routes (`recordings.py`). |
| **2. Backend Tests** | **1:15 – 1:40** (25 min) | **P0** | Add `backend/tests/test_qa_api.py` (mocked Sarvam): grounded answer with resolved timestamps, hallucinated/cross-recording ID dropping, forced `insufficient_evidence`, missing transcript `409`, cross-tenant `404`, persistence/history ordering, empty/oversized question `422`. Run `pytest` + `ruff check`. |
| **3. Frontend Ask Kathayantra UI** | **1:40 – 2:55** (75 min) | **P0** | Update `schemas.js`, `recordingsApi.js`, `useRecordings.js` (including cache cleanup on delete). Build `AskPanel.jsx` (starter prompts, message thread, `insufficient_evidence` state, clickable evidence chips calling `requestSeek()`, loading/empty/error states). Integrate as a prominent tab/pane in `RecordingWorkspacePage.jsx` (**plus** turn on `searchable` on `TranscriptViewer`). Add RTL tests in `frontend/src/test/`. Run `npm run lint`, `npm test`, `npm run build`. |
| **4. Product Discovery + Demo Polish** | **2:55 – 3:25** (30 min) | **P0** | Make Ask Kathayantra unmistakable in the workspace header/tabs; optionally add a static read-only sample Q&A preview inside `DemoWorkspacePage.jsx` (clearly labeled `Sample data`, zero Sarvam calls) and a concise mention in `HomePage.jsx` (avoid breaking existing uncommitted edits — inspect diff first). |
| **5. End-to-End Verification & Dry Run** | **3:25 – 4:00** (35 min) | **P0** | Start backend + worker + frontend. Verify against **1 pre-processed recording** (and authorize minimal Sarvam credits for 3–4 live Q&A questions — ~\$0.001–\$0.01 scale, confirm key & quota). Test grounded answer, clickable timestamp jump, insufficient-evidence question, and error recovery. Capture backup screen recording/screenshots before submission! |
| *Buffer / If Ahead* | *(Stretch)* | **P1** | Multi-recording Q&A migration + `POST /api/v1/ask`; follow-up conversation turns from DB history; explicit `?sslmode=require` note. |

---

## 9. Testing & Submission-Demo Checklist

### Automated Quality Gates
- [ ] Backend unit & API tests: `cd backend && pytest -v --tb=short` (existing + new Q&A tests pass).
- [ ] Backend lint/format: `ruff check app tests` and `ruff format --check app tests`.
- [ ] Live DB Q&A test (`RUN_DB_INTEGRATION_TESTS=1 pytest ...`): verifies `qa_messages` + `qa_message_evidence` composite FKs and User A vs User B isolation.
- [ ] Frontend lint/test/build: `cd frontend && npm run lint && npm test && npm run build`.
- [ ] Confirm zero `.ts`/`.tsx` files introduced under `frontend/src/`.

### Live Submission-Demo Script (~2–3 minutes)
- [ ] Pre-load **one** real processed recording (ideally 2–5 minutes, completed status, with `SARVAM_DIARIZATION_ENABLED=true` if speakers are desired) **before** presenting — do **not** burn demo time waiting for batch transcription.
- [ ] Ensure `backend`, `python -m app.worker` (if showing upload), and `frontend` are running on `http://localhost:8000` and `http://localhost:5173`.
- [ ] **Act 1 — Positioning (20s):** Open `/` → `/demo` (shows Audio → Transcript → Topics → Knowledge → Evidence immediately with playable WAV).
- [ ] **Act 2 — Structured Workspace (30s):** Sign in at `/login` → open the prepared recording → show Overview, nested Topic Tree, Decisions/Action Items, and click an evidence chip to prove audio jumps cleanly.
- [ ] **Act 3 — Ask Kathayantra (60s, the hero moment):**
  - Ask a **factual/decision question** → answer appears with clickable timestamp citations (`Play · MM:SS`).
  - Click a citation chip → WaveSurfer audio seeks and plays that exact moment, transcript scrolls & highlights the exact line.
  - Ask an **unanswerable / off-topic question** (e.g., *"What was the marketing budget in Q4?"*) → system explicitly reports **insufficient evidence** with zero hallucinated claims or fake citations.
- [ ] **Act 4 — Safety / Reliability (15s):** Refresh the page → Q&A history and citations persist from PostgreSQL.
- [ ] Keep a short backup note/check on Sarvam latency and signed audio URL expiry (`SIGNED_AUDIO_URL_EXPIRES_SECONDS=300`, auto-refreshed once by `AudioPlayer.jsx`).

---

## 10. Risks and Blockers

| Risk / Blocker | Severity | Impact | Mitigation |
| --- | --- | --- | --- |
| **No real processed recording currently documented in DB** (`0` rows recorded in `PRODUCT_READINESS_AUDIT.md`) | **HIGH** | Cannot demonstrate live Ask Kathayantra without at least 1 recording containing real `transcript_segments` + `knowledge_items`. | Pre-process a single 2–5 min recording (e.g., trimmed clip or `demo_recoording.mp3`) through the real worker **before** final demo rehearsal, confirming `SARVAM_API_KEY` credits first. |
| **Diarization disabled by default** (`sarvam_diarization_enabled = False`, `config.py:163`) | **MEDIUM** | New transcriptions have `speaker_label = null`, making Q&A citations lack speaker attribution. | Set `SARVAM_DIARIZATION_ENABLED=true` in `backend/.env` before processing the demo recording (if diarization is supported/verified on the clip), or keep prompt/UI graceful when `speaker_label` is `null`. |
| **Sarvam `sarvam-105b` structured output quirks** (`docs/AI_INTEGRATION.md:36-38`) | **MEDIUM** | Without concrete JSON example + `S0`/`S1` aliases, model returns placeholder strings or transposed UUIDs; `reasoning_effort='none'` returns HTTP 400. | Follow the **exact** verified pattern in `knowledge_prompts.py` + `sarvam_knowledge.py` (`json_schema` + concrete example + `S0` aliases + `reasoning_effort='medium'` or `'low'`). |
| **Uncommitted frontend working-tree edits** (`index.html`, `HeroPreview.jsx`, `HomePage.jsx`, `publicExperience.test.jsx`) | **MEDIUM** | Easy to accidentally overwrite or break homepage tests if editing `HomePage.jsx` blindly. | Check `git diff` before touching homepage files; focus P0 edits in new files + `RecordingWorkspacePage.jsx` first. |
| **CORS mismatch (`127.0.0.1` vs `localhost`)** | **LOW** | Frontend calls fail if opened at `http://127.0.0.1:5173`. | Always demo via `http://localhost:5173` (matches `CORS_ALLOWED_ORIGINS`). |
| **`AudioPlayer` page-bound active highlight** (`RecordingWorkspacePage.jsx:251`) | **LOW** | If a Q&A citation seeks to segment index ≥ 50, `RecordingWorkspacePage` automatically switches the transcript page (`77-96`), which works — just verify audio highlight settles cleanly after page load. | Tested already for knowledge chips (`workspace.test.jsx`); reuse exact `requestSeek({ timeMs, autoPlay: true, segmentId, segmentIndex, evidenceKey })` payload. |
| **Live worker not running during upload** | **LOW** | Uploaded recordings stay `queued` indefinitely (`/api/v1/ready` doesn't check worker). | Keep `python -m app.worker` running in a visible terminal for demo prep; prefer pre-processed recording for the live pitch. |
| **Cross-recording Q&A blocked by schema** | **LOW (P1)** | Cannot query multiple recordings with current `qa_messages` FK constraints. | Ship single-recording Ask Kathayantra (P0) first using existing applied tables; only attempt multi-recording migration if P0 finishes early with >60 min left. |

---

## Single Most Valuable Next Implementation Task

**Build the backend single-recording Ask Kathayantra vertical slice** (`QaMessage`/`QaMessageEvidence` ORM models + `qa_prompts.py` + `SarvamKnowledgeService.answer_question()` + `backend/app/services/qa.py` + `POST /api/v1/recordings/{recording_id}/ask` & `GET /api/v1/recordings/{recording_id}/qa` + mocked pytest suite).

### Acceptance Criteria
1. **Zero database migrations required:** Uses existing `public.qa_messages`, `public.qa_message_evidence`, `public.transcript_segments`, `public.knowledge_items`, and `public.api_usage_logs`.
2. **Strict auth & isolation:** Both endpoints require Bearer JWT (`get_current_user`) and return `404 recording_not_found` for missing or other users' `recording_id`.
3. **Unready guard:** Returns `409` if the recording has no `transcript_segments` yet (never wastes an LLM call on empty transcripts).
4. **Strict evidence grounding:**
   - Formats context with compact `S0`/`S1` aliases (full transcript if within token budget, otherwise deterministic lexical + knowledge-item matching).
   - Resolves aliases back to DB UUIDs and validates strictly with `_canonicalize_evidence_ids()` against same-recording segments only.
   - Never trusts LLM-supplied timestamps, speaker labels, or quotes — resolves all evidence fields from PostgreSQL.
   - Forces `insufficient_evidence: true` if no valid evidence IDs survive validation (or if the model explicitly reports insufficient evidence).
5. **Persistence & observability:** Atomically persists the `user` message, `assistant` message, and `qa_message_evidence` rows, and records `api_usage_logs(operation='qa_answer')`.
6. **Verified:** `pytest` covers grounded citations, dropped hallucinated/cross-recording IDs, forced `insufficient_evidence`, `409` unready recording, `404` cross-tenant isolation, persisted history order, and input validation (`1..1000` chars); `ruff check` and `ruff format --check` pass cleanly.
