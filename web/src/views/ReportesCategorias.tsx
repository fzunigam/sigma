import { useState } from 'react';
import { ArrowDownRight, ArrowUpRight } from 'lucide-react';
import { Card, SectionHeader } from '../components/Card';
import { categoryColor } from '../components/CategoryDot';
import { Donut, type Slice } from '../components/charts/Donut';
import { EmptyState } from '../components/EmptyState';
import { Segmented } from '../components/Field';
import { Money } from '../components/Money';
import type { CategoryReport, CategoryRow, MovementKind } from '../lib/types';

const SLICES = 7;

/** `+12%`, `−8%`, or a dash when there was nothing to compare against. */
export function changeText(change: number | null): string {
  if (change === null) return '—';
  if (change === 0) return '0%';
  return `${change > 0 ? '+' : '−'}${Math.abs(Math.round(change))}%`;
}

interface Props {
  report: CategoryReport | undefined;
  loading: boolean;
  kind: MovementKind;
  onKind: (kind: MovementKind) => void;
  onSelect: (row: CategoryRow) => void;
}

/** Where the money went (or came from): a ring for the shape, a table for the numbers. */
export function Categorias({ report, loading, kind, onKind, onSelect }: Props) {
  const [active, setActive] = useState<string | null>(null);
  const items = report?.items ?? [];
  const id = (row: CategoryRow) => row.category_id ?? 'none';

  const slices: Slice[] = items.slice(0, SLICES).map((row) => ({
    id: id(row),
    label: row.name,
    value: row.total,
    color: row.color ? categoryColor(row.color) : 'var(--text-subtle)',
  }));
  const rest = items.slice(SLICES).reduce((sum, row) => sum + row.total, 0);
  if (rest > 0) slices.push({ id: 'rest', label: 'Otras', value: rest, color: 'var(--line-strong)' });

  return (
    <Card>
      <SectionHeader
        title="Desglose por categoría"
        hint={kind === 'expense' ? 'En qué se fue la plata' : 'De dónde llegó la plata'}
        action={
          <div className="w-48">
            <Segmented
              ariaLabel="Qué desglosar"
              value={kind}
              onChange={onKind}
              options={[
                { value: 'expense', label: 'Gastos' },
                { value: 'income', label: 'Ingresos' },
              ]}
            />
          </div>
        }
      />

      {loading && !report ? (
        <div className="h-48" />
      ) : items.length === 0 ? (
        <EmptyState
          compact
          title={kind === 'expense' ? 'Sin gastos en este período' : 'Sin ingresos en este período'}
        />
      ) : (
        <div className="mt-5 grid gap-6 @2xl:grid-cols-[176px_minmax(0,1fr)] items-start">
          <div className="mx-auto">
            <Donut slices={slices} active={active} onActive={setActive}>
              <div>
                <p className="text-label text-text-subtle">Total</p>
                <Money amount={report!.total} compact figure className="text-xl font-display" />
              </div>
            </Donut>
          </div>

          <table className="w-full text-body tnum">
            <thead>
              <tr className="text-label text-text-subtle text-right">
                <th className="text-left font-medium pb-2">Categoría</th>
                <th className="font-medium pb-2">Monto</th>
                <th className="font-medium pb-2 w-12">%</th>
                <th className="font-medium pb-2 w-24" title="Frente al período anterior">
                  Variación
                </th>
              </tr>
            </thead>
            <tbody>
              {items.map((row) => (
                <tr
                  key={id(row)}
                  onClick={() => onSelect(row)}
                  onMouseEnter={() => setActive(items.indexOf(row) < SLICES ? id(row) : 'rest')}
                  onMouseLeave={() => setActive(null)}
                  className={`cursor-default border-t border-line transition-colors
                    ${active === id(row) ? 'bg-surface-hover' : 'hover:bg-surface-hover'}`}
                >
                  <td className="py-2 pl-1 pr-3 rounded-l-[8px]">
                    <button
                      type="button"
                      onClick={(event) => {
                        event.stopPropagation();
                        onSelect(row);
                      }}
                      title={`Ver los movimientos de ${row.name}`}
                      className="flex items-center gap-2 min-w-0 text-left"
                    >
                      <span
                        aria-hidden
                        className="size-2 rounded-full shrink-0"
                        style={{ background: row.color ? categoryColor(row.color) : 'var(--text-subtle)' }}
                      />
                      <span className={`truncate ${row.color ? '' : 'text-text-muted'}`}>
                        {row.name}
                      </span>
                      <span className="text-label text-text-subtle shrink-0">
                        {row.count} {row.count === 1 ? 'mov.' : 'movs.'}
                      </span>
                    </button>
                  </td>
                  <td className="py-2 text-right font-medium">
                    <Money amount={row.total} />
                  </td>
                  <td className="py-2 text-right text-text-muted">{Math.round(row.share)}%</td>
                  <td className="py-2 pr-1 text-right text-text-muted rounded-r-[8px]">
                    <span className="inline-flex items-center justify-end gap-0.5">
                      {row.change !== null && row.change !== 0 && (
                        row.change > 0 ? <ArrowUpRight size={12} /> : <ArrowDownRight size={12} />
                      )}
                      {changeText(row.change)}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
