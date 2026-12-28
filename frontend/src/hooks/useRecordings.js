import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  deleteRecording,
  getRecording,
  getRecordingAudioUrl,
  getRecordingKnowledge,
  getRecordingStatus,
  getRecordingTranscript,
  listRecordings,
  retryRecording,
} from '../lib/recordingsApi.js';
import { isActiveProcessingStatus } from '../lib/format.js';

export const recordingKeys = {
  all: ['recordings'],
  list: (params) => ['recordings', 'list', params],
  detail: (id) => ['recordings', 'detail', id],
  status: (id) => ['recordings', 'status', id],
  transcript: (id, params) => ['recordings', 'transcript', id, params],
  knowledge: (id) => ['recordings', 'knowledge', id],
  audioUrl: (id) => ['recordings', 'audioUrl', id],
};

export function useRecordingsList({ limit = 50, offset = 0 } = {}) {
  return useQuery({
    queryKey: recordingKeys.list({ limit, offset }),
    queryFn: ({ signal }) => listRecordings({ limit, offset, signal }),
    refetchInterval: (query) => {
      const items = query.state.data?.items || [];
      return items.some((rec) => isActiveProcessingStatus(rec.status)) ? 5000 : false;
    },
  });
}

export function useRecording(recordingId) {
  return useQuery({
    queryKey: recordingKeys.detail(recordingId),
    queryFn: ({ signal }) => getRecording(recordingId, { signal }),
    enabled: Boolean(recordingId),
  });
}

export function useRecordingStatus(recordingId, { enabled = true } = {}) {
  return useQuery({
    queryKey: recordingKeys.status(recordingId),
    queryFn: ({ signal }) => getRecordingStatus(recordingId, { signal }),
    enabled: Boolean(recordingId) && enabled,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (!status) return false;
      return isActiveProcessingStatus(status) ? 3000 : false;
    },
  });
}

export function useRecordingTranscript(
  recordingId,
  { limit = 50, offset = 0, enabled = true } = {}
) {
  return useQuery({
    queryKey: recordingKeys.transcript(recordingId, { limit, offset }),
    queryFn: ({ signal }) =>
      getRecordingTranscript(recordingId, { limit, offset, signal }),
    enabled: Boolean(recordingId) && enabled,
    placeholderData: (prev) => prev,
  });
}

export function useRecordingKnowledge(recordingId, { enabled = true } = {}) {
  return useQuery({
    queryKey: recordingKeys.knowledge(recordingId),
    queryFn: ({ signal }) => getRecordingKnowledge(recordingId, { signal }),
    enabled: Boolean(recordingId) && enabled,
  });
}

export function useRecordingAudioUrl(recordingId, { enabled = true } = {}) {
  return useQuery({
    queryKey: recordingKeys.audioUrl(recordingId),
    queryFn: ({ signal }) => getRecordingAudioUrl(recordingId, { signal }),
    enabled: Boolean(recordingId) && enabled,
    staleTime: 60_000,
    gcTime: 180_000,
    retry: 1,
  });
}

export function useDeleteRecording() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (recordingId) => deleteRecording(recordingId),
    onSuccess: (_data, recordingId) => {
      queryClient.removeQueries({ queryKey: recordingKeys.detail(recordingId) });
      queryClient.removeQueries({ queryKey: recordingKeys.status(recordingId) });
      queryClient.removeQueries({ queryKey: ['recordings', 'transcript', recordingId] });
      queryClient.removeQueries({ queryKey: recordingKeys.knowledge(recordingId) });
      queryClient.removeQueries({ queryKey: recordingKeys.audioUrl(recordingId) });
      queryClient.invalidateQueries({ queryKey: recordingKeys.all });
    },
  });
}

export function useRetryRecording() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ recordingId, stage = null }) => retryRecording(recordingId, stage),
    onSuccess: (_data, { recordingId }) => {
      queryClient.invalidateQueries({ queryKey: recordingKeys.status(recordingId) });
      queryClient.invalidateQueries({ queryKey: recordingKeys.detail(recordingId) });
      queryClient.invalidateQueries({ queryKey: recordingKeys.all });
    },
  });
}
