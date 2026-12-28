import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  FileAudio,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import {
  completeRecordingUpload,
  createRecording,
  deleteRecording,
  uploadAudioDirectToStorage,
} from '../../lib/recordingsApi.js';
import {
  MAX_UPLOAD_SIZE_MB,
  deriveTitleFromFilename,
  formatBytes,
  validateAudioFile,
} from '../../lib/format.js';
import { Button } from '../ui/Button.jsx';

export function UploadModal({ open, onClose, onUploaded }) {
  const fileInputRef = useRef(null);
  const abortControllerRef = useRef(null);
  const isSubmittingRef = useRef(false);

  const [file, setFile] = useState(null);
  const [title, setTitle] = useState('');
  const [validatedMime, setValidatedMime] = useState('');
  const [dragActive, setDragActive] = useState(false);

  // idle | initiating | uploading | completing | done | error | completion_failed
  const [phase, setPhase] = useState('idle');
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState(null);
  const [createdRecordingId, setCreatedRecordingId] = useState(null);
  const [cleaningUp, setCleaningUp] = useState(false);

  const resetState = useCallback(() => {
    setFile(null);
    setTitle('');
    setValidatedMime('');
    setDragActive(false);
    setPhase('idle');
    setProgress(0);
    setError(null);
    setCreatedRecordingId(null);
    setCleaningUp(false);
    isSubmittingRef.current = false;
    abortControllerRef.current = null;
  }, []);

  const isBusy = phase === 'initiating' || phase === 'uploading' || phase === 'completing';

  const handleClose = useCallback(() => {
    if (isBusy || cleaningUp) return;
    resetState();
    onClose();
  }, [isBusy, cleaningUp, resetState, onClose]);

  useEffect(() => {
    if (!open) return undefined;
    const onKeyDown = (event) => {
      if (event.key === 'Escape' && !isBusy && !cleaningUp) {
        handleClose();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, isBusy, cleaningUp, handleClose]);

  const applySelectedFile = (candidate) => {
    if (!candidate) return;
    const result = validateAudioFile(candidate);
    if (!result.valid) {
      setFile(null);
      setValidatedMime('');
      setError(result.error);
      return;
    }
    setError(null);
    setFile(candidate);
    setValidatedMime(result.mimeType);
    setTitle((prev) => prev.trim() || deriveTitleFromFilename(candidate.name));
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setDragActive(false);
    if (isBusy) return;
    const dropped = event.dataTransfer?.files?.[0];
    applySelectedFile(dropped);
  };

  const cleanupOrphanRecording = async (recordingId) => {
    if (!recordingId) return;
    setCleaningUp(true);
    try {
      await deleteRecording(recordingId);
      setCreatedRecordingId(null);
      setPhase('idle');
      setProgress(0);
      setError(null);
    } catch {
      setError(
        'Could not automatically remove the incomplete recording entry. You can delete it from the recordings library.'
      );
    } finally {
      setCleaningUp(false);
    }
  };

  const runCompleteUpload = async (recordingId) => {
    setPhase('completing');
    setError(null);
    try {
      const completed = await completeRecordingUpload(recordingId);
      setPhase('done');
      setProgress(100);
      if (typeof onUploaded === 'function') {
        onUploaded(completed.recording);
      }
    } catch (err) {
      setPhase('completion_failed');
      setError(
        err?.message ||
          'Audio uploaded, but processing could not be queued. Retry completion or discard this upload.'
      );
    }
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (isSubmittingRef.current || isBusy) return;

    const validation = validateAudioFile(file);
    if (!validation.valid) {
      setError(validation.error);
      return;
    }
    const cleanTitle = title.trim();
    if (!cleanTitle) {
      setError('Please enter a title for this recording.');
      return;
    }

    isSubmittingRef.current = true;
    setError(null);
    setProgress(0);
    setPhase('initiating');

    try {
      const created = await createRecording({
        title: cleanTitle,
        original_filename: file.name,
        mime_type: validatedMime || validation.mimeType,
        file_size_bytes: file.size,
      });

      const newRecordingId = created.recording.id;
      setCreatedRecordingId(newRecordingId);

      const controller = new AbortController();
      abortControllerRef.current = controller;
      setPhase('uploading');

      await uploadAudioDirectToStorage({
        uploadUrl: created.upload.upload_url,
        file,
        contentType: created.upload.content_type,
        onProgress: (pct) => setProgress(pct),
        signal: controller.signal,
      });

      abortControllerRef.current = null;
      await runCompleteUpload(newRecordingId);
    } catch (err) {
      abortControllerRef.current = null;
      if (err?.name === 'AbortError') {
        setPhase('error');
        setError('Upload cancelled. Clean up the incomplete recording or start again.');
      } else {
        setPhase('error');
        setError(err?.message || 'Upload failed. Please try again.');
      }
    } finally {
      isSubmittingRef.current = false;
    }
  };

  const handleCancelUpload = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
  };

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 backdrop-blur-[1px] p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="upload-modal-title"
    >
      <div className="w-full max-w-lg rounded-2xl bg-surface border border-border shadow-popover overflow-hidden">
        <div className="flex items-center justify-between border-b border-border px-5 py-4">
          <div>
            <h2 id="upload-modal-title" className="text-base font-semibold text-ink">
              Upload audio recording
            </h2>
            <p className="text-xs text-ink-secondary mt-0.5">
              MP3, WAV, or M4A up to {MAX_UPLOAD_SIZE_MB} MiB — uploaded directly to private storage
            </p>
          </div>
          <button
            type="button"
            onClick={handleClose}
            disabled={isBusy || cleaningUp}
            aria-label="Close upload dialog"
            className="rounded-lg p-1.5 text-ink-muted hover:bg-surface-muted hover:text-ink cursor-pointer disabled:opacity-50"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          {phase === 'done' ? (
            <div className="rounded-xl bg-decision-soft border border-decision-border p-5 text-center">
              <CheckCircle2 className="h-9 w-9 text-decision mx-auto" aria-hidden="true" />
              <h3 className="mt-3 text-sm font-semibold text-ink">
                Recording queued for processing
              </h3>
              <p className="mt-1 text-xs text-ink-secondary">
                Your audio is stored privately. Transcription and knowledge extraction have been scheduled.
              </p>
              <div className="mt-4 flex justify-center gap-2">
                <Button variant="primary" size="sm" onClick={handleClose}>
                  Done
                </Button>
              </div>
            </div>
          ) : (
            <>
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  if (!isBusy) setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={handleDrop}
                onClick={() => !isBusy && fileInputRef.current?.click()}
                role="button"
                tabIndex={isBusy ? -1 : 0}
                onKeyDown={(e) => {
                  if ((e.key === 'Enter' || e.key === ' ') && !isBusy) {
                    e.preventDefault();
                    fileInputRef.current?.click();
                  }
                }}
                className={`rounded-2xl border-2 border-dashed p-6 text-center transition-colors cursor-pointer ${
                  dragActive
                    ? 'border-burnt-peach bg-brand-soft/65'
                    : file
                      ? 'border-sand-border bg-sand-soft/45'
                      : 'border-border-strong bg-canvas/60 hover:border-burnt-peach/70 hover:bg-surface-muted/60'
                } ${isBusy ? 'opacity-70 pointer-events-none' : ''}`}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".mp3,.wav,.m4a,audio/mpeg,audio/mp3,audio/wav,audio/x-wav,audio/wave,audio/mp4,audio/x-m4a,audio/m4a,audio/aac"
                  className="sr-only"
                  onChange={(e) => applySelectedFile(e.target.files?.[0])}
                  disabled={isBusy}
                />

                {file ? (
                  <div className="flex items-center justify-center gap-3 text-left">
                    <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-sand-soft text-mauve-bark border border-sand-border">
                      <FileAudio className="h-5 w-5" aria-hidden="true" />
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-ink">{file.name}</p>
                      <p className="text-xs text-ink-secondary tabular-nums">
                        {formatBytes(file.size)} · {validatedMime}
                      </p>
                    </div>
                  </div>
                ) : (
                  <>
                    <Upload className="h-7 w-7 mx-auto text-ink-muted" aria-hidden="true" />
                    <p className="mt-2.5 text-sm font-medium text-ink">
                      Drop an audio file here, or click to browse
                    </p>
                    <p className="mt-1 text-xs text-ink-muted">
                      Supports MP3, WAV, and M4A up to {MAX_UPLOAD_SIZE_MB} MiB
                    </p>
                  </>
                )}
              </div>

              <div>
                <label
                  htmlFor="recording-title-input"
                  className="block text-xs font-medium text-ink-secondary mb-1.5"
                >
                  Recording title
                </label>
                <input
                  id="recording-title-input"
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g., System Design Lecture 04"
                  maxLength={255}
                  disabled={isBusy || phase === 'completion_failed'}
                  className="w-full h-10 rounded-xl border border-border-strong bg-surface px-3.5 text-sm text-ink placeholder:text-ink-muted focus:border-mauve-bark focus:outline-none focus:ring-2 focus:ring-mauve-bark/15 disabled:bg-surface-muted"
                />
              </div>

              {(isBusy || progress > 0) && phase !== 'error' && (
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-ink-secondary">
                      {phase === 'initiating' && 'Preparing private upload URL...'}
                      {phase === 'uploading' && 'Uploading audio directly to storage...'}
                      {phase === 'completing' && 'Verifying upload and queueing job...'}
                    </span>
                    <span className="font-mono text-ink-muted tabular-nums">
                      {progress}%
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-surface-muted">
                    <div
                      className="h-full bg-burnt-peach transition-[width] duration-150"
                      style={{ width: `${Math.max(phase === 'initiating' ? 8 : progress, 4)}%` }}
                    />
                  </div>
                </div>
              )}

              {error && (
                <div className="flex items-start gap-2.5 rounded-lg bg-danger-soft border border-danger-border p-3 text-xs text-danger">
                  <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
                  <div className="space-y-2">
                    <p>{error}</p>
                    {phase === 'completion_failed' && createdRecordingId && (
                      <div className="flex flex-wrap gap-2">
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => runCompleteUpload(createdRecordingId)}
                        >
                          Retry completion
                        </Button>
                        <Button
                          variant="dangerOutline"
                          size="sm"
                          disabled={cleaningUp}
                          onClick={() => cleanupOrphanRecording(createdRecordingId)}
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                          {cleaningUp ? 'Removing...' : 'Discard upload'}
                        </Button>
                      </div>
                    )}
                    {phase === 'error' && createdRecordingId && (
                      <Button
                        variant="dangerOutline"
                        size="sm"
                        disabled={cleaningUp}
                        onClick={() => cleanupOrphanRecording(createdRecordingId)}
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        {cleaningUp ? 'Removing...' : 'Remove incomplete entry'}
                      </Button>
                    )}
                  </div>
                </div>
              )}

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-border">
                {phase === 'uploading' ? (
                  <Button variant="dangerOutline" size="sm" onClick={handleCancelUpload}>
                    Cancel upload
                  </Button>
                ) : (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={handleClose}
                    disabled={isBusy || cleaningUp}
                  >
                    Close
                  </Button>
                )}
                {phase !== 'completion_failed' && (
                  <Button
                    type="submit"
                    variant="primary"
                    size="sm"
                    disabled={isBusy || !file || !title.trim() || cleaningUp}
                  >
                    <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                    {isBusy ? 'Uploading...' : 'Upload recording'}
                  </Button>
                )}
              </div>
            </>
          )}
        </form>
      </div>
    </div>
  );
}
