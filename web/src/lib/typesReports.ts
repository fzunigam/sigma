import type { CategoryColor, MovementKind } from './types';

// Reports: how the money moved over a period.

export type ReportRange = '1m' | '3m' | '6m' | '12m' | 'year' | 'all';

export interface MonthFlow {
  month: string;
  income: number;
  expense: number;
  net: number;
  /** Percent of income kept; `null` when nothing came in. */
  savings_rate: number | null;
}

/** Balances at the end of a month. `debt` is what the cards owe. */
export interface MonthBalance {
  month: string;
  available: number;
  debt: number;
  net_worth: number;
}

export interface Overview {
  range: ReportRange;
  account_id: string | null;
  months: MonthFlow[];
  totals: { income: number; expense: number; net: number; savings_rate: number | null };
  balances: MonthBalance[];
}

export interface CategoryRow {
  /** `null` is the "Sin categoría" bucket. */
  category_id: string | null;
  name: string;
  color: CategoryColor | null;
  total: number;
  count: number;
  /** Percent of the period's total. */
  share: number;
  monthly_average: number;
  previous_total: number;
  /** Percent against the period before; `null` when there was nothing to compare. */
  change: number | null;
}

export interface CategoryReport {
  kind: MovementKind;
  from: string;
  to: string;
  months: number;
  total: number;
  count: number;
  previous: { from: string; to: string; total: number; change: number | null };
  items: CategoryRow[];
}

export interface MerchantRow {
  key: string;
  name: string;
  total: number;
  count: number;
  average: number;
  monthly_average: number;
  share: number;
  last_date: string;
}

export interface MerchantReport {
  kind: MovementKind;
  from: string;
  to: string;
  months: number;
  total: number;
  items: MerchantRow[];
}

