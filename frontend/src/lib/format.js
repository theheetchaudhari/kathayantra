// Exact audio allowlist aligned with backend/app/core/lifecycle.py and Supabase Storage bucket
export const MAX_UPLOAD_SIZE_MB = 50;
export const MAX_UPLOAD_SIZE_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024;

export const MIME_TO_FAMILY = {
  'audio/mpeg': 'mp3',
  'audio/mp3': 'mp3',
  'audio/wav': 'wav',
  'audio/x-wav': 'wav',
  'audio/wave': 'wav',
  'audio/mp4': 'm4a',
  'audio/x-m4a': 'm4a',
  'audio/m4a': 'm4a',
  'audio/aac': 'm4a',
};

export const EXTENSION_TO_DEFAULT_MIME = {
  '.mp3': 'audio/mpeg',
  '.wav': 'audio/wav',
  '.m4a': 'audio/mp4',
};

export const EXTENSION_TO_FAMILY = {
  '.mp3': 'mp3',
  '.wav': 'wav',
  '.m4a': 'm4a',
};

export const PROCESSING_STAGES = [
  { key: 'transcription', label: 'Transcription', description: 'Speech-to-text with timestamps' },
  { key: 'chunking', label: 'Chunking', description: 'Segment-aware context grouping' },
  { key: 'extraction', label: 'Extraction', description: 'Topics & knowledge candidates' },
  { key: 'merging', label: 'Merging', description: 'Global hierarchy & overview' },
  { key: 'validation', label: 'Validation', description: 'Deterministic evidence grounding' },
];

export const ACTIVE_RECORDING_STATUSES = new Set(['queued', 'processing']);

export function isActiveProcessingStatus(status) {
  return ACTIVE_RECORDING_STATUSES.has(status);
}

export function normalizeAudioMimeType(file) {
  const rawMime = (file?.type || '').split(';')[0].trim().toLowerCase();
  if (rawMime && MIME_TO_FAMILY[rawMime]) {
    return rawMime;
  }
  const lowerName = (file?.name || '').toLowerCase();
  const dotIdx = lowerName.lastIndexOf('.');
  if (dotIdx !== -1) {
    const ext = lowerName.slice(dotIdx);
    if (EXTENSION_TO_DEFAULT_MIME[ext]) {
      return EXTENSION_TO_DEFAULT_MIME[ext];
    }
  }
  return rawMime || '';
}

export function validateAudioFile(file) {
  if (!file) {
    return { valid: false, error: 'Please select an MP3, WAV, or M4A audio file.' };
  }
  if (file.size <= 0) {
    return { valid: false, error: 'The selected audio file is empty.' };
  }
  if (file.size > MAX_UPLOAD_SIZE_BYTES) {
    return {
      valid: false,
      error: `File exceeds the ${MAX_UPLOAD_SIZE_MB} MiB maximum upload limit.`,
    };
  }

  const lowerName = (file.name || '').toLowerCase();
  const dotIdx = lowerName.lastIndexOf('.');
  const ext = dotIdx !== -1 ? lowerName.slice(dotIdx) : '';
  const mimeType = normalizeAudioMimeType(file);
  const mimeFamily = MIME_TO_FAMILY[mimeType];

  if (!mimeFamily) {
    return {
      valid: false,
      error: 'Unsupported format. Please upload an MP3, WAV, or M4A audio file.',
    };
  }

  if (ext) {
    const extFamily = EXTENSION_TO_FAMILY[ext];
    if (!extFamily) {
      return {
        valid: false,
        error: 'Only .mp3, .wav, and .m4a audio files are supported.',
      };
    }
    if (extFamily !== mimeFamily) {
      return {
        valid: false,
        error: `File extension "${ext}" does not match detected MIME type "${mimeType}".`,
      };
    }
  }

  return { valid: true, mimeType, family: mimeFamily };
}

