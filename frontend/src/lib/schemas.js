import { z } from 'zod';

export const recordingStatusSchema = z.enum([
  'uploading',
  'queued',
  'processing',
  'completed',
  'failed',
]);

export const jobStageSchema = z.enum([
  'transcription',
  'chunking',
  'extraction',
  'merging',
  'validation',
]);

export const jobStatusSchema = z.enum([
  'pending',
  'running',
  'completed',
  'failed',
]);

export const stageStatusSchema = z.enum([
  'pending',
  'running',
  'completed',
  'failed',
  'not_started',
]);

export const knowledgeItemTypeSchema = z.enum([
  'fact',
  'decision',
  'question',
  'action_item',
]);

export const errorEnvelopeSchema = z.object({
  error: z.object({
    code: z.string(),
    message: z.string(),
    details: z.unknown().nullable().optional(),
  }),
});

export const recordingSchema = z.object({
  id: z.string().uuid(),
  title: z.string(),
  overview: z.string().nullable().optional(),
  storage_path: z.string().optional(),
  original_filename: z.string(),
  mime_type: z.string(),
  file_size_bytes: z.number().int().nullable().optional(),
  duration_seconds: z.number().int().nullable().optional(),
  detected_language: z.string().nullable().optional(),
  status: recordingStatusSchema,
  error_message: z.string().nullable().optional(),
  created_at: z.string(),
  updated_at: z.string(),
});

export const uploadInstructionsSchema = z.object({
  bucket: z.string(),
  path: z.string(),
  upload_url: z.string().url(),
  token: z.string(),
  method: z.literal('PUT').default('PUT'),
  content_type: z.string(),
  max_file_size_bytes: z.number().int().positive(),
});

export const createRecordingResponseSchema = z.object({
  recording: recordingSchema,
  upload: uploadInstructionsSchema,
});

export const recordingListSchema = z.object({
  items: z.array(recordingSchema),
  total: z.number().int().nonnegative(),
  limit: z.number().int().positive(),
  offset: z.number().int().nonnegative(),
});

export const processingJobSummarySchema = z.object({
  id: z.string().uuid(),
  recording_id: z.string().uuid(),
  stage: jobStageSchema,
  status: jobStatusSchema,
  attempts: z.number().int().nonnegative(),
  max_attempts: z.number().int().positive(),
  next_retry_at: z.string().nullable().optional(),
  error_message: z.string().nullable().optional(),
  started_at: z.string().nullable().optional(),
  completed_at: z.string().nullable().optional(),
  created_at: z.string(),
  updated_at: z.string(),
});

export const completeUploadResponseSchema = z.object({
  recording: recordingSchema,
  job: processingJobSummarySchema,
  already_completed: z.boolean().default(false),
});

export const audioUrlResponseSchema = z.object({
  recording_id: z.string().uuid(),
  url: z.string().url(),
  expires_in_seconds: z.number().int().positive(),
  expires_at: z.string(),
});

export const stageStatusSummarySchema = z.object({
  stage: jobStageSchema,
  status: stageStatusSchema,
  attempts: z.number().int().nonnegative().default(0),
  max_attempts: z.number().int().nonnegative().default(0),
  next_retry_at: z.string().nullable().optional(),
  error_message: z.string().nullable().optional(),
  started_at: z.string().nullable().optional(),
  completed_at: z.string().nullable().optional(),
  updated_at: z.string().nullable().optional(),
});

export const recordingStatusResponseSchema = z.object({
  recording_id: z.string().uuid(),
  status: recordingStatusSchema,
  current_stage: jobStageSchema.nullable().optional(),
  progress_percent: z.number().int().min(0).max(100),
  completed_stages: z.number().int().nonnegative(),
  total_stages: z.number().int().positive(),
  can_retry: z.boolean().default(false),
  retryable_stage: jobStageSchema.nullable().optional(),
  error_message: z.string().nullable().optional(),
  stages: z.array(stageStatusSummarySchema),
  updated_at: z.string(),
});

export const retryRecordingResponseSchema = z.object({
  recording: recordingSchema,
  job: processingJobSummarySchema,
  retried_stage: jobStageSchema,
});

export const transcriptSegmentSchema = z.object({
  id: z.string().uuid(),
  segment_index: z.number().int().nonnegative(),
  speaker_label: z.string().nullable().optional(),
  start_ms: z.number().int().nonnegative(),
  end_ms: z.number().int().nonnegative(),
  text: z.string(),
  language: z.string().nullable().optional(),
});

export const transcriptListSchema = z.object({
  items: z.array(transcriptSegmentSchema),
  total: z.number().int().nonnegative(),
  limit: z.number().int().positive(),
  offset: z.number().int().nonnegative(),
});

export const evidenceReferenceSchema = z.object({
  transcript_segment_id: z.string().uuid(),
  segment_index: z.number().int().nonnegative(),
  start_ms: z.number().int().nonnegative(),
  end_ms: z.number().int().nonnegative(),
  speaker_label: z.string().nullable().optional(),
  text: z.string(),
  language: z.string().nullable().optional(),
});

export const knowledgeItemSchema = z.object({
  id: z.string().uuid(),
  topic_id: z.string().uuid().nullable().optional(),
  item_type: knowledgeItemTypeSchema,
  content: z.string(),
  confidence: z.number().min(0).max(1).nullable().optional(),
  evidence: z.array(evidenceReferenceSchema).default([]),
});

export const topicNodeSchema = z.lazy(() =>
  z.object({
    id: z.string().uuid(),
    parent_topic_id: z.string().uuid().nullable().optional(),
    title: z.string(),
    summary: z.string().nullable().optional(),
    order_index: z.number().int().nonnegative(),
    evidence: z.array(evidenceReferenceSchema).default([]),
    knowledge_items: z.array(knowledgeItemSchema).default([]),
    children: z.array(topicNodeSchema).default([]),
  })
);

export const knowledgeCountsSchema = z.object({
  topics: z.number().int().nonnegative().default(0),
  knowledge_items: z.number().int().nonnegative().default(0),
  fact: z.number().int().nonnegative().default(0),
  decision: z.number().int().nonnegative().default(0),
  question: z.number().int().nonnegative().default(0),
  action_item: z.number().int().nonnegative().default(0),
  evidence_links: z.number().int().nonnegative().default(0),
});

export const knowledgeResponseSchema = z.object({
  recording_id: z.string().uuid(),
  status: recordingStatusSchema,
  detected_language: z.string().nullable().optional(),
  overview: z.string().nullable().optional(),
  topics: z.array(topicNodeSchema).default([]),
  knowledge_items: z.array(knowledgeItemSchema).default([]),
  unassigned_items: z.array(knowledgeItemSchema).default([]),
  counts: knowledgeCountsSchema.default({
    topics: 0,
    knowledge_items: 0,
    fact: 0,
    decision: 0,
    question: 0,
    action_item: 0,
    evidence_links: 0,
  }),
});
