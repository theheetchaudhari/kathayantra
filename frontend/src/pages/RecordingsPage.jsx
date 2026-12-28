import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  ArrowUpRight,
  Clock,
  FileAudio,
  Globe,
  HardDrive,
  Plus,
  RefreshCw,
  Search,
  Trash2,
} from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import {
  recordingKeys,
  useDeleteRecording,
  useRecordingsList,
} from '../hooks/useRecordings.js';
import {
  formatBytes,
  formatDateTime,
  formatDurationSeconds,
} from '../lib/format.js';
import { StatusBadge } from '../components/ui/Badge.jsx';
import { Button } from '../components/ui/Button.jsx';
import { ConfirmDialog } from '../components/ui/ConfirmDialog.jsx';
import { Spinner } from '../components/ui/Spinner.jsx';
import { UploadModal } from '../components/recordings/UploadModal.jsx';

const STATUS_FILTERS = [
  { key: 'all', label: 'All' },
  { key: 'completed', label: 'Completed' },
  { key: 'processing', label: 'Processing' },
  { key: 'queued', label: 'Queued' },
  { key: 'failed', label: 'Failed' },
  { key: 'uploading', label: 'Uploading' },
];

export function RecordingsPage() {
  const queryClient = useQueryClient();
  const { data, isLoading, isError, error, refetch, isFetching } = useRecordingsList({
    limit: 100,
    offset: 0,
  });
  const deleteMutation = useDeleteRecording();

  const [uploadOpen, setUploadOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [recordingToDelete, setRecordingToDelete] = useState(null);
  const [deleteError, setDeleteError] = useState(null);

  const items = useMemo(() => data?.items ?? [], [data?.items]);

  const filteredItems = useMemo(() => {
    const query = search.trim().toLowerCase();
    return items.filter((rec) => {
      if (statusFilter !== 'all' && rec.status !== statusFilter) {
        return false;
      }
      if (!query) return true;
      return (
        rec.title.toLowerCase().includes(query) ||
        rec.original_filename.toLowerCase().includes(query) ||
        (rec.detected_language || '').toLowerCase().includes(query)
      );
    });
  }, [items, search, statusFilter]);

  const handleDeleteConfirm = async () => {
    if (!recordingToDelete) return;
    setDeleteError(null);
    try {
      await deleteMutation.mutateAsync(recordingToDelete.id);
      setRecordingToDelete(null);
    } catch (err) {
      setDeleteError(err?.message || 'Failed to delete recording.');
    }
  };

  return (
    <div className="mx-auto w-full max-w-[1280px] flex-1 px-4 sm:px-6 py-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-4xl sm:text-[42px] leading-none tracking-[-0.02em] text-ink">
            Recordings
          </h1>
          <p className="mt-2 text-sm text-ink-secondary">
            Upload audio to extract structured topics, decisions, action items, and evidence-linked transcripts.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="secondary"
            size="md"
            onClick={() => refetch()}
            disabled={isFetching}
            title="Refresh recordings"
          >
            <RefreshCw className={`h-4 w-4 ${isFetching ? 'animate-spin' : ''}`} aria-hidden="true" />
            <span className="hidden sm:inline">Refresh</span>
          </Button>
          <Button variant="primary" size="md" onClick={() => setUploadOpen(true)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Upload recording
          </Button>
        </div>
      </div>

      {/* Filters toolbar */}
      <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1 max-w-sm">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-ink-muted"
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by title, file, or language..."
            aria-label="Search recordings"
            className="w-full h-9 rounded-full border border-border-strong bg-surface pl-9 pr-3.5 text-sm text-ink placeholder:text-ink-muted focus:border-mauve-bark focus:outline-none focus:ring-2 focus:ring-mauve-bark/15"
          />
        </div>

        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Filter by status">
          {STATUS_FILTERS.map((filter) => {
            const active = statusFilter === filter.key;
            return (
              <button
                key={filter.key}
                type="button"
                onClick={() => setStatusFilter(filter.key)}
                className={`rounded-full px-3.5 py-1 text-xs font-semibold border transition-colors cursor-pointer ${
                  active
                    ? 'bg-mauve-bark text-canvas border-mauve-bark'
                    : 'bg-surface text-ink-secondary border-border hover:bg-surface-muted hover:text-ink'
                }`}
              >
                {filter.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Content */}
      <div className="mt-6">
        {isLoading ? (
          <div className="flex items-center justify-center rounded-xl border border-border bg-surface py-20">
            <Spinner size="md" label="Loading recordings..." />
            <span className="ml-2.5 text-sm text-ink-secondary">Loading recordings...</span>
          </div>
        ) : isError ? (
          <div className="rounded-xl border border-danger-border bg-surface p-8 text-center">
            <AlertCircle className="h-8 w-8 text-danger mx-auto" aria-hidden="true" />
            <h2 className="mt-3 text-sm font-semibold text-ink">Could not load recordings</h2>
            <p className="mt-1 text-xs text-ink-secondary">
              {error?.message || 'An unexpected error occurred.'}
            </p>
            <Button variant="secondary" size="sm" className="mt-4" onClick={() => refetch()}>
              Try again
            </Button>
          </div>
        ) : items.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-border-strong bg-surface p-12 text-center">
            <span className="inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-sand-soft text-mauve-bark border border-sand-border">
              <FileAudio className="h-6 w-6" aria-hidden="true" />
            </span>
            <h2 className="mt-4 font-display text-2xl text-ink">No recordings yet</h2>
            <p className="mt-1.5 text-sm text-ink-secondary max-w-sm mx-auto">
              Upload an MP3, WAV, or M4A recording to transcribe it and explore structured knowledge.
            </p>
            <Button variant="primary" size="md" className="mt-5" onClick={() => setUploadOpen(true)}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Upload your first recording
            </Button>
          </div>
        ) : filteredItems.length === 0 ? (
          <div className="rounded-2xl border border-border bg-surface p-10 text-center">
            <p className="text-sm text-ink-secondary">No recordings match your current filters.</p>
            <Button
              variant="ghost"
              size="sm"
              className="mt-2"
              onClick={() => {
                setSearch('');
                setStatusFilter('all');
              }}
            >
              Clear filters
            </Button>
          </div>
        ) : (
          <ul className="grid gap-3">
            {filteredItems.map((recording) => (
              <li
                key={recording.id}
                className="group rounded-2xl border border-border bg-surface p-4 sm:p-5 shadow-card transition-colors hover:border-sand-border"
              >
                <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <Link
                        to={`/recordings/${recording.id}`}
                        className="text-base font-semibold text-ink hover:text-brand-text transition-colors truncate"
                      >
                        {recording.title}
                      </Link>
                      <StatusBadge status={recording.status} />
                    </div>

                    {recording.overview ? (
                      <p className="mt-1.5 text-sm text-ink-secondary line-clamp-2 indic-text">
                        {recording.overview}
                      </p>
                    ) : recording.error_message ? (
                      <p className="mt-1.5 text-xs text-danger line-clamp-2">
                        {recording.error_message}
                      </p>
                    ) : (
                      <p className="mt-1.5 text-xs text-ink-muted truncate">
                        {recording.original_filename}
                      </p>
                    )}

                    <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-ink-muted tabular-nums">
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
                      <span>Added {formatDateTime(recording.created_at)}</span>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <Link
                      to={`/recordings/${recording.id}`}
                      className="inline-flex h-8 items-center gap-1.5 rounded-full border border-border-strong bg-surface px-3.5 text-xs font-semibold text-ink hover:bg-sand-soft hover:border-sand-border hover:text-mauve-bark transition-colors"
                    >
                      Open
                      <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={`Delete ${recording.title}`}
                      className="text-ink-muted hover:text-danger hover:bg-danger-soft"
                      onClick={() => {
                        setDeleteError(null);
                        setRecordingToDelete(recording);
                      }}
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    </Button>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      <UploadModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        onUploaded={() => {
          queryClient.invalidateQueries({ queryKey: recordingKeys.all });
        }}
      />

      <ConfirmDialog
        open={Boolean(recordingToDelete)}
        title="Delete recording?"
        description={
          recordingToDelete
            ? `This permanently deletes "${recordingToDelete.title}", its transcript, extracted knowledge, and private audio file. This action cannot be undone.`
            : ''
        }
        confirmLabel="Delete recording"
        isLoading={deleteMutation.isPending}
        error={deleteError}
        onConfirm={handleDeleteConfirm}
        onCancel={() => {
          if (!deleteMutation.isPending) {
            setRecordingToDelete(null);
            setDeleteError(null);
          }
        }}
      />
    </div>
  );
}
