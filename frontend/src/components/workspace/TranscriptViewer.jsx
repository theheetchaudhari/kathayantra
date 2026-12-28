import { memo, useEffect, useMemo, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, FileText, Play, Search } from 'lucide-react';
import { formatTimestampMs } from '../../lib/format.js';
import { useWorkspaceStore } from '../../stores/workspaceStore.js';
import { Button } from '../ui/Button.jsx';
import { Spinner } from '../ui/Spinner.jsx';

const TranscriptSegmentRow = memo(function TranscriptSegmentRow({
  segment,
  autoScroll,
}) {
  const rowRef = useRef(null);
  // Selective subscriptions ensure only rows entering/leaving active state re-render during playback.
  const isActive = useWorkspaceStore((s) => s.activeSegmentId === segment.id);
  const isSelected = useWorkspaceStore((s) => s.selectedSegmentId === segment.id);
  const requestSeek = useWorkspaceStore((s) => s.requestSeek);

  useEffect(() => {
    if (isActive && autoScroll && rowRef.current?.scrollIntoView) {
      rowRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  }, [isActive, autoScroll]);

  useEffect(() => {
    if (isSelected && rowRef.current?.scrollIntoView) {
      rowRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  }, [isSelected]);

  return (
    <li
      ref={rowRef}
      data-segment-id={segment.id}
      data-active={isActive ? 'true' : 'false'}
      className={`rounded-xl border px-3.5 py-2.5 transition-colors ${
        isActive
          ? 'border-burnt-peach/70 bg-brand-soft/85 shadow-xs'
          : isSelected
            ? 'border-sand-border bg-sand-soft/55'
            : 'border-transparent hover:border-border hover:bg-surface-muted/60'
      }`}
    >
      <div className="flex flex-wrap items-center gap-2 mb-1">
        <button
          type="button"
          onClick={() =>
            requestSeek({
              timeMs: segment.start_ms,
              autoPlay: true,
              segmentId: segment.id,
            })
          }
          className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold transition-colors cursor-pointer tabular-nums ${
            isActive
              ? 'bg-burnt-peach text-brand-ink'
              : 'bg-surface-muted text-mauve-bark hover:bg-sand-soft hover:text-ink'
          }`}
          aria-label={`Jump to ${formatTimestampMs(segment.start_ms)}`}
        >
          <Play className="h-2.5 w-2.5 fill-current shrink-0" aria-hidden="true" />
          {formatTimestampMs(segment.start_ms)}
        </button>

        {segment.speaker_label && (
          <span className="text-[11px] font-semibold text-ink-secondary">
            {segment.speaker_label}
          </span>
        )}

        {segment.language && (
          <span className="ml-auto font-mono text-[10px] text-ink-muted">
            {segment.language}
          </span>
        )}
      </div>

      <p className="text-sm text-ink indic-text whitespace-pre-wrap">{segment.text}</p>
    </li>
  );
});

export function TranscriptViewer({
  transcriptData,
  isLoading = false,
  isFetching = false,
  offset = 0,
  limit = 50,
  onPageChange,
  searchable = false,
}) {
  const autoScroll = useWorkspaceStore((s) => s.autoScrollTranscript);
  const setAutoScroll = useWorkspaceStore((s) => s.setAutoScrollTranscript);
  const [transcriptQuery, setTranscriptQuery] = useState('');

  const items = useMemo(() => transcriptData?.items || [], [transcriptData?.items]);
  const total = transcriptData?.total || 0;
  const filteredItems = useMemo(() => {
    const q = transcriptQuery.trim().toLowerCase();
    if (!searchable || !q) return items;
    return items.filter(
      (seg) =>
        seg.text.toLowerCase().includes(q) ||
        (seg.speaker_label || '').toLowerCase().includes(q)
    );
  }, [items, searchable, transcriptQuery]);
  const hasPrev = offset > 0;
  const hasNext = offset + limit < total;
  const rangeStart = total === 0 ? 0 : offset + 1;
  const rangeEnd = Math.min(offset + items.length, total);

  return (
    <section
      aria-label="Transcript viewer"
      className="flex flex-col rounded-2xl border border-border bg-surface shadow-card overflow-hidden h-full"
    >
      <div className="border-b border-border px-4 py-3 shrink-0 space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <FileText className="h-4 w-4 text-mauve-bark shrink-0" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-ink truncate">Transcript</h2>
            {total > 0 && (
              <span className="text-[11px] font-medium text-ink-muted tabular-nums">
                ({rangeStart}–{rangeEnd} of {total})
              </span>
            )}
            {isFetching && !isLoading && <Spinner size="sm" label="Updating transcript..." />}
          </div>

          <label className="inline-flex items-center gap-1.5 text-[11px] font-medium text-ink-secondary cursor-pointer select-none shrink-0">
            <input
              type="checkbox"
              checked={autoScroll}
              onChange={(e) => setAutoScroll(e.target.checked)}
              className="rounded border-border-strong accent-burnt-peach cursor-pointer"
            />
            Auto-scroll
          </label>
        </div>

        {searchable && (
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-ink-muted"
              aria-hidden="true"
            />
            <input
              type="search"
              value={transcriptQuery}
              onChange={(e) => setTranscriptQuery(e.target.value)}
              placeholder="Search transcript or speaker..."
              aria-label="Search transcript"
              className="w-full h-8 rounded-full border border-border-strong bg-canvas pl-8 pr-3 text-xs text-ink placeholder:text-ink-muted focus:border-mauve-bark focus:outline-none focus:ring-2 focus:ring-mauve-bark/15"
            />
          </div>
        )}
      </div>

      <div className="flex-1 overflow-y-auto workspace-scroll p-3">
        {isLoading ? (
          <div className="flex items-center justify-center py-16">
            <Spinner size="md" label="Loading transcript..." />
          </div>
        ) : items.length === 0 ? (
          <div className="py-16 text-center px-4">
            <p className="text-sm text-ink-secondary">
              No transcript segments are available yet.
            </p>
          </div>
        ) : filteredItems.length === 0 ? (
          <div className="py-12 text-center px-4">
            <p className="text-sm text-ink-secondary">
              No transcript segments match “{transcriptQuery.trim()}”.
            </p>
          </div>
        ) : (
          <ol className="space-y-1.5">
            {filteredItems.map((segment) => (
              <TranscriptSegmentRow
                key={segment.id}
                segment={segment}
                autoScroll={autoScroll}
              />
            ))}
          </ol>
        )}
      </div>

      {total > limit && (
        <div className="flex items-center justify-between gap-2 border-t border-border bg-surface-muted/40 px-4 py-2.5 shrink-0">
          <Button
            variant="secondary"
            size="sm"
            disabled={!hasPrev || isFetching}
            onClick={() => onPageChange(Math.max(0, offset - limit))}
          >
            <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Previous
          </Button>
          <span className="font-mono text-[11px] text-ink-muted tabular-nums">
            Page {Math.floor(offset / limit) + 1} of {Math.ceil(total / limit)}
          </span>
          <Button
            variant="secondary"
            size="sm"
            disabled={!hasNext || isFetching}
            onClick={() => onPageChange(offset + limit)}
          >
            Next
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
        </div>
      )}
    </section>
  );
}
