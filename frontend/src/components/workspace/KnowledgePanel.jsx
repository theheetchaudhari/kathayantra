import { useMemo } from 'react';
import {
  CheckSquare,
  HelpCircle,
  Lightbulb,
  Play,
  Search,
  Sparkles,
  Scale,
} from 'lucide-react';
import { formatTimestampMs, getItemTypeMeta } from '../../lib/format.js';
import { useWorkspaceStore } from '../../stores/workspaceStore.js';
import { ItemTypeBadge } from '../ui/Badge.jsx';
import { TopicTree } from './TopicTree.jsx';

const TYPE_FILTERS = [
  { key: 'all', label: 'All', icon: Sparkles },
  { key: 'fact', label: 'Facts', icon: Lightbulb },
  { key: 'decision', label: 'Decisions', icon: Scale },
  { key: 'question', label: 'Questions', icon: HelpCircle },
  { key: 'action_item', label: 'Action items', icon: CheckSquare },
];

function findTopicNode(nodes, targetId) {
  for (const node of nodes || []) {
    if (node.id === targetId) return node;
    const found = findTopicNode(node.children, targetId);
    if (found) return found;
  }
  return null;
}

function collectTopicSubtreeIds(node, acc = new Set()) {
  if (!node) return acc;
  acc.add(node.id);
  for (const child of node.children || []) {
    collectTopicSubtreeIds(child, acc);
  }
  return acc;
}

