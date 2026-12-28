import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowUpRight, CheckCircle2, Play } from 'lucide-react';
import { DEMO_RECORDINGS } from '../../data/demoRecordings.js';
import { formatTimestampMs } from '../../lib/format.js';
import { ItemTypeBadge } from '../ui/Badge.jsx';

// Deterministic waveform heights styled to resemble real speech cadence
const WAVE_BARS = [
  24, 42, 68, 52, 80, 38, 62, 90, 48, 30, 58, 76, 44, 64, 86, 52, 28, 70, 56, 82,
  40, 26, 60, 88, 72, 46, 34, 66, 78, 50, 92, 44, 32, 64, 74, 54, 84, 36, 58, 72,
  42, 68, 30, 56, 78, 48, 62, 34,
];

export function HeroPreview() {
  const sample = DEMO_RECORDINGS[0];
  const featuredItems = useMemo(
    () => [
      sample.knowledge.knowledge_items[2], // decision — 0:37 SKIP LOCKED
      sample.knowledge.knowledge_items[4], // fact — 1:17 source of truth
      sample.knowledge.knowledge_items[5], // question — 1:32 diarization
    ],
    [sample]
  );

  const [activeIdx, setActiveIdx] = useState(0);
  const activeItem = featuredItems[activeIdx];
  const activeEvidence =
    activeItem.evidence[activeItem.evidence.length - 1] || activeItem.evidence[0];

  const totalDurationMs = sample.recording.duration_seconds * 1000;
  const progressRatio = Math.min(
    0.96,
    Math.max(0.06, activeEvidence.start_ms / totalDurationMs)
  );
  const activeBarCount = Math.round(progressRatio * WAVE_BARS.length);

  return (
    <div
      className="relative rounded-[22px] border border-mauve-bark/18 bg-surface shadow-elevated overflow-hidden"
      aria-label="Interactive preview of a Kathayantra structured recording"
    >
      {/* Top chrome bar */}
      <div className="flex items-center justify-between gap-3 border-b border-border bg-surface-muted/80 px-4 sm:px-5 py-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <span
            className="inline-flex h-2 w-2 rounded-full bg-burnt-peach shrink-0"
            aria-hidden="true"
          />
          <span className="text-xs font-semibold text-ink truncate">
            {sample.title}
          </span>
        </div>
        <span className="shrink-0 rounded-full border border-sand-border bg-sand-soft px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-mauve-bark">
          Sample
        </span>
      </div>

      {/* Waveform strip */}
      <div className="px-4 sm:px-5 pt-4 pb-3 border-b border-border/80 bg-canvas/60">
        <div className="flex items-center gap-3">
          <Link
            to={`/demo/recordings/${sample.id}`}
            aria-label="Open playable sample recording"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-burnt-peach text-brand-ink hover:bg-brand-hover transition-colors shadow-xs"
          >
            <Play className="h-3.5 w-3.5 fill-current ml-0.5" aria-hidden="true" />
          </Link>

          <div
            className="flex flex-1 items-center gap-[2px] sm:gap-[3px] h-11 min-w-0"
            aria-hidden="true"
          >
            {WAVE_BARS.map((height, index) => {
              const isPast = index < activeBarCount;
              const isHead = index === activeBarCount;
              return (
                <span
                  key={index}
                  className={`flex-1 rounded-full transition-colors duration-300 ${
                    isHead
                      ? 'bg-mauve-bark'
                      : isPast
                        ? 'bg-burnt-peach'
                        : 'bg-golden-sand/55'
                  }`}
                  style={{ height: `${height}%` }}
                />
              );
            })}
          </div>

          <span className="shrink-0 text-xs font-semibold text-ink tabular-nums">
            {formatTimestampMs(activeEvidence.start_ms)}
          </span>
        </div>
      </div>

      {/* Interactive extracted items */}
      <div className="p-4 sm:p-5 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-muted">
            Select an item to trace evidence
          </p>
          <span className="text-[11px] font-medium text-mauve-bark tabular-nums">
            {sample.knowledge.counts.topics} topics · {sample.knowledge.counts.knowledge_items} items
          </span>
        </div>

        <div className="space-y-2" role="tablist" aria-label="Sample extracted knowledge items">
          {featuredItems.map((item, idx) => {
            const selected = idx === activeIdx;
            const ev = item.evidence[item.evidence.length - 1] || item.evidence[0];
            return (
              <button
                key={item.id}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => setActiveIdx(idx)}
                className={`w-full text-left rounded-xl border px-3.5 py-2.5 transition-all cursor-pointer ${
                  selected
                    ? 'border-burnt-peach/70 bg-brand-soft/65 shadow-xs'
                    : 'border-border bg-surface hover:border-border-strong hover:bg-surface-muted/50'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <ItemTypeBadge itemType={item.item_type} />
                  <span className="text-[11px] font-semibold text-mauve-bark tabular-nums">
                    {formatTimestampMs(ev.start_ms)} · {ev.speaker_label}
                  </span>
                </div>
                <p className="mt-1.5 text-[13px] font-medium text-ink leading-snug line-clamp-2">
                  {item.content}
                </p>
              </button>
            );
          })}
        </div>

        {/* Linked transcript excerpt */}
        <div className="rounded-xl border border-sand-border/80 bg-sand-soft/55 px-3.5 py-3">
          <div className="flex items-center justify-between gap-2 text-[11px] font-semibold text-mauve-bark">
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 className="h-3.5 w-3.5 text-decision shrink-0" aria-hidden="true" />
              Verified transcript excerpt
            </span>
            <span className="tabular-nums">
              {formatTimestampMs(activeEvidence.start_ms)}–{formatTimestampMs(activeEvidence.end_ms)}
            </span>
          </div>
          <p className="mt-1.5 text-xs text-ink leading-relaxed">
            “{activeEvidence.text}”
          </p>
        </div>

        <div className="pt-1 flex flex-wrap items-center justify-between gap-2">
          <span className="text-[11px] text-ink-muted">
            Click items above, or play the full 2:10 sample.
          </span>
          <Link
            to={`/demo/recordings/${sample.id}`}
            className="inline-flex items-center gap-1 text-xs font-semibold text-brand-text hover:text-ink transition-colors shrink-0"
          >
            Open workspace
            <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </div>
    </div>
  );
}
