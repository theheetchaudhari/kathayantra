# Database Schema — Kathayantra

**Status:** Implemented & Applied to Supabase Cloud (`xajiqyxkaidnoyzywqyl`, PostgreSQL 17.12) via `supabase/migrations/`

## 1. Core Principles

- Primary store: **Supabase PostgreSQL**.
- **Single Migration Source:** `supabase/migrations/` (SQL) is the **only** schema migration source for tables, constraints, indexes, RLS policies, and Storage policies. Alembic is **not** used; backend SQLAlchemy models map to this schema.
- **Row Level Security (RLS)** enabled on `recordings` and all user-accessible child tables.
- Original `transcript_segments` are the authoritative source of truth for timestamps, speakers, and quotes.
- Cross-recording evidence references are prevented at the database level via composite foreign keys.

## 2. Tables & Integrity Constraints

### `recordings`
- `id` (`UUID`, PK, default `gen_random_uuid()`)
- `user_id` (`UUID`, NOT NULL, FK → `auth.users.id` ON DELETE CASCADE)
- `title` (`TEXT`, NOT NULL)
- `overview` (`TEXT`, nullable) — overall recording summary generated during knowledge extraction
- `storage_path` (`TEXT`, NOT NULL, UNIQUE) — `{user_id}/{recording_id}/{filename}` in private `recordings` bucket (`CHECK` enforces exact 3-segment format matching `user_id` and `id`, preventing traversal segments `.` / `..`)
- `original_filename` (`TEXT`, NOT NULL, non-empty `CHECK`)
- `mime_type` (`TEXT`, NOT NULL, non-empty `CHECK`)
- `file_size_bytes` (`BIGINT`, nullable, `CHECK (file_size_bytes IS NULL OR file_size_bytes > 0)`)
- `duration_seconds` (`INTEGER`, nullable, `CHECK (duration_seconds IS NULL OR (duration_seconds > 0 AND duration_seconds <= 1800))`)
- `detected_language` (`TEXT`, nullable)
- `status` (`TEXT`, NOT NULL, default `'uploading'`, `CHECK (status IN ('uploading', 'queued', 'processing', 'completed', 'failed'))`)
- `error_message` (`TEXT`, nullable)
- `created_at`, `updated_at` (`TIMESTAMPTZ`, NOT NULL, default `NOW()`; `updated_at` maintained by `public.set_updated_at()` trigger)
- **Constraints:** `UNIQUE (id, user_id)` — composite FK target ensuring `qa_messages.user_id` matches the recording owner.

### `processing_jobs`
- `id` (`UUID`, PK, default `gen_random_uuid()`)
- `recording_id` (`UUID`, NOT NULL, FK → `recordings.id` ON DELETE CASCADE)
- `stage` (`TEXT`, NOT NULL, `CHECK (stage IN ('transcription', 'chunking', 'extraction', 'merging', 'validation'))`)
- `status` (`TEXT`, NOT NULL, default `'pending'`, `CHECK (status IN ('pending', 'running', 'completed', 'failed'))`)
- `attempts` (`INTEGER`, NOT NULL, default `0`, `CHECK (attempts >= 0)`)
- `max_attempts` (`INTEGER`, NOT NULL, default `3`, `CHECK (max_attempts > 0)`)
- `locked_at` (`TIMESTAMPTZ`, nullable)
- `locked_by` (`TEXT`, nullable) — worker instance identifier
- `next_retry_at` (`TIMESTAMPTZ`, nullable)
- `idempotency_key` (`TEXT`, NOT NULL, UNIQUE) — e.g., `{recording_id}:{stage}:{run_id}`
- `prompt_version` (`TEXT`, nullable) — for LLM stage cache invalidation
- `model_name` (`TEXT`, nullable)
- `payload` (`JSONB`, nullable)
- `error_message` (`TEXT`, nullable)
- `started_at`, `completed_at`, `created_at`, `updated_at` (`TIMESTAMPTZ`)
- **Constraints:** `UNIQUE (recording_id, stage)`, `CHECK (completed_at IS NULL OR started_at IS NULL OR completed_at >= started_at)`. `updated_at` maintained by `public.set_updated_at()` trigger.
- **Index:** Partial index `processing_jobs_queue_idx` on `(status, next_retry_at, locked_at)` where `status IN ('pending', 'running')` for fast worker claiming and expired lease recovery.

