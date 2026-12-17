/**
 * The two quick actions of the review flow — confirm and categorise — update the
 * cache first so the list answers on the same frame, and put everything back if
 * the server refuses.
 */
import { useMutation, useQueryClient, type QueryKey } from '@tanstack/react-query';
import { api } from './api';
import { invalidateMoney, keys } from './queries';
import type { Activity, ActivityCounts, ActivityFilters, Category, ReviewStatus, Summary } from './types';

export interface BulkChange {
  ids: string[];
  review_status?: ReviewStatus;
  /** `null` clears the category; `undefined` leaves it alone. */
  category_id?: string | null;
}

type Snapshot = [QueryKey, unknown][];

/**
 * Applies a confirm/categorise to the cached lists and counters before the
 * server answers, and puts everything back if it refuses. Rows that no longer
 * match the filter of the list they sit in (a confirmed row on "Por revisar")
 * leave it at once.
 */
export function useBulkChange(categories: Category[], onError: (text: string) => void) {
  const client = useQueryClient();

  return useMutation({
    mutationFn: (change: BulkChange) => api.bulkUpdate(change),

    onMutate: async (change) => {
      await Promise.all(
        [keys.activity, keys.counts, keys.summary].map((queryKey) =>
          client.cancelQueries({ queryKey }),
        ),
      );
      const snapshot: Snapshot = [
        ...client.getQueriesData({ queryKey: keys.activity }),
        ...client.getQueriesData({ queryKey: keys.counts }),
        ...client.getQueriesData({ queryKey: keys.summary }),
      ];

      const targets = new Set(change.ids);
      const category =
        change.category_id ? categories.find((item) => item.id === change.category_id) : undefined;
      const known = new Map<string, Activity>();
      const apply = (row: Activity): Activity => {
        let next = row;
        if (change.review_status) {
          next = {
            ...next,
            review_status: change.review_status,
            pending:
              row.record === 'movement' ? Number(change.review_status === 'to_review') : row.pending,
          };
        }
        if (change.category_id !== undefined && row.record === 'movement') {
          next = {
            ...next,
            category_id: change.category_id,
            category_name: category?.name ?? null,
            category_color: category?.color ?? null,
          };
        }
        return next;
      };

      for (const [key, rows] of client.getQueriesData<Activity[]>({ queryKey: keys.activity })) {
        if (!rows) continue;
        const filters = (key[1] ?? {}) as ActivityFilters;
        const next: Activity[] = [];
        for (const row of rows) {
          if (!targets.has(row.id)) {
            next.push(row);
            continue;
          }
          known.set(row.id, row);
          const updated = apply(row);
          const stays =
            (!filters.review_status || updated.review_status === filters.review_status) &&
            (!filters.uncategorized || updated.category_id === null) &&
            (!filters.category_id || updated.category_id === filters.category_id);
          if (stays) next.push(updated);
        }
        client.setQueryData(key, next);
      }

      // Counters: what moves in or out of "Por revisar" and "Sin categoría".
      let review = 0;
      let uncategorized = 0;
      for (const row of known.values()) {
        const after = apply(row);
        review += Number(after.review_status === 'to_review') - Number(row.review_status === 'to_review');
        if (row.record === 'movement') {
          uncategorized += Number(after.category_id === null) - Number(row.category_id === null);
        }
      }
      client.setQueriesData<ActivityCounts>({ queryKey: keys.counts }, (counts) =>
        counts
          ? {
              ...counts,
              to_review: counts.to_review + review,
              uncategorized: counts.uncategorized + uncategorized,
            }
          : counts,
      );
      client.setQueryData<Summary>(keys.summary, (summary) =>
        summary ? { ...summary, to_review: summary.to_review + review } : summary,
      );

      return { snapshot };
    },

    onError: (caught, _change, context) => {
      for (const [key, data] of context?.snapshot ?? []) client.setQueryData(key, data);
      onError(caught instanceof Error ? caught.message : 'No se pudo guardar el cambio.');
    },

    onSettled: () => invalidateMoney(client),
  });
}
