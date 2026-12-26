import type {
  Account,
  Activity,
  ActivityCounts,
  ActivityFilters,
  Category,
  CategoryColor,
  CategoryKind,
  Claim,
  CsvMapping,
  Debt,
  DebtInput,
  DatabaseStatus,
  ImportBatch,
  ImportPreview,
  ImportRowAction,
  InstalledUpdate,
  MovementEdit,
  MovementKind,
  CategoryReport,
  MerchantReport,
  Overview,
  Preferences,
  Reconciliation,
  ReconciliationPreview,
  ReportRange,
  ReviewStatus,
  RecurringReport,
  Rule,
  RuleInput,
  RuleMatchField,
  RuleMatchType,
  RuleTestResult,
  Summary,
  TransferEdit,
  TransferSuggestion,
  UpdateStatus,
} from './types';
import { ApiError, patch, post, put, queryString, remove, request } from './http';

export { ApiError };

export const api = {
  // Database file
  databaseStatus: () => request<DatabaseStatus>('/api/database'),
  createDatabase: (path: string) => post<DatabaseStatus>('/api/database/create', { path }),
  openDatabase: (path: string) => post<DatabaseStatus>('/api/database/open', { path }),
  migrateDatabase: (path: string) => post<DatabaseStatus>('/api/database/migrate', { path }),
  restoreBackup: (path: string) => post<DatabaseStatus>('/api/database/restore', { path }),
  setTheme: (theme: 'dark' | 'light') => put<{ theme: string }>('/api/theme', { theme }),

  // New versions
  updateStatus: () => request<UpdateStatus>('/api/update'),
  installUpdate: () => post<InstalledUpdate>('/api/update/install'),

  // Overview
  summary: (month?: string) =>
    request<Summary>(`/api/summary${month ? `?month=${month}` : ''}`),

  // Accounts
  createAccount: (payload: {
    id: string;
    name: string;
    kind: Account['kind'];
    balance?: number;
    credit_limit?: number;
    institution?: string;
  }) => post<Account>('/api/accounts', payload),
  updateAccount: (
    id: string,
    payload: { name?: string; credit_limit?: number; institution?: string },
  ) => patch<Account>(`/api/accounts/${encodeURIComponent(id)}`, payload),
  deleteAccount: (id: string) => remove(`/api/accounts/${encodeURIComponent(id)}`),

  // Categories
  categories: (includeArchived = false) =>
    request<Category[]>(`/api/categories${includeArchived ? '?include_archived=true' : ''}`),
  createCategory: (payload: { name: string; kind: CategoryKind; color: CategoryColor }) =>
    post<Category>('/api/categories', payload),
  updateCategory: (
    id: string,
    payload: { name?: string; kind?: CategoryKind; color?: CategoryColor },
  ) => patch<Category>(`/api/categories/${id}`, payload),
  archiveCategory: (id: string) => remove(`/api/categories/${id}`),
  restoreCategory: (id: string) => put<Category>(`/api/categories/${id}/restore`, {}),

  // Movements
  movements: (filters: ActivityFilters = {}) =>
    request<Activity[]>(`/api/movements${queryString(filters)}`),
  movementCounts: (filters: ActivityFilters = {}) =>
    request<ActivityCounts>(`/api/movements/counts${queryString(filters)}`),
  createMovement: (payload: {
    kind: MovementKind;
    amount: number;
    description: string;
    account_id?: string | null;
    date?: string | null;
    pending?: boolean;
    category_id?: string | null;
    notes?: string;
    review_status?: ReviewStatus;
    to_claim?: boolean;
  }) => post<Activity>('/api/movements', payload),
  updateMovement: (id: string, payload: MovementEdit) =>
    patch<Activity>(`/api/movements/${id}`, payload),
  setMovementReview: (id: string, review_status: ReviewStatus) =>
    put<Activity>(`/api/movements/${id}/review`, { review_status }),
  setTransferReview: (id: string, review_status: ReviewStatus) =>
    put<Activity>(`/api/transfers/${id}/review`, { review_status }),
  /** `category_id: null` clears the category; leaving the key out keeps it. */
  bulkUpdate: (payload: {
    ids: string[];
    review_status?: ReviewStatus;
    category_id?: string | null;
    to_claim?: boolean;
  }) => post<{ updated: number }>('/api/movements/bulk', payload),
  deleteMovement: (id: string) => remove(`/api/movements/${id}`),

  // Transfers
  createTransfer: (payload: {
    from_account: string;
    to_account: string;
    amount: number;
    description?: string;
    date?: string | null;
    notes?: string;
    review_status?: ReviewStatus;
  }) => post<Activity>('/api/transfers', payload),
  updateTransfer: (id: string, payload: TransferEdit) =>
    patch<Activity>(`/api/transfers/${id}`, payload),
  deleteTransfer: (id: string) => remove(`/api/transfers/${id}`),
  transferSuggestions: () => request<TransferSuggestion[]>('/api/transfers/suggestions'),
  /** Fold a charge and a deposit — or a transfer and the movement repeating it — into one. */
  linkTransfer: (
    payload: { expense_id: string; income_id: string } | { transfer_id: string; movement_id: string },
  ) => post<{ id: string }>('/api/transfers/link', payload),
  unlinkTransfer: (id: string) =>
    post<{ expense_id: string; income_id: string }>(`/api/transfers/${id}/unlink`),

  // Recurring expenses
  recurring: () => request<RecurringReport>('/api/recurring'),
  markRecurring: (payload: {
    status: 'confirmed' | 'dismissed';
    key?: string;
    description?: string;
  }) => post<{ key: string }>('/api/recurring/marks', payload),
  clearRecurringMark: (key: string) => remove(`/api/recurring/marks${queryString({ key })}`),

  // Reconciliations
  reconciliations: (params: { account_id?: string; limit?: number } = {}) =>
    request<Reconciliation[]>(`/api/reconciliations${queryString(params)}`),
  reconciliationPreview: (account_id: string, date?: string) =>
    request<ReconciliationPreview>(`/api/reconciliations/preview${queryString({ account_id, date })}`),
  reconcile: (payload: {
    account_id: string;
    statement_balance: number;
    date?: string;
    adjust?: boolean;
    notes?: string;
  }) => post<Reconciliation>('/api/reconciliations', payload),
  reconciliationMovements: (id: string) =>
    request<Activity[]>(`/api/reconciliations/${id}/movements`),

  // Claims
  claims: () => request<Claim[]>('/api/claims'),
  createClaim: (name: string) => post<Claim>('/api/claims', { name }),
  claimMovements: (id: string) => request<Activity[]>(`/api/claims/${id}/movements`),
  /** The PDF download address, for when there is no native save dialog (`npm run dev`). */
  claimPdfUrl: (id: string) => `/api/claims/${id}/pdf`,
  undoClaim: (id: string) => remove(`/api/claims/${id}`),

  // Debts
  debts: () => request<Debt[]>('/api/debts'),
  createDebt: (payload: DebtInput) => post<Debt>('/api/debts', payload),
  updateDebt: (id: string, payload: DebtInput) => patch<Debt>(`/api/debts/${id}`, payload),
  setDebtPaid: (id: string, paid: boolean) => put<Debt>(`/api/debts/${id}/paid`, { paid }),
  deleteDebt: (id: string) => remove(`/api/debts/${id}`),

  // Reports
  reportOverview: (range: ReportRange, account_id?: string) =>
    request<Overview>(`/api/reports/overview${queryString({ range, account_id })}`),
  reportCategories: (params: {
    from: string;
    to: string;
    kind?: MovementKind;
    account_id?: string;
  }) => request<CategoryReport>(`/api/reports/categories${queryString(params)}`),
  reportMerchants: (params: {
    from: string;
    to: string;
    limit?: number;
    account_id?: string;
  }) => request<MerchantReport>(`/api/reports/merchants${queryString(params)}`),
  /** The CSV download address, for when there is no native save dialog (`npm run dev`). */
  exportUrl: (params: { from: string; to: string; account_id?: string; category_id?: string }) =>
    `/api/reports/export${queryString(params)}`,

  // Preferences
  savePreferences: (payload: Preferences) => put<Preferences>('/api/preferences', payload),

  // Rules
  rules: () => request<Rule[]>('/api/rules'),
  createRule: (payload: RuleInput) => post<Rule>('/api/rules', payload),
  updateRule: (id: string, payload: Partial<RuleInput>) => patch<Rule>(`/api/rules/${id}`, payload),
  deleteRule: (id: string) => remove(`/api/rules/${id}`),
  testRule: (payload: {
    match_field?: RuleMatchField;
    match_type?: RuleMatchType;
    match_value: string;
    account_id?: string | null;
    kind_filter?: MovementKind | null;
    sample_text?: string;
  }) => post<RuleTestResult>('/api/rules/test', payload),
  applyRule: (id: string) =>
    post<{ updated: number; converted_to_transfers: number }>(`/api/rules/${id}/apply`),

  // Imports
  imports: () => request<ImportBatch[]>('/api/imports'),
  previewImport: (file: File, options?: { account_id?: string; csv_mapping?: CsvMapping }) => {
    const form = new FormData();
    form.append('file', file);
    if (options?.account_id) form.append('account_id', options.account_id);
    if (options?.csv_mapping) form.append('csv_mapping', JSON.stringify(options.csv_mapping));
    return request<ImportPreview>('/api/imports/preview', { method: 'POST', body: form });
  },
  commitImport: (payload: {
    account_id: string;
    source: string;
    filename: string;
    statement_end_date?: string | null;
    statement_balance?: number | null;
    remember_institution?: boolean;
    csv_mapping?: CsvMapping | null;
    rows: {
      date: string;
      kind: MovementKind;
      amount: number;
      raw_description: string;
      description: string;
      action: ImportRowAction;
      category_id?: string | null;
      transfer_account_id?: string | null;
      auto_confirm?: boolean;
      to_claim?: boolean;
      manual_movement_id?: string | null;
      counterpart_type?: 'movement' | 'transfer' | null;
      counterpart_id?: string | null;
    }[];
  }) => post<ImportBatch>('/api/imports/commit', payload),
  undoImport: (batchId: string) =>
    request<{ removed_movements: number; removed_transfers: number }>(`/api/imports/${batchId}`, {
      method: 'DELETE',
    }),
};
