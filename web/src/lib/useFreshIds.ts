import { useRef } from 'react';
import type { Activity } from './types';

/**
 * Ids that just appeared, so a movement just logged can be pointed out. Only a
 * small addition to a list that is otherwise the same counts: arriving at a
 * list, or paging to another month, is not news.
 */
export function useFreshIds(items: Activity[]): Set<string> {
  const last = useRef<{ items: Activity[]; ids: Set<string>; fresh: Set<string> } | null>(null);

  if (last.current?.items !== items) {
    const ids = new Set(items.map((item) => item.id));
    const before = last.current?.ids;
    const added = before ? [...ids].filter((id) => !before.has(id)) : [];
    const kept = ids.size - added.length;
    const fresh = added.length <= 2 && kept > 0 ? new Set(added) : new Set<string>();
    last.current = { items, ids, fresh };
  }

  return last.current.fresh;
}
