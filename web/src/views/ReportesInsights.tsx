import type { ReactNode } from 'react';
import { Lightbulb } from 'lucide-react';
import { Card } from '../components/Card';
import { Money } from '../components/Money';
import { monthLabel, percent } from '../lib/format';
import type { CategoryReport, Overview } from '../lib/types';

/** A few sentences about what stands out, drawn from the numbers on the page. */
export function Insights({
  overview,
  expenses,
}: {
  overview: Overview | undefined;
  expenses: CategoryReport | undefined;
}) {
  const lines: { key: string; text: ReactNode }[] = [];
  const rate = overview?.totals.savings_rate ?? null;
  const months = overview?.months ?? [];

  if (rate !== null && months.length > 0) {
    const span = months.length === 1 ? 'este mes' : `en ${months.length} meses`;
    lines.push({
      key: 'rate',
      text:
        rate >= 0 ? (
          <>
            Ahorraste el <strong>{percent(rate)}</strong> de lo que ganaste {span}.
          </>
        ) : (
          <>
            Gastaste más de lo que ganaste {span}: <strong>{percent(rate)}</strong>.
          </>
        ),
    });
  }

  const top = expenses?.items[0];
  if (top && expenses && expenses.total > 0) {
    lines.push({
      key: 'top',
      text: (
        <>
          Lo que más pesa es <strong>{top.name}</strong>: el {Math.round(top.share)}% de tus gastos,{' '}
          <Money amount={top.total} />.
        </>
      ),
    });
  }

  const riser = (expenses?.items ?? [])
    .filter((row) => row.previous_total > 0 && row.total > row.previous_total)
    .sort((a, b) => b.total - b.previous_total - (a.total - a.previous_total))[0];
  if (riser && riser.change !== null && riser.change >= 10) {
    lines.push({
      key: 'riser',
      text: (
        <>
          <strong>{riser.name}</strong> subió {Math.round(riser.change)}% frente al período anterior
          (<Money amount={riser.total - riser.previous_total} signed />).
        </>
      ),
    });
  }

  const heaviest = months.length > 1 ? [...months].sort((a, b) => b.expense - a.expense)[0] : null;
  if (heaviest && heaviest.expense > 0) {
    lines.push({
      key: 'month',
      text: (
        <>
          Tu mes de mayor gasto fue <strong className="capitalize">{monthLabel(heaviest.month)}</strong>:{' '}
          <Money amount={heaviest.expense} />.
        </>
      ),
    });
  }

  if (lines.length === 0) return null;

  return (
    <Card className="!py-4">
      <ul className="grid gap-x-8 gap-y-2.5 @3xl:grid-cols-2">
        {lines.map((line) => (
          <li key={line.key} className="flex items-start gap-2.5 text-body text-text-muted">
            <span
              className="mt-0.5 grid place-items-center size-5 rounded-full shrink-0
                bg-accent-soft text-accent"
            >
              <Lightbulb size={11} />
            </span>
            <span className="[&_strong]:font-medium [&_strong]:text-text">{line.text}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
