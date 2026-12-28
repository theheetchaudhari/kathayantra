import { ChevronDown, ChevronRight, FolderTree } from 'lucide-react';
import { useWorkspaceStore } from '../../stores/workspaceStore.js';

function countDescendantItems(node) {
  let total = node.knowledge_items?.length || 0;
  for (const child of node.children || []) {
    total += countDescendantItems(child);
  }
  return total;
}

function collectTopicIds(nodes, acc = []) {
  for (const node of nodes || []) {
    acc.push(node.id);
    if (node.children?.length) {
      collectTopicIds(node.children, acc);
    }
  }
  return acc;
}

function TopicRow({ node, depth = 0 }) {
  const selectedTopicId = useWorkspaceStore((s) => s.selectedTopicId);
  const selectTopic = useWorkspaceStore((s) => s.selectTopic);
  const isExpanded = useWorkspaceStore((s) => s.expandedTopicIds[node.id] !== false);
  const toggleTopicExpanded = useWorkspaceStore((s) => s.toggleTopicExpanded);

  const hasChildren = (node.children?.length || 0) > 0;
  const isSelected = selectedTopicId === node.id;
  const itemCount = countDescendantItems(node);

  return (
    <li>
      <div
        className={`flex items-center gap-1 rounded-xl pr-2 transition-colors ${
          isSelected
            ? 'bg-sand-soft text-ink font-semibold'
            : 'text-ink-secondary hover:bg-surface-muted hover:text-ink'
        }`}
        style={{ paddingLeft: `${depth * 14 + 4}px` }}
      >
        {hasChildren ? (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              toggleTopicExpanded(node.id);
            }}
            aria-label={`${isExpanded ? 'Collapse' : 'Expand'} ${node.title}`}
            className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-ink-muted hover:bg-surface-hover hover:text-ink cursor-pointer"
          >
            {isExpanded ? (
              <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            )}
          </button>
        ) : (
          <span className="inline-block h-6 w-6 shrink-0" aria-hidden="true" />
        )}

        <button
          type="button"
          onClick={() => selectTopic(node.id)}
          className="flex flex-1 min-w-0 items-center justify-between gap-2 py-1.5 text-left text-xs cursor-pointer"
        >
          <span className="truncate indic-text">{node.title}</span>
          {itemCount > 0 && (
            <span
              className={`shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-semibold tabular-nums ${
                isSelected ? 'bg-mauve-bark/12 text-mauve-bark' : 'bg-surface-muted text-ink-muted'
              }`}
            >
              {itemCount}
            </span>
          )}
        </button>
      </div>

      {hasChildren && isExpanded && (
        <ul className="mt-0.5 space-y-0.5">
          {node.children.map((child) => (
            <TopicRow key={child.id} node={child} depth={depth + 1} />
          ))}
        </ul>
      )}
    </li>
  );
}

export function TopicTree({ topics = [], totalItemsCount = 0 }) {
  const selectedTopicId = useWorkspaceStore((s) => s.selectedTopicId);
  const selectTopic = useWorkspaceStore((s) => s.selectTopic);
  const expandAllTopics = useWorkspaceStore((s) => s.expandAllTopics);
  const collapseAllTopics = useWorkspaceStore((s) => s.collapseAllTopics);

  const allIds = collectTopicIds(topics);

  return (
    <nav aria-label="Topic hierarchy" className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <h3 className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.12em] text-mauve-bark">
          <FolderTree className="h-3.5 w-3.5" aria-hidden="true" />
          Topics
        </h3>
        {allIds.length > 0 && (
          <div className="flex items-center gap-2 text-[11px] text-ink-muted">
            <button
              type="button"
              onClick={() => expandAllTopics(allIds)}
              className="hover:text-brand-text cursor-pointer"
            >
              Expand
            </button>
            <span aria-hidden="true">·</span>
            <button
              type="button"
              onClick={() => collapseAllTopics(allIds)}
              className="hover:text-brand-text cursor-pointer"
            >
              Collapse
            </button>
          </div>
        )}
      </div>

      <ul className="space-y-0.5">
        <li>
          <button
            type="button"
            onClick={() => selectTopic(null)}
            className={`flex w-full items-center justify-between gap-2 rounded-xl px-2.5 py-1.5 text-left text-xs transition-colors cursor-pointer ${
              selectedTopicId === null
                ? 'bg-sand-soft text-ink font-semibold'
                : 'text-ink-secondary hover:bg-surface-muted hover:text-ink'
            }`}
          >
            <span>All topics</span>
            <span
              className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold tabular-nums ${
                selectedTopicId === null
                  ? 'bg-mauve-bark/12 text-mauve-bark'
                  : 'bg-surface-muted text-ink-muted'
              }`}
            >
              {totalItemsCount}
            </span>
          </button>
        </li>

        {topics.map((topic) => (
          <TopicRow key={topic.id} node={topic} depth={0} />
        ))}
      </ul>

      {topics.length === 0 && (
        <p className="px-2.5 py-2 text-xs text-ink-muted">
          No hierarchical topics were extracted for this recording.
        </p>
      )}
    </nav>
  );
}
