import {
  AlertCircle,
  CheckCircle2,
  Circle,
  Clock,
  Loader2,
  RotateCcw,
} from 'lucide-react';
import { PROCESSING_STAGES, formatDateTime } from '../../lib/format.js';
import { Button } from '../ui/Button.jsx';
import { StatusBadge } from '../ui/Badge.jsx';

function StageIcon({ status }) {
  switch (status) {
    case 'completed':
      return <CheckCircle2 className="h-4 w-4 text-decision shrink-0" aria-hidden="true" />;
    case 'running':
      return <Loader2 className="h-4 w-4 text-info animate-spin shrink-0" aria-hidden="true" />;
    case 'pending':
      return <Clock className="h-4 w-4 text-mauve-bark shrink-0" aria-hidden="true" />;
    case 'failed':
      return <AlertCircle className="h-4 w-4 text-danger shrink-0" aria-hidden="true" />;
    default:
      return <Circle className="h-4 w-4 text-border-strong shrink-0" aria-hidden="true" />;
  }
}

export function ProcessingTimeline({
  statusData,
  isRetrying = false,
  retryError = null,
  onRetry,
}) {
  if (!statusData) return null;

  const stagesByKey = new Map(
    (statusData.stages || []).map((stage) => [stage.stage, stage])
  );

  return (
    <section
      aria-label="Processing pipeline status"
      className="rounded-2xl border border-border bg-surface p-5 shadow-card"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-sm font-semibold text-ink">Processing pipeline</h2>
            <StatusBadge status={statusData.status} />
          </div>
          <p className="mt-1 text-xs text-ink-secondary tabular-nums">
            {statusData.completed_stages} of {statusData.total_stages} stages completed ·{' '}
            {statusData.progress_percent}%
            {statusData.updated_at ? ` · Updated ${formatDateTime(statusData.updated_at)}` : ''}
          </p>
        </div>

        {statusData.can_retry && typeof onRetry === 'function' && (
          <Button
            variant="primary"
            size="sm"
            onClick={() => onRetry(statusData.retryable_stage || null)}
            disabled={isRetrying}
          >
            <RotateCcw className={`h-3.5 w-3.5 ${isRetrying ? 'animate-spin' : ''}`} aria-hidden="true" />
            {isRetrying
              ? 'Scheduling retry...'
              : `Retry ${statusData.retryable_stage || 'failed stage'}`}
          </Button>
        )}
      </div>

      <div className="mt-3.5 h-2 w-full overflow-hidden rounded-full bg-surface-muted">
        <div
          className={`h-full transition-[width] duration-300 ${
            statusData.status === 'failed'
              ? 'bg-danger'
              : statusData.status === 'completed'
                ? 'bg-decision'
                : 'bg-burnt-peach'
          }`}
          style={{ width: `${Math.max(statusData.progress_percent, statusData.status === 'queued' ? 4 : 0)}%` }}
        />
      </div>

      {(statusData.error_message || retryError) && (
        <div className="mt-3.5 flex items-start gap-2 rounded-xl bg-danger-soft border border-danger-border px-3 py-2.5 text-xs text-danger">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
          <p>{retryError || statusData.error_message}</p>
        </div>
      )}

      <ol className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
        {PROCESSING_STAGES.map((meta) => {
          const stage = stagesByKey.get(meta.key) || { status: 'not_started', attempts: 0 };
          return (
            <li
              key={meta.key}
              className={`rounded-xl border p-3 ${
                stage.status === 'failed'
                  ? 'border-danger-border bg-danger-soft/45'
                  : stage.status === 'running'
                    ? 'border-info-border bg-info-soft/45'
                    : stage.status === 'completed'
                      ? 'border-decision-border/75 bg-decision-soft/35'
                      : 'border-border bg-canvas/60'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink">
                  <StageIcon status={stage.status} />
                  {meta.label}
                </span>
                {stage.attempts > 0 && stage.max_attempts > 0 && (
                  <span className="text-[10px] font-semibold text-ink-muted tabular-nums">
                    {stage.attempts}/{stage.max_attempts}
                  </span>
                )}
              </div>
              <p className="mt-1 text-[11px] text-ink-secondary">{meta.description}</p>
              {stage.error_message && (
                <p className="mt-1.5 text-[11px] text-danger line-clamp-2" title={stage.error_message}>
                  {stage.error_message}
                </p>
              )}
              {stage.status === 'pending' && stage.next_retry_at && (
                <p className="mt-1.5 text-[10px] text-mauve-bark tabular-nums">
                  Next retry {formatDateTime(stage.next_retry_at)}
                </p>
              )}
              {stage.completed_at && (
                <p className="mt-1.5 text-[10px] text-ink-muted tabular-nums">
                  {formatDateTime(stage.completed_at)}
                </p>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
