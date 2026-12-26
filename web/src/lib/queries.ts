/**
 * Server state lives here, in react-query, instead of being copied into
 * component state and reloaded by hand. Reads are cached by what they ask for;
 * a write invalidates only the families of data it can have changed, and the
 * two quick actions of the review flow — confirm and categorise — update the
 * cache first so the list answers on the same frame.
 */
import { keepPreviousData, QueryClient, useQuery } from '@tanstack/react-query';
import { api } from './api';
import type { ActivityFilters, MovementKind, ReportRange } from './types';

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
  suggestions: ['suggestions'] as const,
  recurring: ['recurring'] as const,
  claims: ['claims'] as const,
  /** On its own: no movement changes a debt, and no debt changes anything else. */
  debts: ['debts'] as const,
};

/** Money moved: the numbers, the lists, the reports and the closes may all be stale. */
export function invalidateMoney(client: QueryClient): void {
  for (const queryKey of [
    keys.summary,
    keys.activity,
    keys.counts,
    keys.reports,
    keys.reconciliations,
    keys.suggestions,
    keys.recurring,
    keys.claims,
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

export function useClaims() {
  return useQuery({ queryKey: [...keys.claims, 'list'], queryFn: () => api.claims() });
}

export function useClaimMovements(id: string) {
  return useQuery({
    queryKey: [...keys.claims, 'movements', id],
    queryFn: () => api.claimMovements(id),
  });
}

export function useDebts(enabled = true) {
  return useQuery({ queryKey: keys.debts, queryFn: () => api.debts(), enabled });
}

// --- Automation across accounts -----------------------------------------------------

/** Movements that look like one payment recorded twice. Cheap, so it follows every change. */
export function useTransferSuggestions(enabled = true) {
  return useQuery({
    queryKey: keys.suggestions,
    queryFn: () => api.transferSuggestions(),
    enabled,
    staleTime: 5_000,
  });
}

export function useRecurring(enabled = true) {
  return useQuery({
    queryKey: keys.recurring,
    queryFn: () => api.recurring(),
    enabled,
  });
}
