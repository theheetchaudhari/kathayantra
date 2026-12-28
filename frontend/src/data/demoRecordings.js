// Static, read-only preloaded sample dataset for the public Kathayantra demo.
// Strictly isolated from authenticated Supabase queries, backend API calls,
// and React Query user caches. Zero Sarvam API calls occur when viewing demos.
//
// Audio file: /demo/architecture-review-demo.wav (2:10 two-speaker synthesized
// sample recording whose segment timestamps were measured directly from PCM frames).

const DEMO_1_ID = 'demo-architecture-review';

const demo1Segments = [
  {
    id: 'd1000000-0000-4000-8000-000000000001',
    segment_index: 0,
    speaker_label: 'Speaker 1',
    start_ms: 0,
    end_ms: 12965,
    language: 'en-US',
    text: "Let's review the architecture for our audio knowledge pipeline before we lock the milestone. Right now recordings can run up to thirty minutes, with MP3, WAV, and M4A uploads.",
  },
  {
    id: 'd1000000-0000-4000-8000-000000000002',
    segment_index: 1,
    speaker_label: 'Speaker 2',
    start_ms: 13385,
    end_ms: 26214,
    language: 'en-US',
    text: 'Agreed. The non-negotiable rule is keeping original audio in private Supabase Storage and uploading directly from the browser via short-lived signed URLs so large files never proxy through FastAPI.',
  },
  {
    id: 'd1000000-0000-4000-8000-000000000003',
    segment_index: 2,
    speaker_label: 'Speaker 1',
    start_ms: 26634,
    end_ms: 36910,
    language: 'en-US',
    text: 'Good. After the upload completes, what happens to the background job queue? Should we keep it inside PostgreSQL or add Redis now?',
  },
  {
    id: 'd1000000-0000-4000-8000-000000000004',
    segment_index: 3,
    speaker_label: 'Speaker 2',
    start_ms: 37330,
    end_ms: 48479,
    language: 'en-US',
    text: "Let's stay on PostgreSQL with FOR UPDATE SKIP LOCKED and lease recovery. It avoids extra infrastructure for the MVP while staying safe across concurrent workers.",
  },
  {
    id: 'd1000000-0000-4000-8000-000000000005',
    segment_index: 4,
    speaker_label: 'Speaker 1',
    start_ms: 48899,
    end_ms: 56120,
    language: 'en-US',
    text: 'Makes sense. What about reliability when a long recording hits a transient error halfway through extraction?',
  },
  {
    id: 'd1000000-0000-4000-8000-000000000006',
    segment_index: 5,
    speaker_label: 'Speaker 2',
    start_ms: 56540,
    end_ms: 71264,
    language: 'en-US',
    text: 'We should split processing into five explicit stages: transcription, chunking, extraction, merging, and validation. That way a retry only reruns the failed stage and preserves cached outputs.',
  },
  {
    id: 'd1000000-0000-4000-8000-000000000007',
    segment_index: 6,
    speaker_label: 'Speaker 1',
    start_ms: 71684,
    end_ms: 77406,
    language: 'en-US',
    text: "How do we guarantee the extracted topics and decisions don't invent quotes or timestamps?",
  },
  {
    id: 'd1000000-0000-4000-8000-000000000008',
    segment_index: 7,
    speaker_label: 'Speaker 2',
    start_ms: 77826,
    end_ms: 92049,
    language: 'en-US',
    text: 'The transcript stays the single source of truth. Every extracted item must return segment IDs, and the backend validates those IDs against the database before resolving authoritative timestamps and speaker labels.',
  },
  {
    id: 'd1000000-0000-4000-8000-000000000009',
    segment_index: 8,
    speaker_label: 'Speaker 1',
    start_ms: 92469,
    end_ms: 100259,
    language: 'en-US',
    text: 'Wait—should we enable diarization hints for regional languages right away, or wait until we benchmark five-minute recordings?',
  },
  {
    id: 'd1000000-0000-4000-8000-000000000010',
    segment_index: 9,
    speaker_label: 'Speaker 2',
    start_ms: 100679,
    end_ms: 110449,
    language: 'en-US',
    text: "That's still an open question. Let's benchmark a five-minute mixed-language recording first before claiming regional accuracy or forcing language codes.",
  },
  {
    id: 'd1000000-0000-4000-8000-000000000011',
    segment_index: 10,
    speaker_label: 'Speaker 1',
    start_ms: 110869,
    end_ms: 118430,
    language: 'en-US',
    text: "Okay. For the next sprint, I'll prepare the five-minute benchmark clip and document the retry policy.",
  },
  {
    id: 'd1000000-0000-4000-8000-000000000012',
    segment_index: 11,
    speaker_label: 'Speaker 2',
    start_ms: 118850,
    end_ms: 130264,
    language: 'en-US',
    text: "And I'll finalize the Row Level Security verification tests so every user's recordings stay strictly isolated, plus keep the public demo completely read-only with static sample data.",
  },
];

