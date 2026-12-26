import { useEffect, useMemo, useState } from 'react';
import { shortcut } from '../lib/platform';
import { PageHeader } from '../components/Card';
import { EmptyState } from '../components/EmptyState';
import { useBulkChange } from '../lib/bulkChange';
import { useActivity, useCounts } from '../lib/queries';
import { useFreshIds } from '../lib/useFreshIds';
import { periodFilters, THIS_MONTH, type Period } from '../lib/period';
import type { Account, Activity, ActivityFilters, Category, MovFilters } from '../lib/types';
import { FilterBar, PeriodPicker, Tabs, tabFilters, type TabId } from './MovimientosHeader';
import { BatchBar, MovimientosList } from './MovimientosList';
import { MovimientosFooter } from './MovimientosFooter';
import { FilterChips } from './MovimientosChips';
import { Inspector } from './Inspector';
import { MovimientosVincular } from './MovimientosVincular';
import type { Notify } from './CuentaModales';

interface Props {
  filters: MovFilters;
  onFilters: (next: MovFilters) => void;
  accounts: Account[];
  categories: Category[];
  notify: Notify;
  onManageCategories: () => void;
}

/**
 * Master and detail side by side: the list of what happened on the left, the
 * selected row open for editing on the right. The keyboard drives it —
 * J/K to move, Space to tick rows, Enter to confirm and advance — because
 * reviewing a month of movements is mostly repetition.
 *
 * Typing in the search box drops the period and looks across the whole history:
 * "when did I pay this?" is never about a month you already know.
 */
