-- Kathayantra — Migration 001: Core Schema
-- Single source of truth for tables, primary keys, foreign keys, composite FKs,
-- unique constraints, CHECK constraints, and updated_at triggers.
--
-- Rollback (manual, only on non-production/empty DB):
--   DROP TABLE IF EXISTS public.api_usage_logs,
--                        public.qa_message_evidence,
--                        public.qa_messages,
--                        public.evidence_links,
--                        public.knowledge_items,
--                        public.topics,
--                        public.transcript_segments,
--                        public.processing_jobs,
--                        public.recordings;
--   DROP FUNCTION IF EXISTS public.set_updated_at();

CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS trigger
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$;

-- 1. recordings
CREATE TABLE public.recordings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  overview TEXT,
  storage_path TEXT NOT NULL,
  original_filename TEXT NOT NULL,
  mime_type TEXT NOT NULL,
  file_size_bytes BIGINT,
  duration_seconds INTEGER,
  detected_language TEXT,
  status TEXT NOT NULL DEFAULT 'uploading',
  error_message TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT recordings_storage_path_key UNIQUE (storage_path),
  CONSTRAINT recordings_id_user_id_key UNIQUE (id, user_id),
  CONSTRAINT recordings_title_nonempty_check CHECK (char_length(btrim(title)) > 0),
  CONSTRAINT recordings_original_filename_nonempty_check CHECK (char_length(btrim(original_filename)) > 0),
  CONSTRAINT recordings_mime_type_nonempty_check CHECK (char_length(btrim(mime_type)) > 0),
  CONSTRAINT recordings_file_size_bytes_check CHECK (file_size_bytes IS NULL OR file_size_bytes > 0),
  CONSTRAINT recordings_duration_seconds_check CHECK (
    duration_seconds IS NULL OR (duration_seconds > 0 AND duration_seconds <= 1800)
  ),
  CONSTRAINT recordings_status_check CHECK (
    status IN ('uploading', 'queued', 'processing', 'completed', 'failed')
  ),
  -- Enforce exact {user_id}/{recording_id}/{filename} layout without traversal segments
  CONSTRAINT recordings_storage_path_format_check CHECK (
    array_length(string_to_array(storage_path, '/'), 1) = 3
    AND split_part(storage_path, '/', 1) = user_id::text
    AND split_part(storage_path, '/', 2) = id::text
    AND char_length(btrim(split_part(storage_path, '/', 3))) > 0
    AND split_part(storage_path, '/', 3) NOT IN ('.', '..')
  )
);

CREATE TRIGGER recordings_set_updated_at
  BEFORE UPDATE ON public.recordings
  FOR EACH ROW
  EXECUTE FUNCTION public.set_updated_at();

-- 2. processing_jobs
CREATE TABLE public.processing_jobs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  recording_id UUID NOT NULL REFERENCES public.recordings(id) ON DELETE CASCADE,
  stage TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  attempts INTEGER NOT NULL DEFAULT 0,
  max_attempts INTEGER NOT NULL DEFAULT 3,
  locked_at TIMESTAMPTZ,
  locked_by TEXT,
  next_retry_at TIMESTAMPTZ,
  idempotency_key TEXT NOT NULL,
  prompt_version TEXT,
  model_name TEXT,
  payload JSONB,
  error_message TEXT,
  started_at TIMESTAMPTZ,
  completed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT processing_jobs_idempotency_key_key UNIQUE (idempotency_key),
  CONSTRAINT processing_jobs_recording_stage_key UNIQUE (recording_id, stage),
  CONSTRAINT processing_jobs_idempotency_key_nonempty_check CHECK (char_length(btrim(idempotency_key)) > 0),
  CONSTRAINT processing_jobs_stage_check CHECK (
    stage IN ('transcription', 'chunking', 'extraction', 'merging', 'validation')
  ),
  CONSTRAINT processing_jobs_status_check CHECK (
    status IN ('pending', 'running', 'completed', 'failed')
  ),
  CONSTRAINT processing_jobs_attempts_check CHECK (attempts >= 0),
  CONSTRAINT processing_jobs_max_attempts_check CHECK (max_attempts > 0),
  CONSTRAINT processing_jobs_completed_after_started_check CHECK (
    completed_at IS NULL OR started_at IS NULL OR completed_at >= started_at
  )
);

CREATE TRIGGER processing_jobs_set_updated_at
  BEFORE UPDATE ON public.processing_jobs
  FOR EACH ROW
  EXECUTE FUNCTION public.set_updated_at();

-- 3. transcript_segments
CREATE TABLE public.transcript_segments (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  recording_id UUID NOT NULL REFERENCES public.recordings(id) ON DELETE CASCADE,
  segment_index INTEGER NOT NULL,
  speaker_label TEXT,
  start_ms INTEGER NOT NULL,
  end_ms INTEGER NOT NULL,
  text TEXT NOT NULL,
  language TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT transcript_segments_recording_index_key UNIQUE (recording_id, segment_index),
  CONSTRAINT transcript_segments_recording_id_key UNIQUE (recording_id, id),
  CONSTRAINT transcript_segments_segment_index_check CHECK (segment_index >= 0),
  CONSTRAINT transcript_segments_start_ms_check CHECK (start_ms >= 0),
  CONSTRAINT transcript_segments_end_ms_check CHECK (end_ms >= start_ms)
);

