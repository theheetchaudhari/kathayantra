import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const mockWsInstance = {
  listeners: {},
  on: vi.fn((event, cb) => {
    mockWsInstance.listeners[event] = cb;
  }),
  un: vi.fn((event) => {
    delete mockWsInstance.listeners[event];
  }),
  load: vi.fn(() => Promise.resolve()),
  destroy: vi.fn(),
  setTime: vi.fn(),
  getDuration: vi.fn(() => 120),
  getCurrentTime: vi.fn(() => 10),
  play: vi.fn(() => Promise.resolve()),
  pause: vi.fn(),
  playPause: vi.fn(),
  setMuted: vi.fn(),
  setPlaybackRate: vi.fn(),
};

vi.mock('wavesurfer.js', () => ({
  default: {
    create: vi.fn(() => mockWsInstance),
  },
}));

import { AudioPlayer } from '../components/workspace/AudioPlayer.jsx';
import { KnowledgePanel } from '../components/workspace/KnowledgePanel.jsx';
import { TranscriptViewer } from '../components/workspace/TranscriptViewer.jsx';
import { ProcessingTimeline } from '../components/recordings/ProcessingTimeline.jsx';
import { useWorkspaceStore } from '../stores/workspaceStore.js';

const sampleSegments = [
  {
    id: '11111111-1111-4111-8111-111111111111',
    segment_index: 0,
    speaker_label: 'speaker_0',
    start_ms: 0,
    end_ms: 5000,
    text: 'नमस्ते, आज हम सिस्टम डिज़ाइन की बात करेंगे।',
    language: 'hi-IN',
  },
  {
    id: '22222222-2222-4222-8222-222222222222',
    segment_index: 1,
    speaker_label: 'speaker_1',
    start_ms: 12500,
    end_ms: 18000,
    text: 'We chose PostgreSQL SKIP LOCKED for the queue.',
    language: 'en-IN',
  },
];

const sampleKnowledge = {
  recording_id: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
  status: 'completed',
  overview: 'Architecture overview covering job queues.',
  topics: [
    {
      id: 't1111111-1111-4111-8111-111111111111',
      parent_topic_id: null,
      title: 'Backend Design',
      summary: 'Core backend decisions',
      order_index: 0,
      evidence: [],
      knowledge_items: [],
      children: [
        {
          id: 't2222222-2222-4222-8222-222222222222',
          parent_topic_id: 't1111111-1111-4111-8111-111111111111',
          title: 'Job Queue',
          summary: 'Queue internals',
          order_index: 0,
          evidence: [],
          knowledge_items: [
            {
              id: 'i1111111-1111-4111-8111-111111111111',
              topic_id: 't2222222-2222-4222-8222-222222222222',
              item_type: 'decision',
              content: 'Use PostgreSQL SKIP LOCKED.',
              confidence: 0.94,
              evidence: [
                {
                  transcript_segment_id: sampleSegments[1].id,
                  segment_index: 1,
                  start_ms: 12500,
                  end_ms: 18000,
                  speaker_label: 'speaker_1',
                  text: sampleSegments[1].text,
                  language: 'en-IN',
                },
              ],
            },
          ],
          children: [],
        },
      ],
    },
  ],
  knowledge_items: [
    {
      id: 'i1111111-1111-4111-8111-111111111111',
      topic_id: 't2222222-2222-4222-8222-222222222222',
      item_type: 'decision',
      content: 'Use PostgreSQL SKIP LOCKED.',
      confidence: 0.94,
      evidence: [
        {
          transcript_segment_id: sampleSegments[1].id,
          segment_index: 1,
          start_ms: 12500,
          end_ms: 18000,
          speaker_label: 'speaker_1',
          text: sampleSegments[1].text,
          language: 'en-IN',
        },
      ],
    },
    {
      id: 'i2222222-2222-4222-8222-222222222222',
      topic_id: null,
      item_type: 'action_item',
      content: 'Write Phase 7 tests.',
      confidence: 0.85,
      evidence: [],
    },
  ],
  unassigned_items: [],
  counts: {
    topics: 2,
    knowledge_items: 2,
    fact: 0,
    decision: 1,
    question: 0,
    action_item: 1,
    evidence_links: 1,
  },
};

