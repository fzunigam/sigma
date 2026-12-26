import { useEffect, useMemo, useRef } from 'react';
import { Check, ReceiptText, X } from 'lucide-react';
import { ActivityRow } from '../components/ActivityRow';
import { Button } from '../components/Button';
import { EmptyState } from '../components/EmptyState';
import { Select } from '../components/Field';
import { Money } from '../components/Money';
import { dayLabel } from '../lib/format';
import type { Activity, Category } from '../lib/types';

interface Props {
  items: Activity[];
  loading: boolean;
  /** Group under a header per day. Off when sorting by amount: days would scatter. */
  grouped: boolean;
  selectedId: string | null;
  checked: Set<string>;
  freshIds: Set<string>;
  emptyTitle: string;
  emptyHint?: string;
  onSelect: (item: Activity) => void;
  onToggleCheck: (item: Activity) => void;
}

type Entry =
  | { type: 'day'; date: string; net: number }
  | { type: 'row'; item: Activity };

/** Net of a day: what came in minus what went out. Transfers are not either. */
function dayNet(rows: Activity[]): number {
  return rows.reduce(
    (sum, row) =>
      row.kind === 'income' ? sum + row.amount : row.kind === 'expense' ? sum - row.amount : sum,
    0,
  );
}

function buildEntries(items: Activity[], grouped: boolean): Entry[] {
  if (!grouped) return items.map((item) => ({ type: 'row', item }));
  const entries: Entry[] = [];
  let start = 0;
  for (let index = 1; index <= items.length; index += 1) {
    if (index === items.length || items[index].date !== items[start].date) {
      entries.push({ type: 'day', date: items[start].date, net: dayNet(items.slice(start, index)) });
      for (const item of items.slice(start, index)) entries.push({ type: 'row', item });
      start = index;
    }
  }
  return entries;
}

/** The master half of the split view: rows grouped by day, with a subtotal each. */
export function MovimientosList({
  items,
  loading,
  grouped,
  selectedId,
  checked,
  freshIds,
  emptyTitle,
  emptyHint,
  onSelect,
  onToggleCheck,
}: Props) {
  const entries = useMemo(() => buildEntries(items, grouped), [items, grouped]);
  const list = useRef<HTMLUListElement>(null);

  // Keep the row the keyboard moved to in view.
  useEffect(() => {
    if (!selectedId) return;
    list.current
      ?.querySelector(`[data-id="${CSS.escape(selectedId)}"]`)
      ?.scrollIntoView({ block: 'nearest' });
  }, [selectedId]);

  if (loading && items.length === 0) return <RowsSkeleton />;
  if (items.length === 0) {
    return (
      <div className="flex-1 grid place-items-center">
        <EmptyState title={emptyTitle} hint={emptyHint} />
      </div>
    );
  }

  return (
    <ul
      ref={list}
      role="listbox"
      aria-label="Movimientos"
      aria-multiselectable
      className="@container flex-1 min-h-0 overflow-y-auto"
    >
      {entries.map((entry) =>
        entry.type === 'day' ? (
          <li
            key={`day-${entry.date}`}
            role="presentation"
            className="sticky top-0 z-10 flex items-center justify-between h-8 px-4
              bg-surface/95 backdrop-blur border-b border-line"
          >
            <span className="eyebrow capitalize">{dayLabel(entry.date)}</span>
            {entry.net !== 0 && (
              <Money amount={entry.net} tone="auto" signed className="text-label" />
            )}
          </li>
        ) : (
          <ActivityRow
            key={entry.item.id}
            item={entry.item}
            selected={entry.item.id === selectedId}
            checked={checked.has(entry.item.id)}
            selecting={checked.size > 0}
            fresh={freshIds.has(entry.item.id)}
            onOpen={onSelect}
            onToggleCheck={onToggleCheck}
          />
        ),
      )}
    </ul>
  );
}

/** Appears over the list while rows are checked. */
export function BatchBar({
  count,
  categories,
  onConfirm,
  onClaim,
  onCategory,
  onClear,
}: {
  count: number;
  categories: Category[];
  onConfirm: () => void;
  onClaim: () => void;
  onCategory: (id: string | null) => void;
  onClear: () => void;
}) {
  return (
    <div
      className="flex items-center gap-2 px-4 h-12 shrink-0 bg-accent-soft border-b border-line
        animate-rise"
    >
      <span className="text-xs font-medium text-accent mr-1 whitespace-nowrap">
        {count} {count === 1 ? 'seleccionado' : 'seleccionados'}
      </span>
      <Button size="sm" variant="secondary" icon={<Check size={12} />} onClick={onConfirm}>
        Confirmar
      </Button>
      <Button size="sm" variant="secondary" icon={<ReceiptText size={12} />} onClick={onClaim}>
        Por rendir
      </Button>
      <Select
        aria-label="Asignar categoría a la selección"
        value=""
        className="h-7 w-44 text-xs"
        onChange={(event) => {
          const value = event.target.value;
          if (value) onCategory(value === '__none__' ? null : value);
        }}
      >
        <option value="">Asignar categoría…</option>
        <option value="__none__">Sin categoría</option>
        {categories.map((category) => (
          <option key={category.id} value={category.id}>
            {category.name}
          </option>
        ))}
      </Select>
      <span className="flex-1" />
      <button
        type="button"
        onClick={onClear}
        className="inline-flex items-center gap-1 text-xs text-text-muted hover:text-text
          transition-colors whitespace-nowrap"
      >
        <X size={12} /> Quitar selección
      </button>
    </div>
  );
}

/** Placeholder rows shaped like the real ones, so the panel doesn't jump on load. */
function RowsSkeleton() {
  return (
    <ul className="divide-y divide-line" aria-label="Cargando">
      {[0, 1, 2, 3, 4, 5].map((row) => (
        <li key={row} className="flex items-center gap-3 h-[46px] px-4 animate-shimmer">
          <span className="size-5 rounded-full bg-surface-hover shrink-0" />
          <div className="h-3 w-40 rounded bg-surface-hover flex-1 max-w-56" />
          <div className="h-3 w-16 rounded bg-surface-hover ml-auto" />
        </li>
      ))}
    </ul>
  );
}
