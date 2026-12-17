import { Money } from '../components/Money';
import { shortcut } from '../lib/platform';
import type { Activity } from '../lib/types';

const HINTS: [string, string][] = [
  ['J K', 'moverse'],
  ['Espacio', 'seleccionar'],
  ['↵', 'confirmar'],
  [shortcut('K'), 'buscar o ir a'],
  [shortcut('N'), 'nuevo'],
];

/** Shortcuts on the left; on the right, the live totals of whatever is on screen. */
export function MovimientosFooter({ items }: { items: Activity[] }) {
  const income = items.reduce((sum, row) => sum + (row.kind === 'income' ? row.amount : 0), 0);
  const expense = items.reduce((sum, row) => sum + (row.kind === 'expense' ? row.amount : 0), 0);

  return (
    <footer className="flex items-center justify-between gap-6 px-1 h-8 shrink-0">
      <ul className="hidden @3xl:flex items-center gap-4 text-label text-text-subtle">
        {HINTS.map(([keys, label]) => (
          <li key={keys} className="flex items-center gap-1.5">
            <span className="keycap">{keys}</span>
            {label}
          </li>
        ))}
      </ul>

      <dl className="flex items-center gap-5 ml-auto text-label text-text-subtle">
        <Total label="Ingresos" amount={income} tone="positive" />
        <Total label="Gastos" amount={expense} tone="negative" />
        <Total label="Neto" amount={income - expense} tone="auto" signed />
      </dl>
    </footer>
  );
}

function Total({
  label,
  amount,
  tone,
  signed = false,
}: {
  label: string;
  amount: number;
  tone: 'positive' | 'negative' | 'auto';
  signed?: boolean;
}) {
  return (
    <div className="flex items-baseline gap-1.5">
      <dt>{label}</dt>
      <dd>
        <Money amount={amount} tone={tone} signed={signed} className="text-xs font-medium" />
      </dd>
    </div>
  );
}
