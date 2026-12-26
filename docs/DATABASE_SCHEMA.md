# Database Schema — Kathayantra

**Status:** Approved Design (not yet applied to `supabase/migrations/`)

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
- `storage_path` (`TEXT`, NOT NULL, UNIQUE) — `{user_id}/{recording_id}/{filename}` in private `recordings` bucket
- `original_filename` (`TEXT`, NOT NULL)
- `mime_type` (`TEXT`, NOT NULL)
- `file_size_bytes` (`BIGINT`, nullable, `CHECK (file_size_bytes IS NULL OR file_size_bytes > 0)`)
- `duration_seconds` (`INTEGER`, nullable, `CHECK (duration_seconds IS NULL OR (duration_seconds > 0 AND duration_seconds <= 1800))`)
- `detected_language` (`TEXT`, nullable)
- `status` (`TEXT`, NOT NULL, default `'uploading'`, `CHECK (status IN ('uploading', 'queued', 'processing', 'completed', 'failed'))`)
- `error_message` (`TEXT`, nullable)
- `created_at`, `updated_at` (`TIMESTAMPTZ`, NOT NULL, default `NOW()`)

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
- **Constraints:** `UNIQUE (recording_id, stage)` (or scoped per run if re-runs are introduced; MVP uses one active pipeline per recording).
- **Index:** Partial index on `(status, next_retry_at)` where `status IN ('pending', 'running')` for fast worker claiming.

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
  - Composite FK `(recording_id, topic_id) REFERENCES topics(recording_id, id) ON DELETE SET NULL`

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

## 3. Row Level Security (RLS) & Storage Policies

- **`recordings`:** `SELECT`, `INSERT`, `UPDATE`, `DELETE` restricted to `user_id = auth.uid()`.
- **Child tables (`transcript_segments`, `topics`, `knowledge_items`, `evidence_links`, `qa_messages`, `qa_message_evidence`, `processing_jobs`):**
  - `SELECT` (and `INSERT`/`DELETE` where user-initiated, e.g., `qa_messages`) restricted via:
    `EXISTS (SELECT 1 FROM recordings r WHERE r.id = recording_id AND r.user_id = auth.uid())`.
  - Worker writes to `processing_jobs`, `transcript_segments`, `topics`, `knowledge_items`, `evidence_links`, and `api_usage_logs` execute via backend/worker privileges (`SUPABASE_SERVICE_ROLE_KEY` or DB owner) which bypass RLS.
- **`api_usage_logs`:** RLS enabled with no public/anon access; backend/service-role only (or optional owner `SELECT` via `recordings.user_id = auth.uid()`).
- **Private Storage (`storage.objects` in bucket `recordings`):**
  - Bucket `recordings` has `public = false`.
  - `SELECT`, `INSERT`, `DELETE` policies require `bucket_id = 'recordings'` AND `(storage.foldername(name))[1] = auth.uid()::text`.
  - `SUPABASE_SERVICE_ROLE_KEY` must never be exposed to `frontend/`.

## 4. Deletion Cascade & Storage Cleanup

- Child tables use `ON DELETE CASCADE` on `recording_id`.
- `DELETE /api/v1/recordings/{recording_id}` deletes the database row (or marks for deletion) and removes the object from private Supabase Storage using the backend service role. If Storage deletion fails after DB commit, log the orphaned `storage_path` for retry/cleanup rather than leaving broken DB state.

## 5. Unresolved Decisions

- Exact indexes for transcript search (PostgreSQL generated `tsvector` + GIN full-text index vs. `pgvector` embeddings).
