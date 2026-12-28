import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  Clock,
  Globe,
  HardDrive,
  Info,
  Upload,
} from 'lucide-react';
import { getDemoRecordingById } from '../data/demoRecordings.js';
import { formatBytes, formatDurationSeconds } from '../lib/format.js';
import { useWorkspaceStore } from '../stores/workspaceStore.js';
import { PublicHeader } from '../components/layout/PublicHeader.jsx';
import { PublicFooter } from '../components/layout/PublicFooter.jsx';
import { StatusBadge } from '../components/ui/Badge.jsx';
import { ErrorBoundary } from '../components/ui/ErrorBoundary.jsx';
import { AudioPlayer } from '../components/workspace/AudioPlayer.jsx';
import { KnowledgePanel } from '../components/workspace/KnowledgePanel.jsx';
import { TranscriptViewer } from '../components/workspace/TranscriptViewer.jsx';

export function DemoWorkspacePage() {
  const { demoId } = useParams();
  return <DemoWorkspaceContent key={demoId} demoId={demoId} />;
}

function DemoWorkspaceContent({ demoId }) {
  const demo = getDemoRecordingById(demoId);
  const setActiveRecording = useWorkspaceStore((s) => s.setActiveRecording);
  const [mobileTab, setMobileTab] = useState('knowledge');

  useEffect(() => {
    // Prefix with "demo:" so state is strictly namespaced away from authenticated recording UUIDs.
    setActiveRecording(demo ? `demo:${demo.id}` : null);
    return () => {
      useWorkspaceStore.getState().resetWorkspace();
    };
  }, [demo, setActiveRecording]);

  if (!demo) {
    return (
      <div className="min-h-screen flex flex-col bg-canvas text-ink">
        <PublicHeader />
        <main className="flex-1 flex flex-col items-center justify-center px-5 py-20 text-center">
          <AlertCircle className="h-9 w-9 text-danger" aria-hidden="true" />
          <h1 className="mt-4 font-display text-3xl text-ink">Sample recording not found</h1>
          <p className="mt-2 text-sm text-ink-secondary max-w-md">
            This demo recording link does not exist. Return to the demo library to open an
            available preloaded sample.
          </p>
          <Link
            to="/demo"
            className="mt-6 inline-flex h-10 items-center gap-2 rounded-full bg-burnt-peach px-5 text-sm font-semibold text-brand-ink hover:bg-brand-hover"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Back to demo library
          </Link>
        </main>
        <PublicFooter />
      </div>
    );
  }

  const { recording, transcript, knowledge } = demo;

  return (
    <div className="min-h-screen flex flex-col bg-canvas text-ink">
      <PublicHeader />

      <main className="flex-1 mx-auto w-full max-w-[1440px] px-4 sm:px-6 py-6 space-y-4">
        {/* Explicit read-only sample banner */}
        <div
          role="note"
          className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5 rounded-2xl border border-sand-border bg-sand-soft/75 px-4 py-3 text-xs text-mauve-bark"
        >
          <span className="inline-flex items-start sm:items-center gap-2">
            <Info className="h-4 w-4 shrink-0 mt-0.5 sm:mt-0" aria-hidden="true" />
            <span>
              <strong className="font-semibold">Public read-only demo:</strong>{' '}
              {demo.sampleNote}
            </span>
          </span>
          <Link
            to="/login"
            className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-mauve-bark px-3.5 py-1.5 text-[11px] font-semibold text-canvas hover:bg-mauve-bark-deep transition-colors self-start sm:self-center"
          >
            <Upload className="h-3 w-3" aria-hidden="true" />
            Upload your own recording
          </Link>
        </div>

        {/* Workspace header */}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <Link
              to="/demo"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink-secondary hover:text-brand-text transition-colors"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              All demo samples
            </Link>
            <div className="mt-2 flex flex-wrap items-center gap-2.5">
              <h1 className="font-display text-3xl sm:text-4xl leading-none tracking-[-0.02em] text-ink">
                {recording.title}
              </h1>
              <StatusBadge status={recording.status} />
              <span className="inline-flex items-center rounded-full border border-sand-border bg-apricot-soft px-2.5 py-0.5 text-[11px] font-semibold text-mauve-bark">
                Sample data
              </span>
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-muted tabular-nums">
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                {formatDurationSeconds(recording.duration_seconds)}
              </span>
              <span className="inline-flex items-center gap-1">
                <HardDrive className="h-3.5 w-3.5" aria-hidden="true" />
                {formatBytes(recording.file_size_bytes)}
              </span>
              <span className="inline-flex items-center gap-1">
                <Globe className="h-3.5 w-3.5" aria-hidden="true" />
                {recording.detected_language}
              </span>
              <span>{demo.category}</span>
            </div>
          </div>
        </div>

        {/* Real WaveSurfer Audio Player using static sample WAV */}
        <ErrorBoundary title="Audio player unavailable">
          <AudioPlayer
            audioUrl={demo.audioUrl}
            segments={transcript.items}
            durationHintSeconds={recording.duration_seconds}
          />
        </ErrorBoundary>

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

        {/* Knowledge Explorer + Transcript split */}
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1.25fr)_minmax(340px,0.75fr)] items-start pb-8">
          <div className={mobileTab === 'knowledge' ? 'block' : 'hidden lg:block'}>
            <ErrorBoundary title="Knowledge Explorer error">
              <KnowledgePanel knowledge={knowledge} />
            </ErrorBoundary>
          </div>

          <div
            className={`lg:sticky lg:top-[84px] lg:h-[calc(100vh-148px)] ${
              mobileTab === 'transcript' ? 'block h-[70vh]' : 'hidden lg:block'
            }`}
          >
            <ErrorBoundary title="Transcript viewer error">
              <TranscriptViewer
                transcriptData={transcript}
                offset={0}
                limit={50}
                searchable
              />
            </ErrorBoundary>
          </div>
        </div>
      </main>

      <PublicFooter />
    </div>
  );
}
