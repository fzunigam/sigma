import type { KeyboardEvent } from 'react';
import type { Activity } from '../lib/types';
import { ActivityRow } from './ActivityRow';
import { EmptyState } from './EmptyState';
import { useFreshIds } from '../lib/useFreshIds';

interface Props {
  items: Activity[];
  onEdit?: (item: Activity) => void;
  emptyTitle: string;
  emptyHint?: string;
}

/**
 * A plain list of movements, for the overview. The Movimientos view draws the
 * same rows (`ActivityRow`) grouped by day with its own selection; between the
 * two they are the only places a movement is rendered.
 */
export function ActivityList({ items, onEdit, emptyTitle, emptyHint }: Props) {
  const fresh = useFreshIds(items);

  if (items.length === 0) {
    return <EmptyState title={emptyTitle} hint={emptyHint} />;
  }

  // ↑ ↓ move between rows, Enter opens the one in focus.
  function onKeyDown(event: KeyboardEvent<HTMLUListElement>) {
    const row = (event.target as HTMLElement).closest('li');
    if (!row || event.target !== row) return;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      const next = event.key === 'ArrowDown' ? row.nextElementSibling : row.previousElementSibling;
      (next as HTMLElement | null)?.focus();
    } else if (event.key === 'Enter' && onEdit) {
      const item = items.find((candidate) => candidate.id === row.dataset.id);
      if (item) onEdit(item);
    }
  }

  return (
    <ul className="@container divide-y divide-line" role="listbox" onKeyDown={onKeyDown}>
      {items.map((item, index) => (
        <ActivityRow
          key={item.id}
          item={item}
          showDate
          fresh={fresh.has(item.id)}
          tabIndex={index === 0 ? 0 : -1}
          onOpen={(row) => onEdit?.(row)}
        />
      ))}
    </ul>
  );
}