-- 4. topics
CREATE TABLE public.topics (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  recording_id UUID NOT NULL REFERENCES public.recordings(id) ON DELETE CASCADE,
  parent_topic_id UUID,
  title TEXT NOT NULL,
  summary TEXT,
  order_index INTEGER NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT topics_recording_id_key UNIQUE (recording_id, id),
  CONSTRAINT topics_parent_same_recording_fkey
    FOREIGN KEY (recording_id, parent_topic_id)
    REFERENCES public.topics(recording_id, id)
    ON DELETE CASCADE,
  CONSTRAINT topics_title_nonempty_check CHECK (char_length(btrim(title)) > 0),
  CONSTRAINT topics_order_index_check CHECK (order_index >= 0),
  CONSTRAINT topics_no_self_parent_check CHECK (parent_topic_id IS NULL OR parent_topic_id <> id)
);

-- 5. knowledge_items
CREATE TABLE public.knowledge_items (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  recording_id UUID NOT NULL REFERENCES public.recordings(id) ON DELETE CASCADE,
  topic_id UUID,
  item_type TEXT NOT NULL,
  content TEXT NOT NULL,
  confidence NUMERIC(4, 3),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT knowledge_items_recording_id_key UNIQUE (recording_id, id),
  -- PostgreSQL 15+ column-list ON DELETE SET NULL keeps recording_id NOT NULL
  CONSTRAINT knowledge_items_topic_same_recording_fkey
    FOREIGN KEY (recording_id, topic_id)
    REFERENCES public.topics(recording_id, id)
    ON DELETE SET NULL (topic_id),
  CONSTRAINT knowledge_items_item_type_check CHECK (
    item_type IN ('fact', 'decision', 'question', 'action_item')
  ),
  CONSTRAINT knowledge_items_content_nonempty_check CHECK (char_length(btrim(content)) > 0),
  CONSTRAINT knowledge_items_confidence_check CHECK (
    confidence IS NULL OR (confidence >= 0 AND confidence <= 1)
  )
);

-- 6. evidence_links
CREATE TABLE public.evidence_links (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  recording_id UUID NOT NULL REFERENCES public.recordings(id) ON DELETE CASCADE,
  topic_id UUID,
  knowledge_item_id UUID,
  transcript_segment_id UUID NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT evidence_links_exactly_one_target_check CHECK (
    (topic_id IS NOT NULL) <> (knowledge_item_id IS NOT NULL)
  ),
  CONSTRAINT evidence_links_segment_same_recording_fkey
    FOREIGN KEY (recording_id, transcript_segment_id)
    REFERENCES public.transcript_segments(recording_id, id)
    ON DELETE CASCADE,
  CONSTRAINT evidence_links_topic_same_recording_fkey
    FOREIGN KEY (recording_id, topic_id)
    REFERENCES public.topics(recording_id, id)
    ON DELETE CASCADE,
  CONSTRAINT evidence_links_item_same_recording_fkey
    FOREIGN KEY (recording_id, knowledge_item_id)
    REFERENCES public.knowledge_items(recording_id, id)
    ON DELETE CASCADE
);

-- 7. qa_messages
CREATE TABLE public.qa_messages (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  recording_id UUID NOT NULL REFERENCES public.recordings(id) ON DELETE CASCADE,
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  insufficient_evidence BOOLEAN NOT NULL DEFAULT false,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT qa_messages_recording_id_key UNIQUE (recording_id, id),
  CONSTRAINT qa_messages_recording_user_fkey
    FOREIGN KEY (recording_id, user_id)
    REFERENCES public.recordings(id, user_id)
    ON DELETE CASCADE,
  CONSTRAINT qa_messages_role_check CHECK (role IN ('user', 'assistant')),
  CONSTRAINT qa_messages_content_nonempty_check CHECK (char_length(btrim(content)) > 0)
);

-- 8. qa_message_evidence
CREATE TABLE public.qa_message_evidence (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  recording_id UUID NOT NULL REFERENCES public.recordings(id) ON DELETE CASCADE,
  qa_message_id UUID NOT NULL,
  transcript_segment_id UUID NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT qa_message_evidence_message_segment_key UNIQUE (qa_message_id, transcript_segment_id),
  CONSTRAINT qa_message_evidence_message_same_recording_fkey
    FOREIGN KEY (recording_id, qa_message_id)
    REFERENCES public.qa_messages(recording_id, id)
    ON DELETE CASCADE,
  CONSTRAINT qa_message_evidence_segment_same_recording_fkey
    FOREIGN KEY (recording_id, transcript_segment_id)
    REFERENCES public.transcript_segments(recording_id, id)
    ON DELETE CASCADE
);

-- 9. api_usage_logs
CREATE TABLE public.api_usage_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  recording_id UUID REFERENCES public.recordings(id) ON DELETE SET NULL,
  job_id UUID REFERENCES public.processing_jobs(id) ON DELETE SET NULL,
  provider TEXT NOT NULL DEFAULT 'sarvam',
  model TEXT NOT NULL,
  operation TEXT NOT NULL,
  input_tokens INTEGER,
  output_tokens INTEGER,
  audio_seconds INTEGER,
  status TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CONSTRAINT api_usage_logs_provider_nonempty_check CHECK (char_length(btrim(provider)) > 0),
  CONSTRAINT api_usage_logs_model_nonempty_check CHECK (char_length(btrim(model)) > 0),
  CONSTRAINT api_usage_logs_operation_nonempty_check CHECK (char_length(btrim(operation)) > 0),
  CONSTRAINT api_usage_logs_input_tokens_check CHECK (input_tokens IS NULL OR input_tokens >= 0),
  CONSTRAINT api_usage_logs_output_tokens_check CHECK (output_tokens IS NULL OR output_tokens >= 0),
  CONSTRAINT api_usage_logs_audio_seconds_check CHECK (audio_seconds IS NULL OR audio_seconds >= 0),
  CONSTRAINT api_usage_logs_status_check CHECK (status IN ('success', 'error'))
);
