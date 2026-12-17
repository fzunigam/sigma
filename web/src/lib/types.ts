export type AccountKind = 'debit' | 'credit';
export type MovementKind = 'expense' | 'income';
export type ReviewStatus = 'to_review' | 'confirmed';
export type CategoryKind = MovementKind | 'both';
/** Tones of the category palette; each is a `--cat-*` token in styles.css. */
export type CategoryColor =
  | 'slate'
  | 'blue'
  | 'sky'
  | 'indigo'
  | 'violet'
  | 'fuchsia'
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

// --- Phase 3: Reports ---------------------------------------------------------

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

// --- Phase 2: Rules & Imports -----------------------------------------------

export type RuleMatchField = 'raw_description' | 'description';
export type RuleMatchType = 'contains' | 'starts_with' | 'exact' | 'regex';

export interface Rule {
  id: string;
  name: string;
  priority: number;
  enabled: boolean;
  match_field: RuleMatchField;
  match_type: RuleMatchType;
  match_value: string;
  account_id: string | null;
  account_name: string | null;
  kind_filter: MovementKind | null;
  set_description: string | null;
  set_category_id: string | null;
  category_name: string | null;
  category_color: CategoryColor | null;
  set_transfer_account_id: string | null;
  transfer_account_name: string | null;
  auto_confirm: boolean;
  created_at: string;
}

export interface RuleInput {
  name: string;
  priority?: number;
  enabled?: boolean;
  match_field?: RuleMatchField;
  match_type?: RuleMatchType;
  match_value: string;
  account_id?: string | null;
  kind_filter?: MovementKind | null;
  set_description?: string | null;
  set_category_id?: string | null;
  set_transfer_account_id?: string | null;
  auto_confirm?: boolean;
}

export interface RuleMatchSample {
  id: string;
  kind: MovementKind;
  amount: number;
  description: string;
  raw_description: string;
  account_id: string;
  account_name: string;
  date: string;
  category_id: string | null;
  category_name: string | null;
  review_status: ReviewStatus;
}

export interface RuleTestResult {
  count: number;
  sample: RuleMatchSample[];
  sample_matched?: boolean;
}

export type ImportRowStatus =
  | 'new'
  | 'rule_matched'
  | 'duplicate'
  | 'manual_duplicate'
  | 'card_payment';

export type ImportRowAction = 'import' | 'skip' | 'link_manual';

export interface ManualMatch {
  id: string;
  kind: MovementKind;
  amount: number;
  description: string;
  date: string;
}

export interface ImportPreviewRow {
  index: number;
  date: string;
  kind: MovementKind;
  amount: number;
  raw_description: string;
  description: string;
  balance: number | null;
  reference: string;
  source_amount: string;
  is_card_payment: boolean;
  import_hash: string;
  status: ImportRowStatus;
  action: ImportRowAction;
  category_id: string | null;
  category_name: string | null;
  category_color: CategoryColor | null;
  transfer_account_id: string | null;
  transfer_account_name: string | null;
  auto_confirm: boolean;
  rule_id: string | null;
  rule_name: string | null;
  manual_match: ManualMatch | null;
}

export interface CsvMapping {
  date_col: number;
  description_col: number;
  amount_col?: number | null;
  debit_col?: number | null;
  credit_col?: number | null;
  date_format?: string;
  has_header?: boolean;
  delimiter?: string;
}

export interface ImportPreview {
  source: string;
  source_label: string;
  filename: string;
  suggested_account_id: string | null;
  period_start: string | null;
  period_end: string | null;
  statement_end_date: string | null;
  statement_balance: number | null;
  credit_limit: number | null;
  warnings: string[];
  counts: {
    total: number;
    new: number;
    rule_matched: number;
    duplicate: number;
    manual_duplicate: number;
    card_payment: number;
  };
  rows: ImportPreviewRow[];
  csv_headers: string[];
  csv_sample_rows: string[][];
  csv_delimiter: string;
  suggested_mapping: CsvMapping | null;
}

export interface ImportBatch {
  id: string;
  source: string;
  account_id: string | null;
  account_name: string | null;
  filename: string;
  statement_end_date: string | null;
  statement_balance: number | null;
  total_rows: number;
  imported_count: number;
  skipped_count: number;
  linked_count?: number;
  created_at: string;
}
