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

export interface Reconciliation {
  id: string;
  net_amount: number;
  movement_count: number;
  date: string;
  created_at: string;
}

export interface PendingMovement {
  id: string;
  kind: MovementKind;
  amount: number;
  description: string;
  account_id: string;
  account_name: string;
  date: string;
}

export interface Preferences {
  default_expense_account: string;
  default_income_account: string;
}

export interface Summary {
  accounts: Account[];
  totals: { available: number; debt: number; net: number };
  pending: { net: number; count: number };
  /** Movements and transfers waiting for a look, in every month. */
  to_review: number;
  month: { period: string; income: number; expense: number; net: number };
  recent: Activity[];
  reconciliations: Reconciliation[];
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
