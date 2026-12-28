import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  ChevronDown,
  ChevronUp,
  Clock,
  Globe,
  HardDrive,
  RefreshCw,
} from 'lucide-react';
import {
  useRecording,
  useRecordingAudioUrl,
  useRecordingKnowledge,
  useRecordingStatus,
  useRecordingTranscript,
  useRetryRecording,
} from '../hooks/useRecordings.js';
import {
  formatBytes,
  formatDateTime,
  formatDurationSeconds,
  isActiveProcessingStatus,
} from '../lib/format.js';
import { useWorkspaceStore } from '../stores/workspaceStore.js';
import { StatusBadge } from '../components/ui/Badge.jsx';
import { Button } from '../components/ui/Button.jsx';
import { ErrorBoundary } from '../components/ui/ErrorBoundary.jsx';
import { Spinner } from '../components/ui/Spinner.jsx';
import { ProcessingTimeline } from '../components/recordings/ProcessingTimeline.jsx';
import { AudioPlayer } from '../components/workspace/AudioPlayer.jsx';
import { KnowledgePanel } from '../components/workspace/KnowledgePanel.jsx';
import { TranscriptViewer } from '../components/workspace/TranscriptViewer.jsx';

const TRANSCRIPT_PAGE_SIZE = 50;

export function RecordingWorkspacePage() {
  const { recordingId } = useParams();
  return <RecordingWorkspaceContent key={recordingId} recordingId={recordingId} />;
}

