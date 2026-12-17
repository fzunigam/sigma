import { currentPeriod, monthLabel, monthsAgoStart } from './format';
import type { ActivityFilters } from './types';

export type PeriodMode = 'month' | 'quarter' | 'year' | 'all';

export interface Period {
  mode: PeriodMode;
  /** The month shown when `mode` is `month`, as `YYYY-MM`. */
  month: string;
}

export const THIS_MONTH: Period = { mode: 'month', month: currentPeriod() };

export const PERIOD_OPTIONS: { value: PeriodMode; label: string }[] = [
  { value: 'month', label: 'Un mes' },
  { value: 'quarter', label: 'Últimos 3 meses' },
  { value: 'year', label: 'Este año' },
  { value: 'all', label: 'Todo' },
];

/** The part of the query that says which days to look at. */
export function periodFilters(period: Period): ActivityFilters {
  switch (period.mode) {
    case 'month':
      return { month: period.month };
    case 'quarter':
      return { date_from: monthsAgoStart(2) };
    case 'year':
      return { date_from: `${new Date().getFullYear()}-01-01` };
    default:
      return {};
  }
}

export function periodLabel(period: Period): string {
  switch (period.mode) {
    case 'month':
      return monthLabel(period.month);
    case 'quarter':
      return 'Últimos 3 meses';
    case 'year':
      return `Año ${new Date().getFullYear()}`;
    default:
      return 'Todo el historial';
  }
}

export function shiftMonth(month: string, delta: number): string {
  const [year, number] = month.split('-').map(Number);
  const shifted = new Date(year, number - 1 + delta, 1);
  return `${shifted.getFullYear()}-${String(shifted.getMonth() + 1).padStart(2, '0')}`;
}
