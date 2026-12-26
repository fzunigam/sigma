import {
  ArrowLeftRight,
  BarChart3,
  HandCoins,
  LayoutGrid,
  Moon,
  Plus,
  ReceiptText,
  Repeat,
  Settings,
  Sparkles,
  Sun,
  Upload,
  Wallet,
} from 'lucide-react';
import { Logo } from './Logo';
import { Money } from './Money';
import { UpdateNotice } from './UpdateNotice';
import { isMac, shortcut } from '../lib/platform';
import type { Account, DatabaseStatus } from '../lib/types';

export type View =
  | 'resumen'
  | 'movimientos'
  | 'cuentas'
  | 'conciliar'
  | 'reportes'
  | 'rendiciones'
  | 'deudas'
  | 'importar'
  | 'reglas'
  | 'recurrentes'
  | 'ajustes';

type NavItem = { id: View; label: string; icon: typeof LayoutGrid; key: string };

// Shortcuts mirror the native menu (`sigma/native.py`).
const NAV_MAIN: NavItem[] = [
  { id: 'resumen', label: 'Resumen', icon: LayoutGrid, key: '1' },
  { id: 'movimientos', label: 'Movimientos', icon: ArrowLeftRight, key: '2' },
  { id: 'cuentas', label: 'Cuentas', icon: Wallet, key: '3' },
  { id: 'reportes', label: 'Reportes', icon: BarChart3, key: '4' },
  { id: 'rendiciones', label: 'Rendiciones', icon: ReceiptText, key: '8' },
  { id: 'deudas', label: 'Me deben', icon: HandCoins, key: '9' },
];

const NAV_AUTOMATION: NavItem[] = [
  { id: 'importar', label: 'Importar', icon: Upload, key: '5' },
  { id: 'reglas', label: 'Reglas', icon: Sparkles, key: '6' },
  { id: 'recurrentes', label: 'Recurrentes', icon: Repeat, key: '7' },
];

const NAV_SYSTEM: NavItem[] = [{ id: 'ajustes', label: 'Ajustes', icon: Settings, key: ',' }];

interface Props {
  view: View;
  onNavigate: (view: View) => void;
  accounts: Account[];
  /** The account the Movimientos list is filtered by, if any. */
  activeAccount?: string;
  onSelectAccount: (id: string) => void;
  onNewAccount: () => void;
  /** Rows waiting for a look; shown as a badge on Movimientos. */
  toReview: number;
  /** Movements marked to be paid back; shown as a badge on Rendiciones. */
  toClaim: number;
  /** Debts nobody has paid back yet; shown as a badge on Me deben. */
  owed: number;
  database: DatabaseStatus | null;
  theme: 'dark' | 'light';
  onToggleTheme: () => void;
}