function RecordingWorkspaceContent({ recordingId }) {
  const setActiveRecording = useWorkspaceStore((s) => s.setActiveRecording);

  const [transcriptOffset, setTranscriptOffset] = useState(0);
  const [mobileTab, setMobileTab] = useState('knowledge'); // 'knowledge' | 'transcript'
  const [showCompletedTimeline, setShowCompletedTimeline] = useState(false);
  const [retryError, setRetryError] = useState(null);

  useEffect(() => {
    setActiveRecording(recordingId || null);
  }, [recordingId, setActiveRecording]);

  const recordingQuery = useRecording(recordingId);
  const statusQuery = useRecordingStatus(recordingId, {
    enabled: Boolean(recordingId),
  });
  const recording = recordingQuery.data;
  const effectiveStatus = statusQuery.data?.status || recording?.status;

  // Refresh recording metadata once polling detects a terminal transition.
  useEffect(() => {
    const polledStatus = statusQuery.data?.status;
    if (
      (polledStatus === 'completed' || polledStatus === 'failed') &&
      recording &&
      recording.status !== polledStatus
    ) {
      recordingQuery.refetch();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusQuery.data?.status]);

  // Keep transcript pagination synced when an evidence chip targets another page.
  useEffect(() => {
    return useWorkspaceStore.subscribe((state, prevState) => {
      const nextSeek = state.pendingSeekRequest;
      if (
        !nextSeek ||
        nextSeek === prevState.pendingSeekRequest ||
        typeof nextSeek.segmentIndex !== 'number'
      ) {
        return;
      }
      const targetOffset =
        Math.floor(nextSeek.segmentIndex / TRANSCRIPT_PAGE_SIZE) *
        TRANSCRIPT_PAGE_SIZE;
      if (targetOffset >= 0) {
        setTranscriptOffset((current) =>
          current === targetOffset ? current : targetOffset
        );
      }
    });
  }, []);

  const isAudioAvailable = Boolean(
    effectiveStatus && effectiveStatus !== 'uploading'
  );
  const hasTranscriptReady =
    effectiveStatus === 'completed' ||
    (statusQuery.data?.stages || []).some(
      (s) => s.stage === 'transcription' && s.status === 'completed'
    );

  const audioUrlQuery = useRecordingAudioUrl(recordingId, {
    enabled: isAudioAvailable,
  });
  const transcriptQuery = useRecordingTranscript(recordingId, {
    limit: TRANSCRIPT_PAGE_SIZE,
    offset: transcriptOffset,
    enabled: hasTranscriptReady,
  });
  const knowledgeQuery = useRecordingKnowledge(recordingId, {
    enabled: effectiveStatus === 'completed',
  });
  const retryMutation = useRetryRecording();

  const handleRetry = async (stage) => {
    setRetryError(null);
    try {
      await retryMutation.mutateAsync({ recordingId, stage });
    } catch (err) {
      setRetryError(err?.message || 'Retry request failed.');
    }
  };

  if (recordingQuery.isLoading) {
    return (
      <div className="flex flex-1 items-center justify-center py-24">
        <Spinner size="lg" label="Loading recording..." />
      </div>
    );
  }

  if (recordingQuery.isError || !recording) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <AlertCircle className="h-9 w-9 text-danger mx-auto" aria-hidden="true" />
        <h1 className="mt-4 text-lg font-semibold text-ink">
          {recordingQuery.error?.status === 404
            ? 'Recording not found'
            : 'Unable to load recording'}
        </h1>
        <p className="mt-1.5 text-sm text-ink-secondary">
          {recordingQuery.error?.message ||
            'This recording may have been deleted or belongs to another account.'}
        </p>
        <Link
          to="/recordings"
          className="mt-6 inline-flex h-10 items-center gap-2 rounded-full bg-burnt-peach px-5 text-sm font-semibold text-brand-ink hover:bg-brand-hover transition-colors"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to recordings
        </Link>
      </div>
    );
  }

  const isProcessing = isActiveProcessingStatus(effectiveStatus);
  const shouldShowTimelineByDefault =
    effectiveStatus !== 'completed' || showCompletedTimeline;

  return (
    <div className="mx-auto w-full max-w-[1440px] flex-1 px-4 sm:px-6 py-5 space-y-4">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <Link
            to="/recordings"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink-secondary hover:text-brand-text transition-colors"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            All recordings
          </Link>
          <div className="mt-2 flex flex-wrap items-center gap-2.5">
            <h1 className="font-display text-3xl sm:text-4xl leading-none tracking-[-0.02em] text-ink truncate">
              {recording.title}
            </h1>
            <StatusBadge status={effectiveStatus} />
          </div>
          <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-muted tabular-nums">
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3.5 w-3.5" aria-hidden="true" />
              {formatDurationSeconds(recording.duration_seconds)}
            </span>
            <span className="inline-flex items-center gap-1">
              <HardDrive className="h-3.5 w-3.5" aria-hidden="true" />
              {formatBytes(recording.file_size_bytes)}
            </span>
            {recording.detected_language && (
              <span className="inline-flex items-center gap-1">
                <Globe className="h-3.5 w-3.5" aria-hidden="true" />
                {recording.detected_language}
              </span>
            )}
            <span>{formatDateTime(recording.created_at)}</span>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {effectiveStatus === 'completed' && statusQuery.data && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setShowCompletedTimeline((v) => !v)}
            >
              {showCompletedTimeline ? (
                <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              Pipeline
            </Button>
          )}
          <Button
            variant="secondary"
            size="sm"
            onClick={() => {
              recordingQuery.refetch();
              statusQuery.refetch();
              if (hasTranscriptReady) transcriptQuery.refetch();
              if (effectiveStatus === 'completed') knowledgeQuery.refetch();
            }}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Refresh
          </Button>
        </div>
      </div>

      {/* Processing pipeline status */}
      {shouldShowTimelineByDefault && statusQuery.data && (
        <ProcessingTimeline
          statusData={statusQuery.data}
          isRetrying={retryMutation.isPending}
          retryError={retryError}
          onRetry={handleRetry}
        />
      )}

      {/* Docked Audio Player */}
      {isAudioAvailable && (
        <ErrorBoundary title="Audio player unavailable">
          <AudioPlayer
            audioUrl={audioUrlQuery.data?.url || null}
            isFetchingUrl={audioUrlQuery.isFetching}
            urlError={audioUrlQuery.error?.message || null}
            onRefreshUrl={() => audioUrlQuery.refetch()}
            segments={transcriptQuery.data?.items || []}
            durationHintSeconds={recording.duration_seconds}
          />
        </ErrorBoundary>
      )}

      {/* Workspace Body */}
      {effectiveStatus === 'completed' || hasTranscriptReady ? (
        <>
          {/* Mobile pane toggle */}
          <div className="flex lg:hidden rounded-full border border-border bg-surface p-1 gap-1">
            <button
              type="button"
              onClick={() => setMobileTab('knowledge')}
              className={`flex-1 rounded-full py-2 text-xs font-semibold transition-colors cursor-pointer ${
                mobileTab === 'knowledge'
                  ? 'bg-mauve-bark text-canvas'
                  : 'text-ink-secondary hover:bg-surface-muted'
              }`}
            >
              Knowledge
            </button>
            <button
              type="button"
              onClick={() => setMobileTab('transcript')}
              className={`flex-1 rounded-full py-2 text-xs font-semibold transition-colors cursor-pointer ${
                mobileTab === 'transcript'
                  ? 'bg-mauve-bark text-canvas'
                  : 'text-ink-secondary hover:bg-surface-muted'
              }`}
            >
              Transcript
            </button>
          </div>

          <div className="grid gap-4 lg:grid-cols-[minmax(0,1.25fr)_minmax(340px,0.75fr)] items-start">
            <div className={mobileTab === 'knowledge' ? 'block' : 'hidden lg:block'}>
              <ErrorBoundary title="Knowledge Explorer error">
                {effectiveStatus !== 'completed' ? (
                  <div className="rounded-xl border border-border bg-surface p-10 text-center">
                    <Spinner size="md" label="Extracting knowledge..." />
                    <p className="mt-3 text-sm text-ink-secondary">
                      Knowledge extraction is still running. You can read and listen to the transcript alongside it.
                    </p>
                  </div>
                ) : knowledgeQuery.isLoading ? (
                  <div className="rounded-xl border border-border bg-surface p-16 text-center">
                    <Spinner size="md" label="Loading knowledge..." />
                  </div>
                ) : knowledgeQuery.isError ? (
                  <div className="rounded-xl border border-danger-border bg-surface p-8 text-center">
                    <p className="text-sm text-danger">
                      {knowledgeQuery.error?.message || 'Could not load knowledge.'}
                    </p>
                    <Button
                      variant="secondary"
                      size="sm"
                      className="mt-3"
                      onClick={() => knowledgeQuery.refetch()}
                    >
                      Try again
                    </Button>
                  </div>
                ) : (
                  <KnowledgePanel knowledge={knowledgeQuery.data} />
                )}
              </ErrorBoundary>
            </div>

            <div
              className={`lg:sticky lg:top-[84px] lg:h-[calc(100vh-148px)] ${
                mobileTab === 'transcript' ? 'block h-[70vh]' : 'hidden lg:block'
              }`}
            >
              <ErrorBoundary title="Transcript viewer error">
                <TranscriptViewer
                  transcriptData={transcriptQuery.data}
                  isLoading={transcriptQuery.isLoading}
                  isFetching={transcriptQuery.isFetching}
                  offset={transcriptOffset}
                  limit={TRANSCRIPT_PAGE_SIZE}
                  onPageChange={setTranscriptOffset}
                />
              </ErrorBoundary>
            </div>
          </div>
        </>
      ) : (
        <div className="rounded-xl border border-border bg-surface p-10 text-center">
          {isProcessing ? (
            <>
              <Spinner size="md" label="Processing recording..." />
              <h2 className="mt-3 text-sm font-semibold text-ink">
                Your recording is being processed
              </h2>
              <p className="mt-1 text-xs text-ink-secondary">
                This page updates automatically as each stage finishes.
              </p>
            </>
          ) : effectiveStatus === 'uploading' ? (
            <p className="text-sm text-ink-secondary">
              This upload was never completed. You can delete it from the recordings library and upload it again.
            </p>
          ) : (
            <p className="text-sm text-ink-secondary">
              Processing stopped before transcript generation completed. Use the retry control above to resume safely.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
