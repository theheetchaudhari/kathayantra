# Processing Pipeline — Kathayantra

**Status:** Implemented & Live Verified (all 5 worker stages — `transcription`, `chunking`, `extraction`, `merging`, `validation` — wired in `app/worker/__main__.py` with atomic stage chaining, `LeaseHeartbeat`, `(status, locked_by, attempts)` fencing, per-chunk caching, single-chunk merge passthrough, deterministic evidence validation, and empty-transcript short-circuit)

## 1. Asynchronous Pipeline Stages

All processing runs in a dedicated Python worker process driven by the PostgreSQL-backed `processing_jobs` table. **No Redis, Celery, or external queue infrastructure is used in MVP.**

```text
uploading → queued → transcription → chunking → extraction → merging → validation → completed
                                                                              ↘ failed (retryable per stage)
```

| Stage | Description | Cached / Retried Independently |
| --- | --- | --- |
| `transcription` | Fetch/stream audio from private Supabase Storage; submit to Sarvam Saaras V4 Batch API; store ordered `transcript_segments` with speaker labels and timestamps. | Yes |
| `chunking` | Split transcript into manageable token/segment chunks with contextual overlap. | Yes |
| `extraction` | Run Sarvam 105B on each chunk to extract candidate topics, subtopics, facts, decisions, questions, action items, and supporting `transcript_segment_id`s. | Yes |
| `merging` | Merge chunk outputs into a coherent global hierarchy (parent-child topics) and recording `overview` without duplicating items. | Yes |
| `validation` | Deterministically verify all evidence segment IDs exist in PostgreSQL for the same `recording_id`, resolve authoritative timestamps/speakers, and persist final `topics`, `knowledge_items`, and `evidence_links`. | Yes |

## 2. PostgreSQL Job Queue Reliability

The `processing_jobs` table coordinates worker execution using the following reliability fields:

- `attempts` (`INTEGER`): Number of execution attempts made so far.
- `max_attempts` (`INTEGER`, default `3`): Maximum retries before marking the job `'failed'`.
- `locked_at` (`TIMESTAMPTZ`): Timestamp when a worker claimed the job.
- `locked_by` (`TEXT`): Identifier of the worker instance holding the lease.
- `next_retry_at` (`TIMESTAMPTZ`): Earliest timestamp when a retryable job may be claimed again.
- `idempotency_key` (`TEXT`, `UNIQUE`): Deterministic key (e.g., `{recording_id}:{stage}:{run_id}`) preventing duplicate job creation.

### Safe Job Claiming
Workers poll PostgreSQL and claim one eligible job atomically inside a transaction using `SELECT ... FOR UPDATE SKIP LOCKED`:
- Eligible jobs have `status = 'pending'` and `(next_retry_at IS NULL OR next_retry_at <= NOW())`.
- On claim, the worker sets `status = 'running'`, `locked_at = NOW()`, `locked_by = <worker_id>`, `attempts = attempts + 1`, and `started_at = COALESCE(started_at, NOW())`.

### Retry Handling & Stage Caching
- If a stage fails with a transient error and `attempts < max_attempts`, the worker sets `status = 'pending'`, clears `locked_at` / `locked_by`, records `error_message`, and sets `next_retry_at = NOW() + backoff(attempts)`.
- If `attempts >= max_attempts`, the worker marks the job and `recordings.status` as `'failed'`.
- Completed earlier stages (e.g., `transcription`) are never re-executed when a later stage fails or is retried via `POST /recordings/{id}/retry`.

### Expired Lease Recovery
If a worker crashes mid-job, its lease expires after a configured lease timeout (e.g., `locked_at < NOW() - INTERVAL '10 minutes'` while `status = 'running'`). Workers can reclaim expired-lease jobs safely via `FOR UPDATE SKIP LOCKED` (respecting `max_attempts`).

### Duplicate Job Prevention
- `processing_jobs.idempotency_key` (`UNIQUE`) and `UNIQUE (recording_id, stage)` prevent `POST /recordings/{id}/complete-upload` or worker transitions from creating duplicate jobs.
- `transcript_segments` enforces `UNIQUE (recording_id, segment_index)` so transcription retries upsert/replace cleanly without duplicating segments.

## 3. Initial Testing Target

- Begin end-to-end pipeline verification with a **5-minute** recording before scaling to the **30-minute** (`1800` seconds) MVP cap.