### `transcript_segments`
- `id` (`UUID`, PK, default `gen_random_uuid()`)
- `recording_id` (`UUID`, NOT NULL, FK → `recordings.id` ON DELETE CASCADE)
- `segment_index` (`INTEGER`, NOT NULL, `CHECK (segment_index >= 0)`)
- `speaker_label` (`TEXT`, nullable)
- `start_ms` (`INTEGER`, NOT NULL, `CHECK (start_ms >= 0)`)
- `end_ms` (`INTEGER`, NOT NULL, `CHECK (end_ms >= start_ms)`)
- `text` (`TEXT`, NOT NULL)
- `language` (`TEXT`, nullable)
- `created_at` (`TIMESTAMPTZ`, NOT NULL, default `NOW()`)
- **Constraints:**
  - `UNIQUE (recording_id, segment_index)` — prevents duplicate segments on retry
  - `UNIQUE (recording_id, id)` — composite FK target ensuring same-recording evidence integrity
- **Transcript-Level Metadata Mapping (Phase 5, no migration required):**
  - `public.recordings.detected_language` stores the BCP-47 detected language code.
  - `public.recordings.duration_seconds` stores the rounded integer duration when within `1..1800`.
  - `public.processing_jobs.model_name` stores the model identifier (e.g., `saaras:v4`).
  - `public.processing_jobs.payload` (JSONB) stores `sarvam_job_id`, `sarvam_job_state`, `sarvam_request_id`, `sarvam_uploaded_filename`, and `transcription_metadata` (`provider`, `model`, `mode`, `timestamp_granularity`, `diarization_enabled`, `language_probability`, `segment_count`, `word_count`, `audio_duration_seconds`, `processing_latency_seconds`, `empty_transcript`).
  - `public.api_usage_logs` records `provider='sarvam'`, `model`, `operation='batch_transcription'`, `audio_seconds`, and `status` (`'success'` or `'error'`).
  - *Gap noted:* `recordings` does not currently have dedicated first-class columns for `language_confidence` or `sarvam_job_id`. If future UI sorting/filtering requires them outside `processing_jobs.payload`, add a small additive Supabase migration then.

### `topics`
- `id` (`UUID`, PK, default `gen_random_uuid()`)
- `recording_id` (`UUID`, NOT NULL, FK → `recordings.id` ON DELETE CASCADE)
- `parent_topic_id` (`UUID`, nullable)
- `title` (`TEXT`, NOT NULL)
- `summary` (`TEXT`, nullable)
- `order_index` (`INTEGER`, NOT NULL, default `0`, `CHECK (order_index >= 0)`)
- `created_at` (`TIMESTAMPTZ`, NOT NULL, default `NOW()`)
- **Constraints:**
  - `UNIQUE (recording_id, id)` — composite FK target
  - Composite FK `(recording_id, parent_topic_id) REFERENCES topics(recording_id, id) ON DELETE CASCADE`
  - `CHECK (parent_topic_id IS NULL OR parent_topic_id <> id)`

### `knowledge_items`
- `id` (`UUID`, PK, default `gen_random_uuid()`)
- `recording_id` (`UUID`, NOT NULL, FK → `recordings.id` ON DELETE CASCADE)
- `topic_id` (`UUID`, nullable)
- `item_type` (`TEXT`, NOT NULL, `CHECK (item_type IN ('fact', 'decision', 'question', 'action_item'))`)
- `content` (`TEXT`, NOT NULL)
- `confidence` (`NUMERIC(4,3)`, nullable, `CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1))`)
- `created_at` (`TIMESTAMPTZ`, NOT NULL, default `NOW()`)
- **Constraints:**
  - `UNIQUE (recording_id, id)` — composite FK target
  - Composite FK `(recording_id, topic_id) REFERENCES topics(recording_id, id) ON DELETE SET NULL (topic_id)` (PostgreSQL 15+ column-list `SET NULL` so `recording_id` stays `NOT NULL` when a topic is deleted)

### `evidence_links`
- `id` (`UUID`, PK, default `gen_random_uuid()`)
- `recording_id` (`UUID`, NOT NULL, FK → `recordings.id` ON DELETE CASCADE)
- `topic_id` (`UUID`, nullable)
- `knowledge_item_id` (`UUID`, nullable)
- `transcript_segment_id` (`UUID`, NOT NULL)
- `created_at` (`TIMESTAMPTZ`, NOT NULL, default `NOW()`)
- **Constraints:**
  - `CHECK ((topic_id IS NOT NULL) <> (knowledge_item_id IS NOT NULL))` — each evidence link must target exactly one of `topic_id` or `knowledge_item_id`
  - Composite FK `(recording_id, transcript_segment_id) REFERENCES transcript_segments(recording_id, id) ON DELETE CASCADE`
  - Composite FK `(recording_id, topic_id) REFERENCES topics(recording_id, id) ON DELETE CASCADE`
  - Composite FK `(recording_id, knowledge_item_id) REFERENCES knowledge_items(recording_id, id) ON DELETE CASCADE`

