import type { CategoryColor } from './types';

/** Two halves of one payment, sitting in different accounts. */
export interface SuggestedSide {
  id: string;
  description: string;
  date: string;
  account_id: string;
  account_name: string;
}

interface SuggestionBase {
  /** `id` is stable for the pair, so a dismissed one stays dismissed. */
  id: string;
  amount: number;
  date: string;
  confidence: 'high' | 'possible';
  from_account: string;
  to_account: string;
}

/** A charge and a deposit to fold into one transfer. */
export interface PairSuggestion extends SuggestionBase {
  type: 'pair';
  expense: SuggestedSide;
  income: SuggestedSide;
}

/** A movement that repeats a transfer that is already recorded. */
export interface AbsorbSuggestion extends SuggestionBase {
  type: 'absorb';
  transfer_id: string;
  movement: SuggestedSide;
}

export type TransferSuggestion = PairSuggestion | AbsorbSuggestion;

export interface RecurringItem {
  /** What identifies the place; the verdicts are saved under it. */
  key: string;
  name: string;
  /** Text that finds every charge of it in Movimientos. */
  search: string;
  amount: number;
  yearly: number;
  last_date: string;
  next_date: string;
  /** The next charge is late: it may have been cancelled. */
  overdue: boolean;
  charges: number;
  /** `confirmed` was set by the person; `detected` came from the pattern. */
  status: 'detected' | 'confirmed';
  category_id: string | null;
  category_name: string | null;
  category_color: CategoryColor | null;
  account_name: string;
}

export interface RecurringReport {
  items: RecurringItem[];
  totals: { monthly: number; yearly: number; count: number };
  dismissed: { key: string; label: string }[];
}
