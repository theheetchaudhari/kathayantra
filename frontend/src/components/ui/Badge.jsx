import { getItemTypeMeta, getStatusMeta } from '../../lib/format.js';

export function StatusBadge({ status, className = '' }) {
  const meta = getStatusMeta(status);
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold border ${meta.className} ${className}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${meta.dotClassName}`} aria-hidden="true" />
      {meta.label}
    </span>
  );
}

export function ItemTypeBadge({ itemType, className = '' }) {
  const meta = getItemTypeMeta(itemType);
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold border ${meta.className} ${className}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${meta.dotClassName || 'bg-current'}`} aria-hidden="true" />
      {meta.label}
    </span>
  );
}
