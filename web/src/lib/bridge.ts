/**
 * Access to the native macOS file dialogs exposed by `sigma/bridge.py`.
 *
 * pywebview injects `window.pywebview.api` shortly after the page loads, so
 * calls wait for it rather than assuming it is already there. In the browser
 * during `npm run dev` there is no bridge at all; `isAvailable` lets the
 * interface offer a plain text field instead of a dead button.
 */

interface PywebviewApi {
  choose_database(): Promise<{ path: string | null }>;
  choose_new_database(): Promise<{ path: string | null }>;
  reveal(path: string): Promise<{ ok: boolean }>;
  export_movements(
    dateFrom: string,
    dateTo: string,
    accountId: string | null,
    categoryId: string | null,
  ): Promise<{ path: string | null; error?: string }>;
  export_claim(claimId: string): Promise<{ path: string | null; error?: string }>;
  open_releases(): Promise<{ ok: boolean }>;
  quit(): Promise<{ ok: boolean }>;
  set_appearance(theme: 'dark' | 'light'): Promise<{ ok: boolean }>;
}

declare global {
  interface Window {
    pywebview?: { api?: PywebviewApi };
  }
}

const READY_TIMEOUT_MS = 3000;

function api(): PywebviewApi | null {
  return window.pywebview?.api ?? null;
}

export function isAvailable(): boolean {
  return api() !== null;
}

async function waitForBridge(): Promise<PywebviewApi | null> {
  const deadline = Date.now() + READY_TIMEOUT_MS;
  while (Date.now() < deadline) {
    const bridge = api();
    if (bridge) return bridge;
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
  return null;
}

/** Ask for an existing database file. Resolves to `null` if cancelled. */
export async function chooseDatabase(): Promise<string | null> {
  const bridge = await waitForBridge();
  if (!bridge) return null;
  return (await bridge.choose_database()).path;
}

/** Ask where to put a new database file. Resolves to `null` if cancelled. */
export async function chooseNewDatabase(): Promise<string | null> {
  const bridge = await waitForBridge();
  if (!bridge) return null;
  return (await bridge.choose_new_database()).path;
}

export async function revealInFinder(path: string): Promise<void> {
  const bridge = api();
  if (bridge) await bridge.reveal(path);
}

/**
 * Save the movements of a period as a CSV. The native dialog asks where; the
 * file is built on the Python side, so nothing passes through the page. In the
 * browser (`npm run dev`) there is no bridge, so the caller falls back to a
 * plain download link: `available` says which of the two happened.
 */
export async function exportMovements(
  dateFrom: string,
  dateTo: string,
  accountId?: string,
  categoryId?: string,
): Promise<{ available: boolean; path: string | null; error?: string }> {
  const bridge = await waitForBridge();
  if (!bridge) return { available: false, path: null };
  const result = await bridge.export_movements(
    dateFrom,
    dateTo,
    accountId ?? null,
    categoryId ?? null,
  );
  return { available: true, ...result };
}

/** Save a claim as a PDF. Same rules as `exportMovements`. */
export async function exportClaim(
  claimId: string,
): Promise<{ available: boolean; path: string | null; error?: string }> {
  const bridge = await waitForBridge();
  if (!bridge) return { available: false, path: null };
  return { available: true, ...(await bridge.export_claim(claimId)) };
}

/**
 * Close the app. Used after an update is staged: the script that replaces the
 * bundle is waiting for this process to exit, and reopens Sigma afterwards.
 */
export async function quit(): Promise<void> {
  const bridge = api();
  if (bridge) await bridge.quit();
}

/**
 * Show the downloads page in the browser. Inside the app window it has to be
 * the native `open`: navigating there would replace the interface with a web
 * page and there is no back button. `window.open` is the fallback for
 * `npm run dev`, where there is no bridge.
 */
export async function openReleases(url: string): Promise<void> {
  const bridge = api();
  if (bridge) {
    await bridge.open_releases();
    return;
  }
  window.open(url, '_blank', 'noopener');
}

/** Keep the native chrome (sidebar material, menus) on the same theme as the page. */
export async function setAppearance(theme: 'dark' | 'light'): Promise<void> {
  const bridge = await waitForBridge();
  if (bridge) await bridge.set_appearance(theme);
}
