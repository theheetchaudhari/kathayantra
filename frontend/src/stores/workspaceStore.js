import { create } from 'zustand';

const initialWorkspaceState = {
  activeRecordingId: null,
  selectedTopicId: null,
  selectedSegmentId: null,
  highlightedEvidenceKey: null,
  activeAudioTimeMs: 0,
  activeSegmentId: null,
  pendingSeekRequest: null,
  knowledgeTypeFilter: 'all',
  searchQuery: '',
  expandedTopicIds: {},
  autoScrollTranscript: true,
};

let seekSeq = 0;

export const useWorkspaceStore = create((set) => ({
  ...initialWorkspaceState,

  setActiveRecording: (recordingId) =>
    set((state) => {
      if (state.activeRecordingId === recordingId) {
        return state;
      }
      return {
        ...initialWorkspaceState,
        activeRecordingId: recordingId,
      };
    }),

  selectTopic: (topicId) => set({ selectedTopicId: topicId }),

  toggleTopicExpanded: (topicId) =>
    set((state) => ({
      expandedTopicIds: {
        ...state.expandedTopicIds,
        [topicId]: state.expandedTopicIds[topicId] === false ? true : false,
      },
    })),

  setTopicExpanded: (topicId, expanded) =>
    set((state) => ({
      expandedTopicIds: {
        ...state.expandedTopicIds,
        [topicId]: Boolean(expanded),
      },
    })),

  expandAllTopics: (topicIds) =>
    set(() => {
      const next = {};
      for (const id of topicIds) {
        next[id] = true;
      }
      return { expandedTopicIds: next };
    }),

  collapseAllTopics: (topicIds) =>
    set(() => {
      const next = {};
      for (const id of topicIds) {
        next[id] = false;
      }
      return { expandedTopicIds: next };
    }),

  selectSegment: (segmentId, evidenceKey = null) =>
    set({
      selectedSegmentId: segmentId,
      highlightedEvidenceKey: evidenceKey,
    }),

  requestSeek: ({
    timeMs,
    autoPlay = false,
    segmentId = null,
    segmentIndex = null,
    evidenceKey = null,
  }) => {
    const safeTimeMs = Math.max(0, Number.isFinite(timeMs) ? Math.floor(timeMs) : 0);
    seekSeq += 1;
    set({
      pendingSeekRequest: {
        seq: seekSeq,
        timeMs: safeTimeMs,
        autoPlay: Boolean(autoPlay),
        segmentId,
        segmentIndex: typeof segmentIndex === 'number' ? segmentIndex : null,
        evidenceKey,
      },
      activeAudioTimeMs: safeTimeMs,
      ...(segmentId ? { selectedSegmentId: segmentId } : {}),
      ...(evidenceKey !== undefined ? { highlightedEvidenceKey: evidenceKey } : {}),
    });
  },

  clearPendingSeek: (seq) =>
    set((state) => {
      if (!state.pendingSeekRequest || state.pendingSeekRequest.seq !== seq) {
        return state;
      }
      return { pendingSeekRequest: null };
    }),

  setActiveAudioState: (timeMs, segmentId) =>
    set((state) => {
      const nextTime = Math.max(0, Math.floor(timeMs));
      if (state.activeAudioTimeMs === nextTime && state.activeSegmentId === segmentId) {
        return state;
      }
      return {
        activeAudioTimeMs: nextTime,
        activeSegmentId: segmentId,
      };
    }),

  setKnowledgeTypeFilter: (filter) => set({ knowledgeTypeFilter: filter }),

  setSearchQuery: (query) => set({ searchQuery: query }),

  setAutoScrollTranscript: (enabled) => set({ autoScrollTranscript: Boolean(enabled) }),

  resetWorkspace: () => set({ ...initialWorkspaceState }),
}));
