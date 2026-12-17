import { currentPeriod, monthEnd, monthsAgoStart } from './format';
import type { ReportRange } from './types';

/** What the range selector of Reportes offers. */
export type ReportPeriod = 'month' | '3m' | '6m' | 'year' | 'all';

export const REPORT_PERIODS: { value: ReportPeriod; label: string }[] = [
  { value: 'month', label: 'Este mes' },
  { value: '3m', label: 'Últimos 3 meses' },
  { value: '6m', label: 'Últimos 6 meses' },
  { value: 'year', label: 'Este año' },
  { value: 'all', label: 'Todo' },
];

/**
 * The window the month-by-month charts look at. One or three bars say nothing
 * about a trend, so a short period still draws the last six months; the
 * category and merchant blocks keep the exact period.
 */
export function trendRange(period: ReportPeriod): ReportRange {
  return period === 'year' || period === 'all' ? period : '6m';
}

/**
 * The first and last day of a period. "Todo" needs to know where the history
 * begins (`firstMonth`, from the overview) and has no bounds until it does.
 * The end is always the close of this month, so a movement dated later in the
 * month is not left out.
 */
export function periodBounds(
  period: ReportPeriod,
  firstMonth?: string,
): { from: string; to: string } | null {
  const to = monthEnd(currentPeriod());
  switch (period) {
    case 'month':
      return { from: `${currentPeriod()}-01`, to };
    case '3m':
      return { from: monthsAgoStart(2), to };
    case '6m':
      return { from: monthsAgoStart(5), to };
    case 'year':
      return { from: `${new Date().getFullYear()}-01-01`, to };
    default:
      return firstMonth ? { from: `${firstMonth}-01`, to } : null;
  }
}
