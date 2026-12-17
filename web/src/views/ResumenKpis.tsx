import type { ReactNode } from 'react';
import { Card } from '../components/Card';
import { Money } from '../components/Money';
import { monthLabel } from '../lib/format';
import type { Summary } from '../lib/types';

/** The four numbers that answer "how am I doing" before any clicking. */
export function ResumenKpis({ summary }: { summary: Summary }) {
  const { totals, accounts, month, previous_month: previous } = summary;
  const cards = accounts.filter((account) => account.kind === 'credit');
  const limit = cards.reduce((sum, account) => sum + account.credit_limit, 0);
  const used = limit > 0 ? Math.min(Math.round((totals.debt / limit) * 100), 100) : null;
  const delta = month.net - previous.net;

  return (
    <div className="grid grid-cols-2 @3xl:grid-cols-4 gap-4">
      <Kpi label="Patrimonio neto" amount={totals.net} emphasis>
        <p className="text-label text-text-subtle">Disponible menos deuda</p>
      </Kpi>

      <Kpi label="Disponible en cuentas" amount={totals.available}>
        <p className="text-label text-text-subtle">
          {accounts.length - cards.length === 1
            ? 'En una cuenta'
            : `En ${accounts.length - cards.length} cuentas`}
        </p>
      </Kpi>

      <Kpi label="Deuda en tarjetas" amount={totals.debt}>
        {cards.length === 0 ? (
          <p className="text-label text-text-subtle">Sin tarjetas</p>
        ) : (
          <div title={used === null ? undefined : `${used}% del cupo utilizado`}>
            <div className="h-1.5 rounded-full bg-surface-hover overflow-hidden">
              <div
                className="h-full rounded-full bg-accent transition-[width] duration-500"
                style={{ width: `${used ?? 0}%` }}
              />
            </div>
            <p className="text-label text-text-subtle mt-1.5">
              {used === null ? 'Sin cupo definido' : `${used}% del cupo utilizado`}
            </p>
          </div>
        )}
      </Kpi>

      <Kpi label={`Balance de ${monthLabel(month.period).split(' ')[0]}`} amount={month.net} auto>
        <p className="text-label text-text-subtle">
          {delta === 0 ? (
            `Igual que ${monthLabel(previous.period).split(' ')[0]}`
          ) : (
            <>
              <Money amount={delta} tone="auto" signed className="text-label" /> vs.{' '}
              {monthLabel(previous.period).split(' ')[0]}
            </>
          )}
        </p>
      </Kpi>
    </div>
  );
}

function Kpi({
  label,
  amount,
  auto = false,
  emphasis = false,
  children,
}: {
  label: string;
  amount: number;
  /** Colour by sign: only for a flow (the month's balance), never for a stock. */
  auto?: boolean;
  emphasis?: boolean;
  children: ReactNode;
}) {
  return (
    <Card className={`!p-5 ${emphasis ? 'bg-gradient-to-b from-surface-raised to-surface' : ''}`}>
      <p className="eyebrow">{label}</p>
      <Money
        amount={amount}
        tone={auto ? 'auto' : 'neutral'}
        animate
        figure
        className="block text-[26px] leading-none font-display tracking-[-0.02em] mt-3 mb-2.5"
      />
      {children}
    </Card>
  );
}
