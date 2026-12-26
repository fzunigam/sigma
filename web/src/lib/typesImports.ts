import type {
  CategoryColor,
  MovementKind,
  ReviewStatus,
} from './types';

// Rules and statement imports.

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
  | 'card_payment'
  | 'transfer_match';

export type ImportRowAction = 'import' | 'skip' | 'link_manual' | 'link_transfer';

/** What the person changed in a row of the preview; anything absent keeps the proposal. */
export interface ImportRowEdit {
  action?: ImportRowAction;
  name?: string;
  toClaim?: boolean;
}

/** The other half of a transfer, found among what is already in Sigma. */
export interface TransferMatch {
  /** A loose movement to fold in, or a transfer that only lacks this row's hash. */
  type: 'movement' | 'transfer';
  id: string;
  description: string;
  date: string;
  /** `possible` has the amount and the dates but no hint in the text: never the default. */
  confidence: 'high' | 'possible';
  from_account: string;
  to_account: string;
}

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
  /** Name given by the rule that matched; null when the bank's own text stays. */
  custom_description: string | null;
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
  transfer_match: TransferMatch | null;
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
  /** Account the card is usually paid from; null when there is no telling. */
  payment_account_id: string | null;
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
    transfer_match: number;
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
