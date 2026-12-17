import type {
  Account,
  Activity,
  ActivityCounts,
  ActivityFilters,
  Category,
  CategoryColor,
  CategoryKind,
  CsvMapping,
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
  Rule,
  RuleInput,
  RuleMatchField,
  RuleMatchType,
  RuleTestResult,
  Summary,
  TransferEdit,
  UpdateStatus,
} from './types';

/**
 * The backend answers errors as `{ detail: "..." }` with a message already
 * written for the person reading it, so it is surfaced unchanged.
 */
export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    const isForm = init?.body instanceof FormData;
    response = await fetch(path, {
      ...init,
      headers: init?.body && !isForm ? { 'Content-Type': 'application/json' } : undefined,
    });
  } catch {
    throw new ApiError('No se pudo conectar con Sigma. Reinicia la aplicación.', 0);
  }

  if (response.status === 204) return undefined as T;

  const body = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(readDetail(body) ?? 'Ocurrió un error inesperado.', response.status);
  }
  return body as T;
}

/** FastAPI reports validation failures as a list; take the first message. */
function readDetail(body: unknown): string | null {
  if (!body || typeof body !== 'object') return null;
  const detail = (body as { detail?: unknown }).detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string };
    return first.msg ?? null;
  }
  return null;
}

function queryString(params: object): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '' || value === false) continue;
    query.set(key, String(value));
  }
  const text = query.toString();
  return text ? `?${text}` : '';
}

const post = <T,>(path: string, body?: unknown) =>
  request<T>(path, { method: 'POST', body: body ? JSON.stringify(body) : undefined });
const put = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: 'PUT', body: JSON.stringify(body) });
const patch = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: 'PATCH', body: JSON.stringify(body) });
const remove = (path: string) => request<void>(path, { method: 'DELETE' });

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
  accounts: () => request<Account[]>('/api/accounts'),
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
  renameAccountId: (id: string, newId: string) =>
    put<Account>(`/api/accounts/${encodeURIComponent(id)}/id`, { id: newId }),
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
  }) => post<Activity>('/api/movements', payload),
  updateMovement: (id: string, payload: MovementEdit) =>
    patch<Activity>(`/api/movements/${id}`, payload),
  setMovementPending: (id: string, pending: boolean) =>
    put<Activity>(`/api/movements/${id}/pending`, { pending }),
  setMovementReview: (id: string, review_status: ReviewStatus) =>
    put<Activity>(`/api/movements/${id}/review`, { review_status }),
  setTransferReview: (id: string, review_status: ReviewStatus) =>
    put<Activity>(`/api/transfers/${id}/review`, { review_status }),
  /** `category_id: null` clears the category; leaving the key out keeps it. */
  bulkUpdate: (payload: {
    ids: string[];
    review_status?: ReviewStatus;
    category_id?: string | null;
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
  ruleMatches: (id: string) => request<RuleTestResult>(`/api/rules/${id}/matches`),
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
      manual_movement_id?: string | null;
    }[];
  }) => post<ImportBatch>('/api/imports/commit', payload),
  undoImport: (batchId: string) =>
    request<{ removed_movements: number; removed_transfers: number }>(`/api/imports/${batchId}`, {
      method: 'DELETE',
    }),
};
