import { ChevronLeft, ChevronRight, Search, X } from 'lucide-react';
import { Input, Select } from '../components/Field';
import { CategoryDot } from '../components/CategoryDot';
import { monthLabel, currentPeriod } from '../lib/format';
import { PERIOD_OPTIONS, shiftMonth, type Period, type PeriodMode } from '../lib/period';
import type { Account, ActivityCounts, ActivityFilters, Category } from '../lib/types';

// --- Period ---------------------------------------------------------------------

export function PeriodPicker({
  period,
  onChange,
  disabled,
}: {
  period: Period;
  onChange: (period: Period) => void;
  disabled: boolean;
}) {
  const arrow = `grid place-items-center size-8 rounded-[7px] text-text-muted
    hover:text-text hover:bg-surface-hover transition-colors
    disabled:opacity-30 disabled:pointer-events-none`;
  const month = period.mode === 'month';

  return (
    <div className={`flex items-center gap-1 ${disabled ? 'opacity-40 pointer-events-none' : ''}`}>
      {month && (
        <>
          <button
            type="button"
            aria-label="Mes anterior"
            className={arrow}
            onClick={() => onChange({ ...period, month: shiftMonth(period.month, -1) })}
          >
            <ChevronLeft size={16} />
          </button>
          <span className="min-w-32 text-center text-body font-medium capitalize">
            {monthLabel(period.month)}
          </span>
          <button
            type="button"
            aria-label="Mes siguiente"
            className={arrow}
            disabled={period.month >= currentPeriod()}
            onClick={() => onChange({ ...period, month: shiftMonth(period.month, 1) })}
          >
            <ChevronRight size={16} />
          </button>
        </>
      )}
      <Select
        aria-label="Período"
        value={period.mode}
        className="h-8 w-auto text-xs ml-1"
        onChange={(event) =>
          onChange({ mode: event.target.value as PeriodMode, month: currentPeriod() })
        }
      >
        {PERIOD_OPTIONS.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </Select>
    </div>
  );
}

// --- Tabs -----------------------------------------------------------------------

export type TabId = 'all' | 'expense' | 'income' | 'transfer' | 'review' | 'uncategorized';

const TABS: { id: TabId; label: string; count: keyof ActivityCounts }[] = [
  { id: 'all', label: 'Todos', count: 'all' },
  { id: 'expense', label: 'Gastos', count: 'expense' },
  { id: 'income', label: 'Ingresos', count: 'income' },
  { id: 'transfer', label: 'Traspasos', count: 'transfer' },
  { id: 'review', label: 'Por revisar', count: 'to_review' },
  { id: 'uncategorized', label: 'Sin categoría', count: 'uncategorized' },
];

/** What each tab adds to the list query. */
export function tabFilters(tab: TabId): ActivityFilters {
  switch (tab) {
    case 'expense':
    case 'income':
    case 'transfer':
      return { kind: tab };
    case 'review':
      return { review_status: 'to_review' };
    case 'uncategorized':
      return { uncategorized: true };
    default:
      return {};
  }
}

export function Tabs({
  tab,
  counts,
  onChange,
}: {
  tab: TabId;
  counts: ActivityCounts | undefined;
  onChange: (tab: TabId) => void;
}) {
  return (
    <div
      role="tablist"
      aria-label="Qué mostrar"
      className="inline-flex gap-0.5 p-1 bg-field border border-field-line
        rounded-[var(--radius-control)]"
    >
      {TABS.map(({ id, label, count }) => {
        const active = tab === id;
        const value = counts?.[count];
        return (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(id)}
            className={`flex items-center gap-1.5 h-7 px-3 rounded-[5px] text-xs font-medium
              transition-all duration-150
              ${
                active
                  ? 'bg-surface text-text shadow-[var(--shadow-card)]'
                  : 'text-text-subtle hover:text-text-muted'
              }`}
          >
            {label}
            {value !== undefined && (
              <span
                className={`tnum text-label ${
                  id === 'review' && value > 0 && !active ? 'text-accent' : 'text-text-subtle'
                }`}
              >
                {value}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}

// --- Filter bar -----------------------------------------------------------------

interface FilterBarProps {
  search: string;
  onSearch: (text: string) => void;
  accounts: Account[];
  accountId?: string;
  onAccount: (id: string | undefined) => void;
  categories: Category[];
  categoryId?: string;
  onCategory: (id: string | undefined) => void;
  sort: NonNullable<ActivityFilters['sort']>;
  onSort: (sort: NonNullable<ActivityFilters['sort']>) => void;
}

export function FilterBar(props: FilterBarProps) {
  const { search, onSearch, accounts, accountId, onAccount, categories, categoryId, onCategory } =
    props;
  const selected = categories.find((category) => category.id === categoryId);

  return (
    <div className="flex items-center gap-2">
      <div className="relative flex-1 min-w-48">
        <Search
          size={14}
          className="absolute left-3 top-1/2 -translate-y-1/2 text-text-subtle pointer-events-none"
        />
        <Input
          value={search}
          onChange={(event) => onSearch(event.target.value)}
          placeholder="Buscar por descripción, nota, cuenta o categoría"
          aria-label="Buscar movimientos"
          data-command-target="find"
          className="h-9 pl-9 pr-9"
        />
        {search && (
          <button
            type="button"
            onClick={() => onSearch('')}
            aria-label="Limpiar la búsqueda"
            className="absolute right-2 top-1/2 -translate-y-1/2 grid place-items-center
              size-6 rounded-[5px] text-text-subtle hover:text-text
              hover:bg-surface-hover transition-colors"
          >
            <X size={13} />
          </button>
        )}
      </div>

      <Select
        aria-label="Cuenta"
        value={accountId ?? ''}
        onChange={(event) => onAccount(event.target.value || undefined)}
        className="h-9 w-40 text-xs"
      >
        <option value="">Todas las cuentas</option>
        {accounts.map((account) => (
          <option key={account.id} value={account.id}>
            {account.name}
          </option>
        ))}
      </Select>

      <div className="relative">
        {selected && (
          <span className="absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none">
            <CategoryDot color={selected.color} />
          </span>
        )}
        <Select
          aria-label="Categoría"
          value={categoryId ?? ''}
          onChange={(event) => onCategory(event.target.value || undefined)}
          className={`h-9 w-44 text-xs ${selected ? 'pl-7' : ''}`}
        >
          <option value="">Todas las categorías</option>
          {categories.map((category) => (
            <option key={category.id} value={category.id}>
              {category.name}
            </option>
          ))}
        </Select>
      </div>

      <Select
        aria-label="Orden"
        value={props.sort}
        onChange={(event) => props.onSort(event.target.value as FilterBarProps['sort'])}
        className="h-9 w-40 text-xs"
      >
        <option value="date_desc">Más recientes</option>
        <option value="date_asc">Más antiguos</option>
        <option value="amount_desc">Monto mayor</option>
        <option value="amount_asc">Monto menor</option>
      </Select>
    </div>
  );
}