export function Movimientos({
  filters,
  onFilters,
  accounts,
  categories,
  notify,
  onManageCategories,
}: Props) {
  const [period, setPeriod] = useState<Period>(THIS_MONTH);
  const [tab, setTab] = useState<TabId>(filters.review ? 'review' : 'all');
  const [sort, setSort] = useState<NonNullable<ActivityFilters['sort']>>('date_desc');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [checked, setChecked] = useState<Set<string>>(new Set());
  const [searchInput, setSearchInput] = useState(filters.search ?? '');

  // Wait for a pause in the typing before asking the backend.
  useEffect(() => {
    const timer = setTimeout(() => {
      const text = searchInput.trim() || undefined;
      if (text !== filters.search) onFilters({ ...filters, search: text });
    }, 200);
    return () => clearTimeout(timer);
  }, [searchInput, filters, onFilters]);
  // ...and follow a search set from elsewhere (the command palette).
  useEffect(() => {
    if ((filters.search ?? '') !== searchInput.trim()) setSearchInput(filters.search ?? '');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filters.search]);

  // Arriving from "N por revisar" opens that tab once; the flag is not a filter.
  useEffect(() => {
    if (!filters.review) return;
    setTab('review');
    onFilters({ ...filters, review: undefined });
  }, [filters, onFilters]);

  const searching = Boolean(filters.search);
  // A range of days that came with the filters (from a report) replaces the month picker.
  const customRange = Boolean(filters.date_from || filters.date_to);
  const scope: ActivityFilters = {
    ...(searching || customRange ? {} : periodFilters(period)),
    ...filters,
    review: undefined,
  } as ActivityFilters;
  const activity = useActivity({ ...scope, ...tabFilters(tab), sort });
  const counts = useCounts(scope);
  const items = useMemo(() => activity.data ?? [], [activity.data]);
  const fresh = useFreshIds(items);
  const bulk = useBulkChange(categories, notify.error);

  const selected = items.find((item) => item.id === selectedId) ?? null;

  // Always have something open: the first row until you pick another.
  useEffect(() => {
    if (!selected && items.length > 0 && !activity.isPlaceholderData) setSelectedId(items[0].id);
  }, [selected, items, activity.isPlaceholderData]);
  useEffect(() => {
    setChecked((current) => {
      const next = new Set([...current].filter((id) => items.some((item) => item.id === id)));
      return next.size === current.size ? current : next;
    });
  }, [items]);

  function move(step: number) {
    if (items.length === 0) return;
    const at = items.findIndex((item) => item.id === selectedId);
    const next = items[Math.min(Math.max(at + step, 0), items.length - 1)];
    setSelectedId(next.id);
  }

  function toggle(item: Activity) {
    setChecked((current) => {
      const next = new Set(current);
      if (!next.delete(item.id)) next.add(item.id);
      return next;
    });
  }

  /** The next row that still needs a look, after the current one, wrapping round. */
  function advance() {
    const at = items.findIndex((item) => item.id === selectedId);
    const order = [...items.slice(at + 1), ...items.slice(0, Math.max(at, 0))];
    const next = order.find((item) => item.review_status === 'to_review');
    if (next) setSelectedId(next.id);
    else move(1);
  }

  function afterDelete() {
    const at = items.findIndex((item) => item.id === selectedId);
    const neighbour = items[at + 1] ?? items[at - 1];
    setSelectedId(neighbour?.id ?? null);
  }

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      const target = event.target as HTMLElement;
      if (target.closest('input, textarea, select, [contenteditable]')) return;
      if (document.querySelector('[role="dialog"]')) return;
      const key = event.key.toLowerCase();
      if (key === 'j' || key === 'arrowdown') {
        event.preventDefault();
        move(1);
      } else if (key === 'k' || key === 'arrowup') {
        event.preventDefault();
        move(-1);
      } else if (key === ' ' && (target === document.body || target.closest('[role="listbox"]'))) {
        event.preventDefault();
        const item = items.find((row) => row.id === selectedId);
        if (item) toggle(item);
      } else if (key === 'escape') {
        setChecked(new Set());
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  const batch = [...checked];

  return (
    <div className="@container h-full flex flex-col gap-4 min-h-0 w-full">
      <PageHeader
        title="Movimientos"
        hint={searching ? 'Buscando en todos los meses.' : 'Revisa, ordena y confirma lo que pasó.'}
        action={
          <PeriodPicker period={period} onChange={setPeriod} disabled={searching || customRange} />
        }
      />

      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <Tabs tab={tab} counts={counts.data} onChange={setTab} />
        <FilterChips filters={filters} onFilters={onFilters} />
      </div>
      <FilterBar
        search={searchInput}
        onSearch={setSearchInput}
        accounts={accounts}
        accountId={filters.account_id}
        onAccount={(account_id) => onFilters({ ...filters, account_id })}
        categories={categories}
        categoryId={filters.category_id}
        onCategory={(category_id) => onFilters({ ...filters, category_id })}
        sort={sort}
        onSort={setSort}
      />
      <MovimientosVincular notify={notify} />

      <div className="grid grid-cols-[minmax(0,1fr)_340px] gap-4 flex-1 min-h-0">
        <section
          aria-label="Lista de movimientos"
          className="flex flex-col min-h-0 bg-surface border border-line
            rounded-[var(--radius-panel)] shadow-[var(--shadow-panel)] overflow-hidden"
        >
          {batch.length > 0 && (
            <BatchBar
              count={batch.length}
              categories={categories}
              onConfirm={() => {
                bulk.mutate({ ids: batch, review_status: 'confirmed' });
                setChecked(new Set());
              }}
              onClaim={() => {
                bulk.mutate({ ids: batch, to_claim: true });
                setChecked(new Set());
              }}
              onCategory={(category_id) => {
                bulk.mutate({ ids: batch, category_id });
                setChecked(new Set());
              }}
              onClear={() => setChecked(new Set())}
            />
          )}
          <MovimientosList
            items={items}
            loading={activity.isLoading || activity.isPlaceholderData}
            grouped={sort.startsWith('date')}
            selectedId={selectedId}
            checked={checked}
            freshIds={fresh}
            onSelect={(item) => setSelectedId(item.id)}
            onToggleCheck={toggle}
            {...emptyCopy(tab, searching ? filters.search! : '')}
          />
        </section>

        {selected ? (
          <Inspector
            item={selected}
            accounts={accounts}
            categories={categories}
            onConfirmOnly={() => bulk.mutate({ ids: [selected.id], review_status: 'confirmed' })}
            onClaim={(to_claim) => bulk.mutate({ ids: [selected.id], to_claim })}
            onAdvance={advance}
            onDeleted={afterDelete}
            onManageCategories={onManageCategories}
            notify={notify}
          />
        ) : (
          <aside
            className="grid place-items-center bg-surface-raised border border-line
              rounded-[var(--radius-panel)] shadow-[var(--shadow-panel)]"
          >
            <EmptyState compact title="Elige un movimiento" hint="Aquí aparece para editarlo." />
          </aside>
        )}
      </div>

      <MovimientosFooter items={items} />
    </div>
  );
}

function emptyCopy(tab: TabId, search: string): { emptyTitle: string; emptyHint?: string } {
  if (search) {
    return {
      emptyTitle: `Nada que coincida con “${search}”`,
      emptyHint: 'Prueba con otra palabra, o con el nombre de la cuenta o la categoría.',
    };
  }
  switch (tab) {
    case 'review':
      return { emptyTitle: 'Todo al día', emptyHint: 'No queda nada por revisar aquí.' };
    case 'uncategorized':
      return { emptyTitle: 'Todo tiene categoría', emptyHint: 'Nada sin clasificar en este período.' };
    default:
      return {
        emptyTitle: 'Sin movimientos en este período',
        emptyHint: `Cambia el período o los filtros, o registra uno con ${shortcut('N')}.`,
      };
  }
}
