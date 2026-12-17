import type {
  Account,
  Activity,
  ActivityCounts,
  ActivityFilters,
  Category,
  CategoryColor,
  CategoryKind,
  DatabaseStatus,
  InstalledUpdate,
  MovementEdit,
  MovementKind,
  PendingMovement,
  Preferences,
  Reconciliation,
  ReviewStatus,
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
    response = await fetch(path, {
      ...init,
      headers: init?.body ? { 'Content-Type': 'application/json' } : undefined,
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
  }) => post<Account>('/api/accounts', payload),
  updateAccount: (id: string, payload: { name?: string; credit_limit?: number }) =>
    patch<Account>(`/api/accounts/${encodeURIComponent(id)}`, payload),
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
  reconciliations: () => request<Reconciliation[]>('/api/reconciliations'),
  pending: () =>
    request<{ summary: { net: number; count: number }; movements: PendingMovement[] }>(
      '/api/reconciliations/pending',
    ),
  reconcile: () => post<Reconciliation>('/api/reconciliations'),
  reconciliationMovements: (id: string) =>
    request<PendingMovement[]>(`/api/reconciliations/${id}/movements`),

  // Preferences
  savePreferences: (payload: Preferences) => put<Preferences>('/api/preferences', payload),
};
