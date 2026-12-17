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