### `qa_messages`
- `id` (`UUID`, PK, default `gen_random_uuid()`)
- `recording_id` (`UUID`, NOT NULL, FK → `recordings.id` ON DELETE CASCADE)
- `user_id` (`UUID`, NOT NULL, FK → `auth.users.id` ON DELETE CASCADE)
- `role` (`TEXT`, NOT NULL, `CHECK (role IN ('user', 'assistant'))`)
- `content` (`TEXT`, NOT NULL)
- `insufficient_evidence` (`BOOLEAN`, NOT NULL, default `false`)
- `created_at` (`TIMESTAMPTZ`, NOT NULL, default `NOW()`)
- **Constraints:**
  - `UNIQUE (recording_id, id)` — composite FK target for `qa_message_evidence`
  - Composite FK `(recording_id, user_id) REFERENCES recordings(id, user_id) ON DELETE CASCADE` — enforces `qa_messages.user_id` matches the recording owner even under backend/service-role writes

### `qa_message_evidence`
Replaces the non-FK `UUID[]` array to enforce relational, same-recording evidence integrity:
- `id` (`UUID`, PK, default `gen_random_uuid()`)
- `recording_id` (`UUID`, NOT NULL, FK → `recordings.id` ON DELETE CASCADE)
- `qa_message_id` (`UUID`, NOT NULL)
- `transcript_segment_id` (`UUID`, NOT NULL)
- `created_at` (`TIMESTAMPTZ`, NOT NULL, default `NOW()`)
- **Constraints:**
  - `UNIQUE (qa_message_id, transcript_segment_id)`
  - Composite FK `(recording_id, qa_message_id) REFERENCES qa_messages(recording_id, id) ON DELETE CASCADE`
  - Composite FK `(recording_id, transcript_segment_id) REFERENCES transcript_segments(recording_id, id) ON DELETE CASCADE`

### `api_usage_logs`
Tracks AI provider calls, token counts, and audio duration for observability and cost control:
- `id` (`UUID`, PK, default `gen_random_uuid()`)
- `recording_id` (`UUID`, nullable, FK → `recordings.id` ON DELETE SET NULL)
- `job_id` (`UUID`, nullable, FK → `processing_jobs.id` ON DELETE SET NULL)
- `provider` (`TEXT`, NOT NULL, default `'sarvam'`)
- `model` (`TEXT`, NOT NULL) — e.g., `saaras:v4`, `sarvam-105b`
- `operation` (`TEXT`, NOT NULL) — e.g., `batch_transcription`, `knowledge_extraction`, `knowledge_merge`, `qa_answer`
- `input_tokens` (`INTEGER`, nullable, `CHECK (input_tokens IS NULL OR input_tokens >= 0)`)
- `output_tokens` (`INTEGER`, nullable, `CHECK (output_tokens IS NULL OR output_tokens >= 0)`)
- `audio_seconds` (`INTEGER`, nullable, `CHECK (audio_seconds IS NULL OR audio_seconds >= 0)`)
- `status` (`TEXT`, NOT NULL, `CHECK (status IN ('success', 'error'))`)
- `created_at` (`TIMESTAMPTZ`, NOT NULL, default `NOW()`)

## 3. Row Level Security (RLS), Privileges & Storage Policies

Remote default ACLs for tables created by `postgres` do **not** auto-grant `SELECT`/`INSERT`/`UPDATE`/`DELETE` to Data API roles. Migration `20261226113802_configure_rls_and_grants.sql` explicitly revokes default access from `PUBLIC`, `anon`, and `authenticated`, then applies least-privilege grants and RLS policies using `TO authenticated` and `(SELECT auth.uid())` (InitPlan caching):

