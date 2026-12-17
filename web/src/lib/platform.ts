/**
 * Minimal OS detection for keyboard shortcuts and platform-specific labels.
 *
 * Sigma uses Cmd (⌘) on macOS and Ctrl on Windows/Linux. Everything else in
 * the UI is identical across platforms.
 */

export const isMac =
  typeof navigator !== 'undefined' &&
  /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent);

/** Modifier label shown on keycaps (`⌘` on macOS, `Ctrl` on Windows). */
export const modKey = isMac ? '⌘' : 'Ctrl';

/** Compact shortcut string (`⌘N` on macOS, `Ctrl+N` on Windows). */
export function shortcut(key: string): string {
  return isMac ? `⌘${key}` : `Ctrl+${key}`;
}

/** Label for revealing a file in the OS file manager. */
export const revealLabel = isMac ? 'Mostrar en Finder' : 'Mostrar en el Explorador';