function toEvidence(segment) {
  return {
    transcript_segment_id: segment.id,
    segment_index: segment.segment_index,
    start_ms: segment.start_ms,
    end_ms: segment.end_ms,
    speaker_label: segment.speaker_label,
    text: segment.text,
    language: segment.language,
  };
}

const demo1Items = [
  {
    id: 'd1i00000-0000-4000-8000-000000000001',
    topic_id: 'd1t00000-0000-4000-8000-000000000011',
    item_type: 'fact',
    content:
      'Supported uploads cover MP3, WAV, and M4A recordings up to 30 minutes in duration.',
    confidence: 0.96,
    evidence: [toEvidence(demo1Segments[0])],
  },
  {
    id: 'd1i00000-0000-4000-8000-000000000002',
    topic_id: 'd1t00000-0000-4000-8000-000000000011',
    item_type: 'decision',
    content:
      'Keep original audio files in private Supabase Storage and upload directly from the browser using short-lived signed URLs instead of proxying through FastAPI.',
    confidence: 0.95,
    evidence: [toEvidence(demo1Segments[1])],
  },
  {
    id: 'd1i00000-0000-4000-8000-000000000003',
    topic_id: 'd1t00000-0000-4000-8000-000000000012',
    item_type: 'decision',
    content:
      'Use a PostgreSQL-backed job queue with FOR UPDATE SKIP LOCKED and lease recovery rather than introducing Redis for the MVP.',
    confidence: 0.94,
    evidence: [toEvidence(demo1Segments[2]), toEvidence(demo1Segments[3])],
  },
  {
    id: 'd1i00000-0000-4000-8000-000000000004',
    topic_id: 'd1t00000-0000-4000-8000-000000000021',
    item_type: 'decision',
    content:
      'Split asynchronous processing into five explicit stages—transcription, chunking, extraction, merging, and validation—so retries rerun only the failed stage and preserve cached outputs.',
    confidence: 0.95,
    evidence: [toEvidence(demo1Segments[5])],
  },
  {
    id: 'd1i00000-0000-4000-8000-000000000005',
    topic_id: 'd1t00000-0000-4000-8000-000000000022',
    item_type: 'fact',
    content:
      'Every extracted item references database-validated transcript segment IDs so timestamps and speaker labels come from stored transcript records rather than model output.',
    confidence: 0.97,
    evidence: [toEvidence(demo1Segments[6]), toEvidence(demo1Segments[7])],
  },
  {
    id: 'd1i00000-0000-4000-8000-000000000006',
    topic_id: 'd1t00000-0000-4000-8000-000000000031',
    item_type: 'question',
    content:
      'Should diarization hints for regional languages be enabled immediately or held until a five-minute mixed-language recording is benchmarked?',
    confidence: 0.92,
    evidence: [toEvidence(demo1Segments[8]), toEvidence(demo1Segments[9])],
  },
  {
    id: 'd1i00000-0000-4000-8000-000000000007',
    topic_id: 'd1t00000-0000-4000-8000-000000000032',
    item_type: 'action_item',
    content:
      'Prepare the five-minute mixed-language benchmark clip and document the stage-level retry policy.',
    confidence: 0.93,
    evidence: [toEvidence(demo1Segments[10])],
  },
  {
    id: 'd1i00000-0000-4000-8000-000000000008',
    topic_id: 'd1t00000-0000-4000-8000-000000000032',
    item_type: 'action_item',
    content:
      'Finalize Row Level Security verification tests for tenant isolation and keep the public demo read-only on static sample data.',
    confidence: 0.95,
    evidence: [toEvidence(demo1Segments[11])],
  },
];

