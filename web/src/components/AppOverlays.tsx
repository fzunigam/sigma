import { CommandPalette, type PaletteActions } from './CommandPalette';
import { ShortcutsModal } from './ShortcutsModal';
import type { View } from './Sidebar';
import { EditarMovimiento } from '../views/EditarMovimiento';
import { NuevaCuenta } from '../views/CuentaModales';
import { QuickAdd } from '../views/QuickAdd';
import type { Notify } from '../views/CuentaModales';
import type { Account, Activity, Category, Summary } from '../lib/types';

export type NewKind = 'expense' | 'income' | 'transfer';

/** What is open on top of the current view, one at a time. */
export type Overlay =
  | { type: 'edit'; item: Activity }
  | { type: 'new'; kind: NewKind }
  | { type: 'account' }
  | { type: 'palette' }
  | { type: 'shortcuts' };

interface Props {
  overlay: Overlay | null;
  onClose: () => void;
  summary: Summary;
  categories: Category[];
  /** Accounts in the order the sidebar shows them. */
  accounts: Account[];
  theme: 'dark' | 'light';
  notify: Notify;
  /** Money changed: refresh what depends on it. */
  onChanged: () => void;
  palette: Omit<PaletteActions, 'showShortcuts'> & { go: (view: View) => void };
  onShortcuts: () => void;
}

/** The dialogs of the app, gathered so the shell only decides which one is open. */
export function AppOverlays({
  overlay,
  onClose,
  summary,
  categories,
  accounts,
  theme,
  notify,
  onChanged,
  palette,
  onShortcuts,
}: Props) {
  if (!overlay) return null;

  switch (overlay.type) {
    case 'edit':
      return (
        <EditarMovimiento
          item={overlay.item}
          accounts={summary.accounts}
          onClose={onClose}
          onDone={(message) => {
            onClose();
            notify.success(message);
            onChanged();
          }}
        />
      );
    case 'new':
      return (
        <QuickAdd
          accounts={summary.accounts}
          categories={categories}
          preferences={summary.preferences}
          initialKind={overlay.kind}
          onClose={onClose}
          onDone={(message) => {
            onClose();
            notify.success(message);
          }}
        />
      );
    case 'account':
      return (
        <NuevaCuenta
          onClose={onClose}
          onDone={() => {
            onClose();
            onChanged();
          }}
          notify={notify}
        />
      );
    case 'palette':
      return (
        <CommandPalette
          accounts={accounts}
          categories={categories}
          theme={theme}
          onClose={onClose}
          actions={{ ...palette, showShortcuts: onShortcuts }}
        />
      );
    case 'shortcuts':
      return <ShortcutsModal onClose={onClose} />;
  }
}