export function formatTimestampMs(ms) {
  if (typeof ms !== 'number' || !Number.isFinite(ms) || ms < 0) {
    return '0:00';
  }
  const totalSeconds = Math.floor(ms / 1000);
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  if (hours > 0) {
    return `${hours}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
  }
  return `${minutes}:${String(seconds).padStart(2, '0')}`;
}

export function formatDurationSeconds(seconds) {
  if (typeof seconds !== 'number' || !Number.isFinite(seconds) || seconds <= 0) {
    return '—';
  }
  return formatTimestampMs(seconds * 1000);
}

export function formatBytes(bytes) {
  if (typeof bytes !== 'number' || !Number.isFinite(bytes) || bytes <= 0) {
    return '—';
  }
  const units = ['B', 'KB', 'MB', 'GB'];
  let value = bytes;
  let unitIdx = 0;
  while (value >= 1024 && unitIdx < units.length - 1) {
    value /= 1024;
    unitIdx += 1;
  }
  return `${value >= 10 || unitIdx === 0 ? value.toFixed(0) : value.toFixed(1)} ${units[unitIdx]}`;
}

export function formatDateTime(isoString) {
  if (!isoString) return '—';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return '—';
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(date);
}

export function deriveTitleFromFilename(filename) {
  if (!filename) return '';
  const withoutExt = filename.replace(/\.[^/.]+$/, '');
  return withoutExt.replace(/[_-]+/g, ' ').replace(/\s+/g, ' ').trim();
}

export function getStatusMeta(status) {
  switch (status) {
    case 'completed':
      return {
        label: 'Completed',
        className: 'bg-decision-soft text-decision border-decision-border',
        dotClassName: 'bg-decision',
      };
    case 'processing':
      return {
        label: 'Processing',
        className: 'bg-info-soft text-info border-info-border',
        dotClassName: 'bg-info animate-pulse',
      };
    case 'queued':
      return {
        label: 'Queued',
        className: 'bg-brand-soft text-brand-text border-brand-border',
        dotClassName: 'bg-brand animate-pulse',
      };
    case 'uploading':
      return {
        label: 'Uploading',
        className: 'bg-warning-soft text-warning border-warning-border',
        dotClassName: 'bg-warning',
      };
    case 'failed':
      return {
        label: 'Failed',
        className: 'bg-danger-soft text-danger border-danger-border',
        dotClassName: 'bg-danger',
      };
    case 'running':
      return {
        label: 'Running',
        className: 'bg-info-soft text-info border-info-border',
        dotClassName: 'bg-info animate-pulse',
      };
    case 'pending':
      return {
        label: 'Pending',
        className: 'bg-sand-soft text-mauve-bark border-sand-border',
        dotClassName: 'bg-golden-sand',
      };
    default:
      return {
        label: 'Not started',
        className: 'bg-surface-muted text-ink-muted border-border',
        dotClassName: 'bg-border-strong',
      };
  }
}

export function getItemTypeMeta(itemType) {
  switch (itemType) {
    case 'fact':
      return {
        label: 'Fact',
        pluralLabel: 'Facts',
        className: 'bg-fact-soft text-fact border-fact-border',
        dotClassName: 'bg-fact',
      };
    case 'decision':
      return {
        label: 'Decision',
        pluralLabel: 'Decisions',
        className: 'bg-decision-soft text-decision border-decision-border',
        dotClassName: 'bg-decision',
      };
    case 'question':
      return {
        label: 'Question',
        pluralLabel: 'Questions',
        className: 'bg-question-soft text-question border-question-border',
        dotClassName: 'bg-question',
      };
    case 'action_item':
      return {
        label: 'Action item',
        pluralLabel: 'Action items',
        className: 'bg-action-soft text-action border-action-border',
        dotClassName: 'bg-action',
      };
    default:
      return {
        label: itemType,
        pluralLabel: itemType,
        className: 'bg-surface-muted text-ink-secondary border-border',
        dotClassName: 'bg-ink-muted',
      };
  }
}