export function Sidebar({
  view,
  onNavigate,
  accounts,
  activeAccount,
  onSelectAccount,
  onNewAccount,
  toReview,
  toClaim,
  owed,
  database,
  theme,
  onToggleTheme,
}: Props) {
  return (
    <aside
      data-sidebar
      className="w-60 shrink-0 flex flex-col border-r border-line bg-sidebar"
      // Leaves room for the traffic-light buttons of the native macOS window.
      style={{ paddingTop: isMac ? 'var(--titlebar-height, 28px)' : '12px' }}
    >
      <div className="px-4 pt-2 pb-4">
        <div className="flex items-center gap-2.5 px-2">
          <Logo size={28} />
          <span className="text-sm font-semibold tracking-tight">Sigma</span>
        </div>
      </div>

      <section aria-label="Saldos" className="px-3 min-h-0 overflow-y-auto">
        <div className="flex items-center justify-between px-2.5 pb-1.5">
          <h2 className="eyebrow">Saldos</h2>
          <button
            type="button"
            onClick={onNewAccount}
            aria-label="Nueva cuenta"
            title="Nueva cuenta"
            className="grid place-items-center size-5 rounded-[5px] text-text-subtle
              hover:text-text hover:bg-surface-hover transition-colors"
          >
            <Plus size={13} />
          </button>
        </div>
        {accounts.length === 0 ? (
          <p className="px-2.5 pb-2 text-label text-text-subtle">Aún no tienes cuentas.</p>
        ) : (
          <ul className="space-y-px">
            {accounts.map((account) => {
              const active = view === 'movimientos' && activeAccount === account.id;
              return (
                <li key={account.id}>
                  <button
                    type="button"
                    onClick={() => onSelectAccount(account.id)}
                    title={`Ver movimientos de ${account.name}`}
                    aria-current={active ? 'true' : undefined}
                    className={`flex items-center justify-between gap-2 w-full h-7 px-2.5 rounded-[7px]
                      text-body transition-colors
                      ${active ? 'bg-surface-hover text-text' : 'text-text-muted hover:text-text hover:bg-surface-hover/60'}`}
                  >
                    <span className="truncate">{account.name}</span>
                    {/* A balance is a fact, not a flow: neutral, never green or red. */}
                    <Money
                      amount={account.kind === 'credit' ? -account.balance : account.balance}
                      className="text-label shrink-0"
                    />
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <nav className="flex-1 px-3 pt-5 space-y-4 overflow-y-auto">
        <div className="space-y-0.5">
          {NAV_MAIN.map((item) => (
            <NavButton
              key={item.id}
              item={item}
              active={view === item.id || (item.id === 'cuentas' && view === 'conciliar')}
              badge={
                item.id === 'movimientos'
                  ? { count: toReview, label: 'por revisar' }
                  : item.id === 'rendiciones'
                    ? { count: toClaim, label: 'por rendir' }
                    : item.id === 'deudas'
                      ? { count: owed, label: owed === 1 ? 'deuda pendiente' : 'deudas pendientes' }
                      : undefined
              }
              onClick={() => onNavigate(item.id)}
            />
          ))}
        </div>

        <div className="space-y-0.5">
          <p className="eyebrow px-2.5 pb-1">Automatización</p>
          {NAV_AUTOMATION.map((item) => (
            <NavButton
              key={item.id}
              item={item}
              active={view === item.id}
              onClick={() => onNavigate(item.id)}
            />
          ))}
        </div>

        <div className="space-y-0.5 pt-1 border-t border-line">
          {NAV_SYSTEM.map((item) => (
            <NavButton
              key={item.id}
              item={item}
              active={view === item.id}
              onClick={() => onNavigate(item.id)}
            />
          ))}
        </div>
      </nav>

      <footer className="p-3 border-t border-line">
        <UpdateNotice />
        <div className="flex items-center justify-between gap-2 px-1.5">
          <div className="min-w-0">
            <p className="text-label font-medium truncate" title={database?.path ?? ''}>
              {database?.name ?? 'Sin base de datos'}.db
            </p>
            <p className="text-label text-text-subtle">v{database?.version ?? '—'}</p>
          </div>
          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={theme === 'dark' ? 'Usar tema claro' : 'Usar tema oscuro'}
            className="shrink-0 text-text-subtle hover:text-text transition-colors p-1.5"
          >
            {theme === 'dark' ? <Sun size={14} /> : <Moon size={14} />}
          </button>
        </div>
      </footer>
    </aside>
  );
}

function NavButton({
  item,
  active,
  badge,
  onClick,
}: {
  item: NavItem;
  active: boolean;
  badge?: { count: number; label: string };
  onClick: () => void;
}) {
  const Icon = item.icon;
  return (
    <button
      type="button"
      onClick={onClick}
      aria-current={active ? 'page' : undefined}
      title={`${item.label} (${shortcut(item.key)})`}
      className={`group flex items-center gap-2.5 w-full h-8 px-2.5 rounded-[8px]
        active:scale-[0.98] text-body transition-all duration-150
        ${
          active
            ? 'bg-surface text-text font-medium shadow-[var(--shadow-card)] ring-1 ring-line'
            : 'text-text-muted hover:text-text hover:bg-surface-hover/60'
        }`}
    >
      <Icon size={15} className={active ? 'text-accent' : ''} />
      <span className="flex-1 text-left">{item.label}</span>
      {badge && badge.count > 0 ? (
        <span
          title={`${badge.count} ${badge.label}`}
          className="min-w-5 h-[18px] px-1.5 grid place-items-center rounded-full
            bg-accent-soft text-accent text-label font-medium tnum"
        >
          {badge.count}
        </span>
      ) : (
        <kbd className="opacity-0 transition-opacity group-hover:opacity-100">
          {shortcut(item.key)}
        </kbd>
      )}
    </button>
  );
}