const demo1Topics = [
  {
    id: 'd1t00000-0000-4000-8000-000000000001',
    parent_topic_id: null,
    title: 'Audio Ingestion & Queue Architecture',
    summary:
      'Direct private Storage upload rules, supported formats, and keeping the MVP queue inside PostgreSQL.',
    order_index: 0,
    evidence: [toEvidence(demo1Segments[0]), toEvidence(demo1Segments[1])],
    knowledge_items: [],
    children: [
      {
        id: 'd1t00000-0000-4000-8000-000000000011',
        parent_topic_id: 'd1t00000-0000-4000-8000-000000000001',
        title: 'Private Storage & Signed Uploads',
        summary: 'Format limits (MP3, WAV, M4A) and browser-to-Storage upload flow.',
        order_index: 0,
        evidence: [toEvidence(demo1Segments[0]), toEvidence(demo1Segments[1])],
        knowledge_items: [demo1Items[0], demo1Items[1]],
        children: [],
      },
      {
        id: 'd1t00000-0000-4000-8000-000000000012',
        parent_topic_id: 'd1t00000-0000-4000-8000-000000000001',
        title: 'PostgreSQL Job Queue',
        summary: 'Using FOR UPDATE SKIP LOCKED and lease recovery without Redis.',
        order_index: 1,
        evidence: [toEvidence(demo1Segments[3])],
        knowledge_items: [demo1Items[2]],
        children: [],
      },
    ],
  },
  {
    id: 'd1t00000-0000-4000-8000-000000000002',
    parent_topic_id: null,
    title: 'Pipeline Reliability & Evidence Grounding',
    summary:
      'Stage-based retry isolation and verifying every extracted claim against real transcript segment IDs.',
    order_index: 1,
    evidence: [toEvidence(demo1Segments[5]), toEvidence(demo1Segments[7])],
    knowledge_items: [],
    children: [
      {
        id: 'd1t00000-0000-4000-8000-000000000021',
        parent_topic_id: 'd1t00000-0000-4000-8000-000000000002',
        title: 'Five-Stage Processing & Retries',
        summary: 'Transcription, chunking, extraction, merging, and validation stages.',
        order_index: 0,
        evidence: [toEvidence(demo1Segments[5])],
        knowledge_items: [demo1Items[3]],
        children: [],
      },
      {
        id: 'd1t00000-0000-4000-8000-000000000022',
        parent_topic_id: 'd1t00000-0000-4000-8000-000000000002',
        title: 'Transcript as Source of Truth',
        summary: 'Deterministic ID validation before resolving timestamps and speakers.',
        order_index: 1,
        evidence: [toEvidence(demo1Segments[7])],
        knowledge_items: [demo1Items[4]],
        children: [],
      },
    ],
  },
  {
    id: 'd1t00000-0000-4000-8000-000000000003',
    parent_topic_id: null,
    title: 'Open Questions & Next Sprint',
    summary:
      'Regional-language diarization benchmarking and upcoming engineering action items.',
    order_index: 2,
    evidence: [toEvidence(demo1Segments[8]), toEvidence(demo1Segments[10])],
    knowledge_items: [],
    children: [
      {
        id: 'd1t00000-0000-4000-8000-000000000031',
        parent_topic_id: 'd1t00000-0000-4000-8000-000000000003',
        title: 'Regional Diarization Evaluation',
        summary: 'Hold language-code forcing until a 5-minute mixed-language benchmark runs.',
        order_index: 0,
        evidence: [toEvidence(demo1Segments[8]), toEvidence(demo1Segments[9])],
        knowledge_items: [demo1Items[5]],
        children: [],
      },
      {
        id: 'd1t00000-0000-4000-8000-000000000032',
        parent_topic_id: 'd1t00000-0000-4000-8000-000000000003',
        title: 'Sprint Follow-Ups',
        summary: 'Benchmark clip, retry policy docs, RLS checks, and static demo guardrails.',
        order_index: 1,
        evidence: [toEvidence(demo1Segments[10]), toEvidence(demo1Segments[11])],
        knowledge_items: [demo1Items[6], demo1Items[7]],
        children: [],
      },
    ],
  },
];

export const DEMO_RECORDINGS = [
  {
    id: DEMO_1_ID,
    title: 'Audio Pipeline Architecture Review',
    subtitle: 'Two-speaker technical review · Prepared demo recording',
    category: 'Technical discussion',
    sampleNote:
      'Synthesized two-speaker sample audio generated locally with frame-exact timestamps. Precomputed and read-only — no live AI calls run when you open it.',
    audioUrl: '/demo/architecture-review-demo.wav',
    recording: {
      id: DEMO_1_ID,
      title: 'Audio Pipeline Architecture Review',
      overview:
        'A concise engineering review covering private signed-URL uploads, keeping the job queue in PostgreSQL with SKIP LOCKED, structuring five retryable pipeline stages, validating every extracted knowledge item against real transcript segment IDs, and deferring regional diarization defaults until a five-minute benchmark completes.',
      original_filename: 'architecture-review-demo.wav',
      mime_type: 'audio/wav',
      file_size_bytes: 2872367,
      duration_seconds: 130,
      detected_language: 'en-US',
      status: 'completed',
      created_at: '2026-12-28T10:00:00Z',
      updated_at: '2026-12-28T10:00:00Z',
    },
    transcript: {
      items: demo1Segments,
      total: demo1Segments.length,
      limit: 50,
      offset: 0,
    },
    knowledge: {
      recording_id: DEMO_1_ID,
      status: 'completed',
      detected_language: 'en-US',
      overview:
        'A concise engineering review covering private signed-URL uploads, keeping the job queue in PostgreSQL with SKIP LOCKED, structuring five retryable pipeline stages, validating every extracted knowledge item against real transcript segment IDs, and deferring regional diarization defaults until a five-minute benchmark completes.',
      topics: demo1Topics,
      knowledge_items: demo1Items,
      unassigned_items: [],
      counts: {
        topics: 9,
        knowledge_items: demo1Items.length,
        fact: demo1Items.filter((i) => i.item_type === 'fact').length,
        decision: demo1Items.filter((i) => i.item_type === 'decision').length,
        question: demo1Items.filter((i) => i.item_type === 'question').length,
        action_item: demo1Items.filter((i) => i.item_type === 'action_item').length,
        evidence_links: demo1Items.reduce((sum, i) => sum + i.evidence.length, 0),
      },
    },
  },
];

export function getDemoRecordingById(demoId) {
  return DEMO_RECORDINGS.find((entry) => entry.id === demoId) || null;
}
