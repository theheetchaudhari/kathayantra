import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Clock,
  FileAudio,
  FolderTree,
  HardDrive,
  Info,
  Layers,
  Play,
  ShieldCheck,
} from 'lucide-react';
import { DEMO_RECORDINGS } from '../data/demoRecordings.js';
import { formatBytes, formatDurationSeconds } from '../lib/format.js';
import { PublicHeader } from '../components/layout/PublicHeader.jsx';
import { PublicFooter } from '../components/layout/PublicFooter.jsx';

export function DemoLibraryPage() {
  return (
    <div className="min-h-screen flex flex-col bg-canvas text-ink">
      <PublicHeader />

      <main className="flex-1 mx-auto w-full max-w-[1320px] px-5 sm:px-8 py-12 sm:py-16">
        <div className="max-w-3xl">
          <p className="inline-flex items-center gap-2 rounded-full border border-sand-border bg-sand-soft px-3.5 py-1 text-xs font-semibold text-mauve-bark">
            <ShieldCheck className="h-3.5 w-3.5 text-decision" aria-hidden="true" />
            Interactive demo · Read-only sample data
          </p>
          <h1 className="mt-5 font-display text-[clamp(2.6rem,5vw,4.2rem)] leading-[1.01] tracking-[-0.025em] text-ink">
            Explore a <span className="italic text-mauve-bark">prepared</span> recording.
          </h1>
          <p className="mt-4 text-sm sm:text-base text-ink-secondary leading-relaxed max-w-2xl">
            No account, upload, or AI processing delay required. Open the sample workspace below
            to play audio, filter topics and extracted knowledge items, search the transcript,
            and jump directly to evidence timestamps.
          </p>
        </div>

        <div className="mt-6 flex items-start gap-2.5 rounded-2xl border border-sand-border bg-sand-soft/55 px-4 py-3 text-xs sm:text-sm text-mauve-bark max-w-3xl">
          <Info className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
          <p>
            Sample content is served from static read-only data bundled with the frontend so
            public visitors can never modify records, trigger paid API calls, or access private
            user accounts.
          </p>
        </div>

        <ul className="mt-10 grid gap-6">
          {DEMO_RECORDINGS.map((demo) => {
            const { recording, knowledge, transcript } = demo;
            return (
              <li
                key={demo.id}
                className="rounded-[24px] border border-mauve-bark/15 bg-surface p-6 sm:p-8 shadow-card transition-shadow hover:shadow-elevated"
              >
                <div className="grid gap-8 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,0.65fr)] lg:items-center">
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="inline-flex items-center gap-1.5 rounded-full border border-brand-border bg-brand-soft px-2.5 py-0.5 text-[11px] font-semibold text-brand-text">
                        {demo.category}
                      </span>
                      <span className="inline-flex items-center gap-1.5 rounded-full border border-decision-border bg-decision-soft px-2.5 py-0.5 text-[11px] font-semibold text-decision">
                        Sample · Read-only
                      </span>
                    </div>

                    <div>
                      <h2 className="font-display text-3xl sm:text-4xl leading-tight text-ink">
                        {demo.title}
                      </h2>
                      <p className="mt-1 text-xs font-medium text-ink-muted">{demo.subtitle}</p>
                    </div>

                    <p className="text-sm sm:text-[15px] text-ink-secondary leading-relaxed">
                      {recording.overview}
                    </p>

                    <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-ink-muted tabular-nums pt-1">
                      <span className="inline-flex items-center gap-1.5">
                        <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                        {formatDurationSeconds(recording.duration_seconds)}
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <HardDrive className="h-3.5 w-3.5" aria-hidden="true" />
                        {formatBytes(recording.file_size_bytes)}
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <FileAudio className="h-3.5 w-3.5" aria-hidden="true" />
                        {transcript.total} segments
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <FolderTree className="h-3.5 w-3.5" aria-hidden="true" />
                        {knowledge.counts.topics} topics
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <Layers className="h-3.5 w-3.5" aria-hidden="true" />
                        {knowledge.counts.knowledge_items} knowledge items
                      </span>
                    </div>
                  </div>

                  <div className="flex flex-col gap-3 rounded-2xl border border-border bg-canvas p-5">
                    <p className="text-xs font-semibold uppercase tracking-[0.12em] text-ink-muted">
                      Included in this sample
                    </p>
                    <ul className="space-y-2 text-xs text-ink-secondary">
                      <li>• Playable 2-speaker WAV audio with waveform scrubbing</li>
                      <li>• Frame-exact transcript timestamps (0:00–2:10)</li>
                      <li>• Nested parent/child topics &amp; summary notes</li>
                      <li>
                        • {knowledge.counts.fact} facts, {knowledge.counts.decision} decisions,{' '}
                        {knowledge.counts.question} question &amp; {knowledge.counts.action_item}{' '}
                        action items
                      </li>
                    </ul>
                    <Link
                      to={`/demo/recordings/${demo.id}`}
                      className="mt-2 inline-flex h-11 w-full items-center justify-center gap-2 rounded-full bg-burnt-peach px-5 text-sm font-semibold text-brand-ink border border-mauve-bark/10 hover:bg-brand-hover transition-colors shadow-xs"
                    >
                      <Play className="h-4 w-4 fill-current" aria-hidden="true" />
                      Open sample workspace
                    </Link>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>

        <section className="mt-12 rounded-[24px] border border-border bg-surface-muted/80 p-6 sm:p-8 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-5">
          <div className="max-w-xl">
            <h2 className="font-display text-2xl sm:text-3xl text-ink">
              Ready to process your own recording?
            </h2>
            <p className="mt-1.5 text-sm text-ink-secondary">
              Sign in with an operator-provisioned account to upload private MP3, WAV, or M4A
              files through the real backend pipeline.
            </p>
          </div>
          <Link
            to="/login"
            className="inline-flex h-11 shrink-0 items-center justify-center gap-2 rounded-full bg-mauve-bark px-6 text-sm font-semibold text-canvas hover:bg-mauve-bark-deep transition-colors"
          >
            Sign in to upload
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}