function EvidenceChips({ evidence = [], ownerKey }) {
  const highlightedEvidenceKey = useWorkspaceStore((s) => s.highlightedEvidenceKey);
  const requestSeek = useWorkspaceStore((s) => s.requestSeek);

  if (!evidence.length) return null;

  return (
    <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
      {evidence.map((ev) => {
        const evidenceKey = `${ownerKey}:${ev.transcript_segment_id}`;
        const isHighlighted = highlightedEvidenceKey === evidenceKey;
        return (
          <button
            key={evidenceKey}
            type="button"
            onClick={() =>
              requestSeek({
                timeMs: ev.start_ms,
                autoPlay: true,
                segmentId: ev.transcript_segment_id,
                segmentIndex: ev.segment_index,
                evidenceKey,
              })
            }
            title={ev.text}
            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold transition-colors cursor-pointer tabular-nums ${
              isHighlighted
                ? 'border-mauve-bark bg-mauve-bark text-canvas'
                : 'border-border-strong bg-canvas text-mauve-bark hover:border-burnt-peach hover:bg-brand-soft hover:text-brand-text'
            }`}
          >
            <Play className="h-2.5 w-2.5 fill-current shrink-0" aria-hidden="true" />
            <span>{formatTimestampMs(ev.start_ms)}</span>
            {ev.speaker_label && (
              <span className={isHighlighted ? 'text-canvas/80' : 'text-ink-muted'}>
                · {ev.speaker_label}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}

export function KnowledgePanel({ knowledge }) {
  const selectedTopicId = useWorkspaceStore((s) => s.selectedTopicId);
  const knowledgeTypeFilter = useWorkspaceStore((s) => s.knowledgeTypeFilter);
  const setKnowledgeTypeFilter = useWorkspaceStore((s) => s.setKnowledgeTypeFilter);
  const searchQuery = useWorkspaceStore((s) => s.searchQuery);
  const setSearchQuery = useWorkspaceStore((s) => s.setSearchQuery);

  const selectedTopic = useMemo(() => {
    if (!selectedTopicId || !knowledge?.topics) return null;
    return findTopicNode(knowledge.topics, selectedTopicId);
  }, [knowledge, selectedTopicId]);

  const scopedTopicIds = useMemo(() => {
    if (!selectedTopic) return null;
    return collectTopicSubtreeIds(selectedTopic);
  }, [selectedTopic]);

  const visibleItems = useMemo(() => {
    const allItems = knowledge?.knowledge_items || [];
    const q = searchQuery.trim().toLowerCase();
    return allItems.filter((item) => {
      if (scopedTopicIds && (!item.topic_id || !scopedTopicIds.has(item.topic_id))) {
        return false;
      }
      if (knowledgeTypeFilter !== 'all' && item.item_type !== knowledgeTypeFilter) {
        return false;
      }
      if (q) {
        const matchesContent = item.content.toLowerCase().includes(q);
        const matchesEvidence = (item.evidence || []).some((ev) =>
          ev.text.toLowerCase().includes(q)
        );
        return matchesContent || matchesEvidence;
      }
      return true;
    });
  }, [knowledge, scopedTopicIds, knowledgeTypeFilter, searchQuery]);

  const counts = knowledge?.counts || {};

  return (
    <div className="flex flex-col gap-4 h-full">
      {/* Overview card (also shows counts cleanly when overview text is absent) */}
      <section
        aria-label="Recording overview"
        className="rounded-2xl border border-border bg-surface p-4 sm:p-5 shadow-card"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-mauve-bark">
            Overview
          </h2>
          <div className="flex flex-wrap gap-x-3.5 gap-y-1 text-xs font-medium text-ink-muted tabular-nums">
            <span>{counts.topics ?? 0} topics</span>
            <span>{counts.knowledge_items ?? 0} items</span>
            <span>{counts.evidence_links ?? 0} evidence links</span>
          </div>
        </div>
        {knowledge?.overview && (
          <p className="mt-2 text-sm text-ink leading-relaxed indic-text">
            {knowledge.overview}
          </p>
        )}
      </section>

      {/* Topics + items split inside knowledge pane */}
      <div className="grid gap-4 lg:grid-cols-[240px_minmax(0,1fr)] flex-1 min-h-0">
        <aside className="rounded-2xl border border-border bg-surface p-3.5 shadow-card h-fit lg:sticky lg:top-[84px]">
          <TopicTree
            topics={knowledge?.topics || []}
            totalItemsCount={knowledge?.knowledge_items?.length || 0}
          />
        </aside>

        <div className="space-y-4 min-w-0">
          {selectedTopic && (
            <section className="rounded-2xl border border-sand-border bg-sand-soft/55 p-4">
              <h3 className="text-sm font-semibold text-ink indic-text">
                {selectedTopic.title}
              </h3>
              {selectedTopic.summary && (
                <p className="mt-1 text-xs text-ink-secondary leading-relaxed indic-text">
                  {selectedTopic.summary}
                </p>
              )}
              <EvidenceChips
                evidence={selectedTopic.evidence}
                ownerKey={`topic:${selectedTopic.id}`}
              />
            </section>
          )}

          {/* Filter pills & search */}
          <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Filter knowledge items">
              {TYPE_FILTERS.map(({ key, label, icon: Icon }) => {
                const active = knowledgeTypeFilter === key;
                const count =
                  key === 'all'
                    ? (knowledge?.knowledge_items?.length ?? 0)
                    : (counts[key] ?? 0);
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setKnowledgeTypeFilter(key)}
                    className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold transition-colors cursor-pointer ${
                      active
                        ? 'border-mauve-bark bg-mauve-bark text-canvas'
                        : 'border-border bg-surface text-ink-secondary hover:bg-surface-muted hover:text-ink'
                    }`}
                  >
                    <Icon className="h-3 w-3" aria-hidden="true" />
                    <span>{label}</span>
                    <span
                      className={`text-[10px] tabular-nums ${
                        active ? 'text-apricot-cream' : 'text-ink-muted'
                      }`}
                    >
                      {count}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="relative w-full sm:w-48">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-ink-muted"
                aria-hidden="true"
              />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Filter items..."
                aria-label="Filter knowledge items"
                className="w-full h-8 rounded-full border border-border-strong bg-surface pl-8 pr-3 text-xs text-ink placeholder:text-ink-muted focus:border-mauve-bark focus:outline-none focus:ring-2 focus:ring-mauve-bark/15"
              />
            </div>
          </div>

          {/* Knowledge item list */}
          {visibleItems.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-border-strong bg-surface p-8 text-center">
              <p className="text-sm text-ink-secondary">
                {(knowledge?.knowledge_items?.length || 0) === 0
                  ? 'No knowledge items were extracted from this recording.'
                  : `No ${
                      knowledgeTypeFilter === 'all'
                        ? 'items'
                        : getItemTypeMeta(knowledgeTypeFilter).pluralLabel.toLowerCase()
                    } match the current selection.`}
              </p>
            </div>
          ) : (
            <ul className="space-y-2.5">
              {visibleItems.map((item) => (
                <li
                  key={item.id}
                  className="rounded-2xl border border-border bg-surface p-4 shadow-card transition-colors hover:border-sand-border"
                >
                  <div className="flex items-center justify-between gap-2">
                    <ItemTypeBadge itemType={item.item_type} />
                    {typeof item.confidence === 'number' && (
                      <span className="font-mono text-[11px] text-ink-muted tabular-nums">
                        {Math.round(item.confidence * 100)}% confidence
                      </span>
                    )}
                  </div>
                  <p className="mt-2 text-sm text-ink leading-relaxed indic-text">
                    {item.content}
                  </p>
                  <EvidenceChips
                    evidence={item.evidence}
                    ownerKey={`item:${item.id}`}
                  />
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
