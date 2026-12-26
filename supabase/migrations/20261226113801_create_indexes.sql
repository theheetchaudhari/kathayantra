-- Kathayantra — Migration 002: Indexes
-- Query, RLS, foreign-key, partial job-queue, and evidence uniqueness indexes.
-- Note: UNIQUE constraints created in Migration 001 already index:
--   recordings(storage_path), recordings(id, user_id),
--   processing_jobs(idempotency_key), processing_jobs(recording_id, stage),
--   transcript_segments(recording_id, segment_index), transcript_segments(recording_id, id),
--   topics(recording_id, id), knowledge_items(recording_id, id),
--   qa_messages(recording_id, id), qa_message_evidence(qa_message_id, transcript_segment_id).
--
-- Rollback (manual): DROP INDEX IF EXISTS <index_name>;

-- recordings: user listing (newest first) + RLS ownership lookups
CREATE INDEX recordings_user_id_created_at_idx
  ON public.recordings (user_id, created_at DESC);

-- recordings: stale uploading cleanup scans
CREATE INDEX recordings_uploading_created_at_idx
  ON public.recordings (created_at)
  WHERE status = 'uploading';

-- processing_jobs: fast worker claiming & expired lease recovery
CREATE INDEX processing_jobs_queue_idx
  ON public.processing_jobs (status, next_retry_at, locked_at)
  WHERE status IN ('pending', 'running');

-- transcript_segments: fast timestamp seek
CREATE INDEX transcript_segments_recording_start_ms_idx
  ON public.transcript_segments (recording_id, start_ms);

-- topics: hierarchy traversal & parent composite FK support
CREATE INDEX topics_recording_parent_order_idx
  ON public.topics (recording_id, parent_topic_id, order_index);

-- knowledge_items: topic grouping, composite FK support, & item_type filtering
CREATE INDEX knowledge_items_recording_topic_idx
  ON public.knowledge_items (recording_id, topic_id);

CREATE INDEX knowledge_items_recording_type_idx
  ON public.knowledge_items (recording_id, item_type);

-- evidence_links: prevent duplicate links per target/segment
CREATE UNIQUE INDEX evidence_links_topic_segment_uidx
  ON public.evidence_links (topic_id, transcript_segment_id)
  WHERE topic_id IS NOT NULL;

CREATE UNIQUE INDEX evidence_links_item_segment_uidx
  ON public.evidence_links (knowledge_item_id, transcript_segment_id)
  WHERE knowledge_item_id IS NOT NULL;

-- evidence_links: non-partial composite FK & reverse lookup indexes
CREATE INDEX evidence_links_recording_segment_idx
  ON public.evidence_links (recording_id, transcript_segment_id);

CREATE INDEX evidence_links_recording_topic_idx
  ON public.evidence_links (recording_id, topic_id);

CREATE INDEX evidence_links_recording_item_idx
  ON public.evidence_links (recording_id, knowledge_item_id);

-- qa_messages: ordered conversation history & user FK support
CREATE INDEX qa_messages_recording_created_at_idx
  ON public.qa_messages (recording_id, created_at ASC);

CREATE INDEX qa_messages_recording_user_idx
  ON public.qa_messages (recording_id, user_id);

CREATE INDEX qa_messages_user_id_idx
  ON public.qa_messages (user_id);

-- qa_message_evidence: composite FK & citation lookup indexes
CREATE INDEX qa_message_evidence_recording_message_idx
  ON public.qa_message_evidence (recording_id, qa_message_id);

CREATE INDEX qa_message_evidence_recording_segment_idx
  ON public.qa_message_evidence (recording_id, transcript_segment_id);

-- api_usage_logs: FK support & time-series observability queries
CREATE INDEX api_usage_logs_recording_id_idx
  ON public.api_usage_logs (recording_id);

CREATE INDEX api_usage_logs_job_id_idx
  ON public.api_usage_logs (job_id);

CREATE INDEX api_usage_logs_created_at_idx
  ON public.api_usage_logs (created_at DESC);
