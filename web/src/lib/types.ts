export type AccountKind = 'debit' | 'credit';
export type MovementKind = 'expense' | 'income';
export type ReviewStatus = 'to_review' | 'confirmed';
export type CategoryKind = MovementKind | 'both';
/** Tones of the category palette; each is a `--cat-*` token in styles.css. */
export type CategoryColor =
  | 'slate'
  | 'blue'
  | 'sky'
  | 'teal'
  | 'indigo'
  | 'violet'
  | 'fuchsia'
  | 'pink'
  | 'orange'
  | 'yellow'
  | 'brown'
  | 'stone';

export interface Category {
  id: string;
  name: string;
  kind: CategoryKind;
  color: CategoryColor;
  sort_order: number;
  created_at: string;
  deleted_at: string | null;
  /** How many live movements carry it. */
  usage: number;
}

export interface Account {
  id: string;
  name: string;
  kind: AccountKind;
  balance: number;
  credit_limit: number;
  available: number;
  institution: string;
  created_at: string;
  deleted_at: string | null;
}

/** The fields an edit may change. Anything left out stays as it was. */
export interface MovementEdit {
  kind?: MovementKind;
  amount?: number;
  description?: string;
  account_id?: string;
  date?: string;
  pending?: boolean;
  /** `null` takes the movement out of its category. */
  category_id?: string | null;
  notes?: string;
  review_status?: ReviewStatus;
  /** Marked to be paid back by someone else. */
  to_claim?: boolean;
}

export interface TransferEdit {
  from_account?: string;
  to_account?: string;
  amount?: number;
  description?: string;
  date?: string;
  notes?: string;
  review_status?: ReviewStatus;
}

/** A movement or a transfer, as shown on the shared activity timeline. */
export interface Activity {
  id: string;
  record: 'movement' | 'transfer';
  kind: MovementKind | 'transfer';
  amount: number;
  /** For a transfer this is the optional note; read it through `activityLabel`. */
  description: string;
  /** The text as it first came in (a bank line); empty for transfers. */
  raw_description: string;
  account_id: string;
  account_name: string;
  to_account_id: string | null;
  to_account_name: string | null;
  date: string;
  pending: number;
  review_status: ReviewStatus;
  reconciliation_id: string | null;
  category_id: string | null;
  category_name: string | null;
  category_color: CategoryColor | null;
  notes: string;
  created_at: string;
  /** A transfer made by linking the two halves of one payment; it can be split again. */
  linked: number;
  /** 1 while it waits to go into a claim. */
  to_claim: number;
  /** The claim that took it, with its name (may be empty) and date. */
  claim_id: string | null;
  claim_name: string | null;
  claim_date: string | null;
}

/** What narrows the movements list. Mirrors the query string of `/api/movements`. */
export interface ActivityFilters {
  month?: string;
  date_from?: string;
  date_to?: string;
  kind?: MovementKind | 'transfer';
  account_id?: string;
  category_id?: string;
  uncategorized?: boolean;
  review_status?: ReviewStatus;
  search?: string;
  reconciliation_id?: string;
  to_claim?: boolean;
  sort?: 'date_desc' | 'date_asc' | 'amount_desc' | 'amount_asc';
  limit?: number;
}

export interface ActivityCounts {
  all: number;
  expense: number;
  income: number;
  transfer: number;
  to_review: number;
  uncategorized: number;
}

/**
 * A close. The ones written by Sigma 1.x were global: no account and no
 * balances (those fields are `null`); the new ones close a single account.
 */
export interface Reconciliation {
  id: string;
  net_amount: number;
  movement_count: number;
  date: string;
  created_at: string;
  account_id: string | null;
  account_name: string | null;
  account_kind: AccountKind | null;
  /** What the bank said. For a card, the used credit line (what is owed). */
  statement_balance: number | null;
  /** What Sigma calculated for that day, before any adjustment. */
  calculated_balance: number | null;
  /** `statement_balance - calculated_balance`. */
  difference: number | null;
  notes: string;
  /** An adjustment movement was booked to absorb the difference. */
  adjusted: boolean;
}

/** What the assistant shows for an account before a number is typed. */
export interface ReconciliationPreview {
  account: Account;
  date: string;
  calculated_balance: number;
  last_reconciliation: Reconciliation | null;
  to_review_count: number;
  unreconciled_count: number;
  /** The last imported statement of the account that carried a closing balance. */
  statement: { balance: number; date: string | null; filename: string; used: boolean } | null;
}

export interface Preferences {
  default_expense_account: string;
  default_income_account: string;
}

export interface MonthTotals {
  period: string;
  income: number;
  expense: number;
  net: number;
}

export interface Summary {
  accounts: Account[];
  totals: { available: number; debt: number; net: number };
  /** Movements and transfers waiting for a look, in every month. */
  to_review: number;
  /** Movements marked to be paid back and not in a claim yet. */
  to_claim: number;
  month: MonthTotals;
  previous_month: MonthTotals;
  recent: Activity[];
  /** The day each account was last closed; accounts never closed are absent. */
  last_reconciled: Record<string, string>;
  preferences: Preferences;
}

export interface BackupFile {
  path: string;
  name: string;
  size: number;
}

export interface DatabaseStatus {
  path: string | null;
  name: string | null;
  folder: string | null;
  is_open: boolean;
  missing: boolean;
  locked_by: string | null;
  recent: { path: string; name: string }[];
  backups: BackupFile[];
  legacy_available: string | null;
  theme: 'dark' | 'light';
  version: string;
  migrated?: Record<string, number>;
}

export interface UpdateStatus {
  current: string;
  latest: string | null;
  available: boolean;
  url: string;
}

export interface InstalledUpdate {
  version: string;
  installed_at: string;
}

/** The filters of Movimientos that other parts of the app can set: sidebar, palette. */
export interface MovFilters {
  account_id?: string;
  category_id?: string;
  search?: string;
  /** A range of days that replaces the month picker, as when arriving from a report. */
  date_from?: string;
  date_to?: string;
  uncategorized?: boolean;
  kind?: MovementKind;
  /** Open on the "Por revisar" tab. Read once on arrival and then cleared. */
  review?: boolean;
}

export * from './typesClaims';
export * from './typesReports';
export * from './typesImports';
export * from './typesAutomation';
