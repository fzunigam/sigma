import { ArrowRight } from 'lucide-react';
import { Card, SectionHeader } from '../components/Card';
import { categoryColor } from '../components/CategoryDot';
import { FlowChart } from '../components/charts/FlowChart';
import { RankBars } from '../components/charts/RankBars';
import { EmptyState } from '../components/EmptyState';
import { Money } from '../components/Money';
import { currentPeriod, monthEnd, monthLabel } from '../lib/format';
import { useCategoryReport, useOverview } from '../lib/queries';
import type { MovFilters } from '../lib/types';

const SHOWN = 6;

/** Cash flow of the last six months: income and spending side by side, net on top. */
export function FlujoDeCaja() {
  const overview = useOverview('6m');
  const months = overview.data?.months ?? [];
  const empty = months.every((month) => month.income === 0 && month.expense === 0);

  return (
    <Card>
      <SectionHeader
        title="Flujo de caja"
        hint="Últimos 6 meses"
        action={
          <ul className="flex items-center gap-3 text-label text-text-subtle">
            <Key color="var(--accent)" label="Ingresos" />
            <Key color="var(--cat-slate)" label="Gastos" />
            <Key color="var(--text)" label="Neto" line />
          </ul>
        }
      />
      <div className="mt-4">
        {overview.isLoading ? (
          <div className="h-[300px]" />
        ) : empty ? (
          <EmptyState compact title="Aún no hay movimientos" hint="El gráfico aparece con el primero." />
        ) : (
          <FlowChart months={months} height={300} />
        )}
      </div>
    </Card>
  );
}

function Key({ color, label, line = false }: { color: string; label: string; line?: boolean }) {
  return (
    <li className="flex items-center gap-1.5">
      <span
        className={line ? 'h-0.5 w-3 rounded-full' : 'size-2 rounded-[3px]'}
        style={{ background: color }}
      />
      {label}
    </li>
  );
}

/** What the month's money went to; each bar opens the movements behind it. */
export function TopCategorias({
  onGoToMovements,
  onGoToReports,
}: {
  onGoToMovements: (filters: MovFilters) => void;
  onGoToReports: () => void;
}) {
  const period = currentPeriod();
  const range = { from: `${period}-01`, to: monthEnd(period) };
  const report = useCategoryReport({ ...range, kind: 'expense' });
  const rows = (report.data?.items ?? []).slice(0, SHOWN);
  const all = report.data?.items ?? [];

  function open(id: string) {
    const row = all.find((item) => (item.category_id ?? 'none') === id);
    const filters: MovFilters = { date_from: range.from, date_to: range.to, kind: 'expense' };
    if (row?.category_id) filters.category_id = row.category_id;
    else filters.uncategorized = true;
    onGoToMovements(filters);
  }

  return (
    <Card>
      <SectionHeader
        title="Dónde se fue la plata"
        hint={`Gastos de ${monthLabel(period)}`}
        action={
          report.data && report.data.total > 0 ? (
            <Money amount={report.data.total} className="text-body font-semibold" />
          ) : undefined
        }
      />
      <div className="mt-3">
        {rows.length === 0 ? (
          <EmptyState compact title="Sin gastos este mes" hint="Aquí aparece en qué los usaste." />
        ) : (
          <RankBars
            rows={rows.map((row) => ({
              id: row.category_id ?? 'none',
              label: row.name,
              amount: row.total,
              color: categoryColor(row.color),
              hint: `${Math.round(row.share)}%`,
            }))}
            onSelect={open}
            actionLabel={(row) => `Ver los movimientos de ${row.label}`}
          />
        )}
      </div>
      {all.length > SHOWN && (
        <button
          type="button"
          onClick={onGoToReports}
          className="mt-3 inline-flex items-center gap-1 text-xs text-accent hover:underline"
        >
          Ver todas en Reportes <ArrowRight size={12} />
        </button>
      )}
    </Card>
  );
}
