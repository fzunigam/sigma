import { X } from 'lucide-react';
import { shortDate } from '../lib/format';
import type { MovFilters } from '../lib/types';

/**
 * The filters that do not have a control of their own in the bar — a range of
 * days, "no category", only spending — shown as removable chips. They arrive
 * from a report or the overview, and each one explains why the list is shorter
 * than the month and how to widen it again.
 */
export function FilterChips({
  filters,
  onFilters,
}: {
  filters: MovFilters;
  onFilters: (next: MovFilters) => void;
}) {
  const chips: { key: string; label: string; clear: Partial<MovFilters> }[] = [];

  if (filters.date_from || filters.date_to) {
    const from = filters.date_from ? shortDate(filters.date_from) : 'el inicio';
    const to = filters.date_to ? shortDate(filters.date_to) : 'hoy';
    chips.push({
      key: 'range',
      label: `${from} – ${to}`,
      clear: { date_from: undefined, date_to: undefined },
    });
  }
  if (filters.uncategorized) {
    chips.push({ key: 'none', label: 'Sin categoría', clear: { uncategorized: undefined } });
  }
  if (filters.kind) {
    chips.push({
      key: 'kind',
      label: filters.kind === 'expense' ? 'Solo gastos' : 'Solo ingresos',
      clear: { kind: undefined },
    });
  }
  if (chips.length === 0) return null;

  return (
    <ul className="flex flex-wrap items-center gap-2">
      {chips.map((chip) => (
        <li key={chip.key}>
          <button
            type="button"
            onClick={() => onFilters({ ...filters, ...chip.clear })}
            title="Quitar este filtro"
            className="inline-flex items-center gap-1.5 h-7 pl-3 pr-2 rounded-full text-xs
              font-medium bg-accent-soft text-accent hover:brightness-110 transition-all"
          >
            {chip.label}
            <X size={12} aria-hidden />
            <span className="sr-only">Quitar el filtro {chip.label}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
