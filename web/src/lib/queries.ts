/**
 * Server state lives here, in react-query, instead of being copied into
 * component state and reloaded by hand. Reads are cached by what they ask for;
 * a write invalidates only the families of data it can have changed, and the
 * two quick actions of the review flow — confirm and categorise — update the
 * cache first so the list answers on the same frame.
 */
import {
  keepPreviousData,
  QueryClient,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryKey,
} from '@tanstack/react-query';
import { api } from './api';
import type {
  Activity,
  ActivityCounts,
  ActivityFilters,
  Category,
  MovementKind,
  ReportRange,
  ReviewStatus,
  Summary,
} from './types';

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 15_000, refetchOnWindowFocus: false, retry: false },
  },
});

export const keys = {
  summary: ['summary'] as const,
  categories: ['categories'] as const,
  activity: ['activity'] as const,
  counts: ['counts'] as const,
  rules: ['rules'] as const,
  imports: ['imports'] as const,
  reports: ['reports'] as const,
  reconciliations: ['reconciliations'] as const,
};

/** Money moved: the numbers, the lists, the reports and the closes may all be stale. */
export function invalidateMoney(client: QueryClient): void {
  for (const queryKey of [
    keys.summary,
    keys.activity,
    keys.counts,
    keys.reports,
    keys.reconciliations,
  ]) {
    void client.invalidateQueries({ queryKey });
  }
}

export function invalidateRules(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: keys.rules });
}

export function invalidateImports(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: keys.imports });
  invalidateMoney(client);
}

/** Categories changed: their names and colours are also printed on every row. */
export function invalidateCategories(client: QueryClient): void {
  for (const queryKey of [keys.categories, keys.activity, keys.counts]) {
    void client.invalidateQueries({ queryKey });
  }
}

export function useSummary(enabled: boolean) {
  return useQuery({ queryKey: keys.summary, queryFn: () => api.summary(), enabled });
}

export function useCategories(enabled = true) {
  return useQuery({
    queryKey: keys.categories,
    queryFn: () => api.categories(),
    enabled,
    staleTime: 60_000,
  });
}

export function useActivity(filters: ActivityFilters, enabled = true) {
  return useQuery({
    queryKey: [...keys.activity, filters],
    queryFn: () => api.movements(filters),
    enabled,
    placeholderData: keepPreviousData,
  });
}

export function useCounts(filters: ActivityFilters, enabled = true) {
  return useQuery({
    queryKey: [...keys.counts, filters],
    queryFn: () => api.movementCounts(filters),
    enabled,
    placeholderData: keepPreviousData,
  });
}

export function useRules(enabled = true) {
  return useQuery({
    queryKey: keys.rules,
    queryFn: () => api.rules(),
    enabled,
    staleTime: 30_000,
  });
}

export function useImports(enabled = true) {
  return useQuery({
    queryKey: keys.imports,
    queryFn: () => api.imports(),
    enabled,
  });
}

// --- Reports and reconciliations ---------------------------------------------

export function useOverview(range: ReportRange, accountId?: string, enabled = true) {
  return useQuery({
    queryKey: [...keys.reports, 'overview', range, accountId ?? null],
    queryFn: () => api.reportOverview(range, accountId),
    enabled,
    placeholderData: keepPreviousData,
  });
}

interface PeriodQuery {
  from: string;
  to: string;
  kind?: MovementKind;
  account_id?: string;
}

/** `null` waits: the period of "Todo" is not known until the overview answers. */
export function useCategoryReport(params: PeriodQuery | null) {
  return useQuery({
    queryKey: [...keys.reports, 'categories', params],
    queryFn: () => api.reportCategories(params!),
    enabled: params !== null,
    placeholderData: keepPreviousData,
  });
}

export function useMerchants(params: (PeriodQuery & { limit?: number }) | null) {
  return useQuery({
    queryKey: [...keys.reports, 'merchants', params],
    queryFn: () => api.reportMerchants(params!),
    enabled: params !== null,
    placeholderData: keepPreviousData,
  });
}

export function useReconciliationPreview(accountId: string, date?: string) {
  return useQuery({
    queryKey: [...keys.reconciliations, 'preview', accountId, date ?? null],
    queryFn: () => api.reconciliationPreview(accountId, date),
    placeholderData: keepPreviousData,
  });
}

export function useReconciliations(accountId?: string, limit?: number) {
  return useQuery({
    queryKey: [...keys.reconciliations, 'list', accountId ?? null, limit ?? null],
    queryFn: () => api.reconciliations({ account_id: accountId, limit }),
  });
}

export function useReconciliationMovements(id: string | null) {
  return useQuery({
    queryKey: [...keys.reconciliations, 'movements', id],
    queryFn: () => api.reconciliationMovements(id!),
    enabled: id !== null,
  });
}

// --- Confirm and categorise, optimistically ----------------------------------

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
