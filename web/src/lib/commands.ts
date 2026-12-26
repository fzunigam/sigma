/**
 * App-wide commands, reachable from the keyboard and from the native menu bar.
 *
 * Inside the app the menu (`sigma/native.py`) owns the shortcuts and sends a
 * `sigma:command` event; the keydown listener covers `npm run dev` in a browser.
 * When a menu shortcut is pressed the page sees the keydown first, handles it,
 * and stops it, so each press runs exactly once.
 */
import { useEffect, useRef } from 'react';
import { isMac } from './platform';

export type Command =
  | 'go:resumen'
  | 'go:movimientos'
  | 'go:cuentas'
  | 'go:reportes'
  | 'go:rendiciones'
  | 'go:deudas'
  | 'go:importar'
  | 'go:reglas'
  | 'go:recurrentes'
  | 'go:ajustes'
  | 'new'
  | 'find'
  | 'palette'
  | 'shortcuts';

const KEYS: Record<string, Command> = {
  '1': 'go:resumen',
  '2': 'go:movimientos',
  '3': 'go:cuentas',
  '4': 'go:reportes',
  '5': 'go:importar',
  '6': 'go:reglas',
  '7': 'go:recurrentes',
  '8': 'go:rendiciones',
  '9': 'go:deudas',
  i: 'go:importar',
  '/': 'shortcuts',
  ',': 'go:ajustes',
  n: 'new',
  f: 'find',
  k: 'palette',
};

export function useCommands(run: (command: Command) => void, enabled: boolean): void {
  const latest = useRef(run);
  latest.current = run;

  useEffect(() => {
    if (!enabled) return;

    const onKeyDown = (event: KeyboardEvent) => {
      const mod = isMac ? event.metaKey && !event.ctrlKey : event.ctrlKey && !event.metaKey;
      if (!mod || event.altKey || event.shiftKey) return;
      const command = KEYS[event.key.toLowerCase()];
      if (!command || dialogOpen()) return;
      event.preventDefault();
      latest.current(command);
    };
    const onCommand = (event: Event) => {
      const command = (event as CustomEvent<string>).detail;
      if (dialogOpen()) return;
      if (Object.values(KEYS).includes(command as Command)) latest.current(command as Command);
    };

    // "?" asks for the list of shortcuts, but only when nobody is typing.
    const onQuestionMark = (event: KeyboardEvent) => {
      if (event.key !== '?' || event.metaKey || event.ctrlKey || event.altKey) return;
      if ((event.target as HTMLElement).closest('input, textarea, select, [contenteditable]')) return;
      if (dialogOpen()) return;
      event.preventDefault();
      latest.current('shortcuts');
    };

    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keydown', onQuestionMark);
    window.addEventListener('sigma:command', onCommand);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keydown', onQuestionMark);
      window.removeEventListener('sigma:command', onCommand);
    };
  }, [enabled]);
}

/** A dialog owns the keyboard until it closes. */
function dialogOpen(): boolean {
  return document.querySelector('[role="dialog"]') !== null;
}

/**
 * Focus the element marked `data-command-target={name}` once it is on screen.
 * A command may switch views first, so the target can take a frame to appear.
 */
export function focusTarget(name: string, attempts = 10): void {
  const element = document.querySelector<HTMLElement>(`[data-command-target="${name}"]`);
  if (element) {
    element.focus();
    if (element instanceof HTMLInputElement) element.select();
    return;
  }
  if (attempts > 0) requestAnimationFrame(() => focusTarget(name, attempts - 1));
}