describe('Workspace components & audio synchronization', () => {
  beforeEach(() => {
    useWorkspaceStore.getState().resetWorkspace();
    mockWsInstance.listeners = {};
    vi.clearAllMocks();
  });

  it('renders topic hierarchy, filters items, and dispatches authoritative seek on evidence click', async () => {
    const user = userEvent.setup();
    render(<KnowledgePanel knowledge={sampleKnowledge} />);

    expect(screen.getByText('Architecture overview covering job queues.')).toBeInTheDocument();
    expect(screen.getByText('Backend Design')).toBeInTheDocument();
    expect(screen.getByText('Job Queue')).toBeInTheDocument();
    expect(screen.getByText('Use PostgreSQL SKIP LOCKED.')).toBeInTheDocument();
    expect(screen.getByText('Write Phase 7 tests.')).toBeInTheDocument();

    // Filter to Decisions only
    await user.click(screen.getByRole('button', { name: /Decisions/i }));
    expect(screen.getByText('Use PostgreSQL SKIP LOCKED.')).toBeInTheDocument();
    expect(screen.queryByText('Write Phase 7 tests.')).not.toBeInTheDocument();

    // Click evidence timestamp pill
    await user.click(screen.getByRole('button', { name: /0:12/ }));
    const seek = useWorkspaceStore.getState().pendingSeekRequest;
    expect(seek).toMatchObject({
      timeMs: 12500,
      autoPlay: true,
      segmentId: sampleSegments[1].id,
      segmentIndex: 1,
    });
  });

  it('renders Unicode/Indic transcript and highlights active segment during playback', () => {
    render(
      <TranscriptViewer
        transcriptData={{ items: sampleSegments, total: 2, limit: 50, offset: 0 }}
      />
    );

    expect(screen.getByText(sampleSegments[0].text)).toBeInTheDocument();
    expect(screen.getByText(sampleSegments[1].text)).toBeInTheDocument();

    act(() => {
      useWorkspaceStore.getState().setActiveAudioState(13000, sampleSegments[1].id);
    });

    const activeRow = document.querySelector(`[data-segment-id="${sampleSegments[1].id}"]`);
    expect(activeRow).toHaveAttribute('data-active', 'true');
  });

  it('destroys WaveSurfer on unmount, seeks accurately, and auto-refreshes once on error', () => {
    const onRefreshUrl = vi.fn();
    const { unmount } = render(
      <AudioPlayer
        audioUrl="https://example.supabase.co/signed.mp3?token=abc"
        onRefreshUrl={onRefreshUrl}
        segments={sampleSegments}
      />
    );

    expect(mockWsInstance.load).toHaveBeenCalledWith(
      'https://example.supabase.co/signed.mp3?token=abc'
    );

    act(() => {
      mockWsInstance.listeners.ready();
      useWorkspaceStore.getState().requestSeek({
        timeMs: 12500,
        autoPlay: true,
        segmentId: sampleSegments[1].id,
      });
    });

    expect(mockWsInstance.setTime).toHaveBeenCalledWith(12.5);
    expect(mockWsInstance.play).toHaveBeenCalledTimes(1);

    // First error triggers one automatic refresh; second error surfaces visible error state
    act(() => {
      mockWsInstance.listeners.error(new Error('403'));
    });
    expect(onRefreshUrl).toHaveBeenCalledTimes(1);

    act(() => {
      mockWsInstance.listeners.error(new Error('403'));
    });
    expect(onRefreshUrl).toHaveBeenCalledTimes(1);
    expect(
      screen.getByText(/Audio could not be loaded/i)
    ).toBeInTheDocument();

    unmount();
    expect(mockWsInstance.destroy).toHaveBeenCalledTimes(1);
  });

  it('preserves authoritative target segmentId across pagination and reloads on manual refresh with same URL', async () => {
    const user = userEvent.setup();
    const onRefreshUrl = vi.fn();
    render(
      <AudioPlayer
        audioUrl="https://example.supabase.co/signed.mp3?token=same"
        onRefreshUrl={onRefreshUrl}
        segments={sampleSegments}
      />
    );

    const page2SegmentId = '33333333-3333-4333-8333-333333333333';
    act(() => {
      mockWsInstance.listeners.ready();
      useWorkspaceStore.getState().requestSeek({
        timeMs: 104000,
        autoPlay: true,
        segmentId: page2SegmentId,
        segmentIndex: 52,
      });
    });

    expect(useWorkspaceStore.getState().activeSegmentId).toBe(page2SegmentId);

    // Even if WaveSurfer emits seeking for the same timestamp while page 1 is still loaded,
    // the authoritative target segmentId must not be overwritten by page 1's last segment.
    act(() => {
      mockWsInstance.listeners.seeking(104.0);
    });
    expect(useWorkspaceStore.getState().activeSegmentId).toBe(page2SegmentId);

    // Trigger error twice so Reload audio button appears, then click Reload audio.
    act(() => {
      mockWsInstance.listeners.error(new Error('403'));
      mockWsInstance.listeners.error(new Error('403'));
    });
    const loadCallsBefore = mockWsInstance.load.mock.calls.length;
    await user.click(screen.getByRole('button', { name: /Reload audio/i }));
    expect(onRefreshUrl).toHaveBeenCalledTimes(2);
    expect(mockWsInstance.load.mock.calls.length).toBe(loadCallsBefore + 1);
  });

  it('scrolls selected evidence segment into view even when audio auto-scroll is off', () => {
    const scrollIntoView = vi.fn();
    const originalScrollIntoView = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = scrollIntoView;
    try {
      act(() => {
        useWorkspaceStore.getState().setAutoScrollTranscript(false);
      });
      render(
        <TranscriptViewer
          transcriptData={{ items: sampleSegments, total: 2, limit: 50, offset: 0 }}
        />
      );
      act(() => {
        useWorkspaceStore.getState().selectSegment(sampleSegments[1].id, 'item:1:seg:2');
      });
      expect(scrollIntoView).toHaveBeenCalled();
    } finally {
      Element.prototype.scrollIntoView = originalScrollIntoView;
    }
  });

  it('renders ordered processing stages and triggers safe retry', async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    render(
      <ProcessingTimeline
        statusData={{
          recording_id: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
          status: 'failed',
          current_stage: 'extraction',
          progress_percent: 40,
          completed_stages: 2,
          total_stages: 5,
          can_retry: true,
          retryable_stage: 'extraction',
          error_message: 'Rate limit exceeded.',
          updated_at: '2026-12-27T10:00:00Z',
          stages: [
            { stage: 'transcription', status: 'completed', attempts: 1, max_attempts: 3 },
            { stage: 'chunking', status: 'completed', attempts: 1, max_attempts: 3 },
            { stage: 'extraction', status: 'failed', attempts: 3, max_attempts: 3 },
            { stage: 'merging', status: 'not_started', attempts: 0, max_attempts: 0 },
            { stage: 'validation', status: 'not_started', attempts: 0, max_attempts: 0 },
          ],
        }}
        onRetry={onRetry}
      />
    );

    const retryBtn = screen.getByRole('button', { name: /Retry extraction/i });
    await user.click(retryBtn);
    expect(onRetry).toHaveBeenCalledWith('extraction');
  });
});