- **`anon`:** Zero table grants on all 9 tables; zero policies.
- **`service_role`:** `SELECT, INSERT, UPDATE, DELETE` granted on all 9 tables (`BYPASSRLS`; backend/worker only via `SUPABASE_SECRET_KEY`).
- **`recordings`:** `authenticated` granted `SELECT, INSERT, UPDATE, DELETE`, each restricted to `user_id = (SELECT auth.uid())` (`UPDATE` enforces both `USING` and `WITH CHECK`).
- **Read-only child tables (`processing_jobs`, `transcript_segments`, `topics`, `knowledge_items`, `evidence_links`, `qa_message_evidence`):**
  - `authenticated` granted `SELECT` only, restricted via:
    `EXISTS (SELECT 1 FROM public.recordings r WHERE r.id = recording_id AND r.user_id = (SELECT auth.uid()))`.
  - Writes execute via backend/worker privileges (`SUPABASE_SECRET_KEY` / `service_role`).
- **`qa_messages`:**
  - `authenticated` granted `SELECT, INSERT, DELETE` (no `UPDATE`).
  - `SELECT` and `DELETE` require `user_id = (SELECT auth.uid())` AND parent recording ownership.
  - `INSERT` additionally requires `role = 'user'` so clients cannot spoof `assistant` answers; assistant responses and `qa_message_evidence` rows are inserted by the backend service role.
- **`api_usage_logs`:** RLS enabled with **zero** grants or policies for `anon`/`authenticated`; backend/service-role only.
- **Private Storage (`storage.objects` in bucket `recordings`):**
  - Bucket `recordings`: `public = false`, `file_size_limit = 52428800` (50 MiB), MIME allowlist for MP3/WAV/M4A (`audio/mpeg`, `audio/mp3`, `audio/wav`, `audio/x-wav`, `audio/wave`, `audio/mp4`, `audio/x-m4a`, `audio/m4a`, `audio/aac`).
  - `SELECT`, `INSERT`, `DELETE` policies for `TO authenticated` require:
    - `bucket_id = 'recordings'`
    - `(storage.foldername(name))[1] = (SELECT auth.uid())::text`
    - `array_length(storage.foldername(name), 1) = 2` (exact `{user_id}/{recording_id}/{filename}` depth)
    - `EXISTS (SELECT 1 FROM public.recordings r WHERE r.user_id = (SELECT auth.uid()) AND r.storage_path = storage.objects.name)`
  - No `UPDATE` policy for `authenticated` (original uploaded audio is immutable); backend `service_role` generates signed upload/download URLs and handles post-delete cleanup.
  - `SUPABASE_SECRET_KEY` (legacy docs also call this `SUPABASE_SERVICE_ROLE_KEY`) must never be exposed to `frontend/`.

## 4. Applied Migrations

All migrations live in `supabase/migrations/` and are applied to Supabase Cloud (`xajiqyxkaidnoyzywqyl`):

| Version | File | Purpose |
| --- | --- | --- |
| `20261226113800` | `20261226113800_create_core_schema.sql` | `public.set_updated_at()` trigger function, 9 core tables, PKs, FKs, composite FKs, UNIQUEs, CHECKs, and `updated_at` triggers |
| `20261226113801` | `20261226113801_create_indexes.sql` | Query, RLS, non-partial FK, partial queue, and partial unique evidence indexes |
| `20261226113802` | `20261226113802_configure_rls_and_grants.sql` | RLS enablement on all 9 tables, explicit least-privilege grants, and scoped policies |
| `20261226113803` | `20261226113803_configure_storage_bucket_and_policies.sql` | Private `recordings` bucket (50 MiB, MP3/WAV/M4A MIME allowlist) and scoped `storage.objects` policies |

## 5. Deletion Cascade & Storage Cleanup

- Child tables use `ON DELETE CASCADE` on `recording_id`.
- `knowledge_items` uses `ON DELETE SET NULL (topic_id)` on its composite FK to `topics(recording_id, id)` so deleting a single topic preserves the item's `recording_id`.
- `api_usage_logs` uses `ON DELETE SET NULL` for `recording_id` and `job_id` to preserve usage history after recording deletion.
- `DELETE /api/v1/recordings/{recording_id}` deletes the database row (cascading to child tables) and removes the object from private Supabase Storage using the backend service role. If Storage deletion fails after DB commit, log the orphaned `storage_path` for retry/cleanup rather than leaving broken DB state.

## 6. Unresolved Decisions

- Exact indexes for transcript search (PostgreSQL generated `tsvector` + GIN full-text index vs. `pgvector` embeddings).
- Note: `SUPABASE_DB_URL` is configured in `backend/.env` (Session pooler) and live-verified via SQLAlchemy + `psycopg` since Phase 3.
