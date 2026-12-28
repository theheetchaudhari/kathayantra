import { apiRequest } from './apiClient.js';
import {
  audioUrlResponseSchema,
  completeUploadResponseSchema,
  createRecordingResponseSchema,
  knowledgeResponseSchema,
  recordingListSchema,
  recordingSchema,
  recordingStatusResponseSchema,
  retryRecordingResponseSchema,
  transcriptListSchema,
} from './schemas.js';

export function listRecordings({ limit = 50, offset = 0, signal } = {}) {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  return apiRequest(`/api/v1/recordings?${params.toString()}`, {
    schema: recordingListSchema,
    signal,
  });
}

export function getRecording(recordingId, { signal } = {}) {
  return apiRequest(`/api/v1/recordings/${recordingId}`, {
    schema: recordingSchema,
    signal,
  });
}

export function createRecording(payload, { signal } = {}) {
  return apiRequest('/api/v1/recordings', {
    method: 'POST',
    body: payload,
    schema: createRecordingResponseSchema,
    signal,
  });
}

export function completeRecordingUpload(recordingId, { signal } = {}) {
  return apiRequest(`/api/v1/recordings/${recordingId}/complete-upload`, {
    method: 'POST',
    schema: completeUploadResponseSchema,
    signal,
  });
}

export function deleteRecording(recordingId) {
  return apiRequest(`/api/v1/recordings/${recordingId}`, {
    method: 'DELETE',
  });
}

export function getRecordingAudioUrl(recordingId, { signal } = {}) {
  return apiRequest(`/api/v1/recordings/${recordingId}/audio-url`, {
    schema: audioUrlResponseSchema,
    signal,
  });
}

export function getRecordingStatus(recordingId, { signal } = {}) {
  return apiRequest(`/api/v1/recordings/${recordingId}/status`, {
    schema: recordingStatusResponseSchema,
    signal,
  });
}

export function retryRecording(recordingId, stage = null) {
  return apiRequest(`/api/v1/recordings/${recordingId}/retry`, {
    method: 'POST',
    body: stage ? { stage } : undefined,
    schema: retryRecordingResponseSchema,
  });
}

export function getRecordingTranscript(
  recordingId,
  { limit = 50, offset = 0, signal } = {}
) {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  return apiRequest(`/api/v1/recordings/${recordingId}/transcript?${params.toString()}`, {
    schema: transcriptListSchema,
    signal,
  });
}

export function getRecordingKnowledge(recordingId, { signal } = {}) {
  return apiRequest(`/api/v1/recordings/${recordingId}/knowledge`, {
    schema: knowledgeResponseSchema,
    signal,
  });
}

/**
 * Upload audio directly to private Supabase Storage via the backend-issued signed URL.
 * Uses XMLHttpRequest so callers receive byte-accurate upload progress and abort support.
 */
export function uploadAudioDirectToStorage({
  uploadUrl,
  file,
  contentType,
  onProgress,
  signal,
}) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();

    const handleAbort = () => {
      xhr.abort();
      const abortError = new Error('Upload cancelled.');
      abortError.name = 'AbortError';
      reject(abortError);
    };

    if (signal) {
      if (signal.aborted) {
        handleAbort();
        return;
      }
      signal.addEventListener('abort', handleAbort, { once: true });
    }

    const cleanup = () => {
      if (signal) {
        signal.removeEventListener('abort', handleAbort);
      }
    };

    xhr.open('PUT', uploadUrl, true);
    xhr.setRequestHeader('Content-Type', contentType || file.type || 'application/octet-stream');

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && typeof onProgress === 'function') {
        const percent = Math.min(100, Math.round((event.loaded / event.total) * 100));
        onProgress(percent, event.loaded, event.total);
      }
    };

    xhr.onload = () => {
      cleanup();
      if (xhr.status >= 200 && xhr.status < 300) {
        if (typeof onProgress === 'function') {
          onProgress(100, file.size, file.size);
        }
        resolve();
        return;
      }
      const isExpired = xhr.status === 400 || xhr.status === 401 || xhr.status === 403;
      const err = new Error(
        isExpired
          ? 'The signed upload URL expired or was rejected by storage. Please start a fresh upload.'
          : `Storage upload failed with status ${xhr.status}. Please try again.`
      );
      err.status = xhr.status;
      err.expired = isExpired;
      reject(err);
    };

    xhr.onerror = () => {
      cleanup();
      const err = new Error(
        'Network error while uploading audio directly to storage. Please check your connection and try again.'
      );
      err.status = 0;
      reject(err);
    };

    xhr.onabort = () => {
      cleanup();
    };

    xhr.send(file);
  });
}
