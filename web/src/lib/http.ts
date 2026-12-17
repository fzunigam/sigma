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

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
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

export function queryString(params: object): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '' || value === false) continue;
    query.set(key, String(value));
  }
  const text = query.toString();
  return text ? `?${text}` : '';
}

export const post = <T,>(path: string, body?: unknown) =>
  request<T>(path, { method: 'POST', body: body ? JSON.stringify(body) : undefined });
export const put = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: 'PUT', body: JSON.stringify(body) });
export const patch = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: 'PATCH', body: JSON.stringify(body) });
export const remove = (path: string) => request<void>(path, { method: 'DELETE' });

