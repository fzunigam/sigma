import { Card, SectionHeader } from '../components/Card';
import { FlowChart } from '../components/charts/FlowChart';
import { Legend } from '../components/charts/Legend';
import { LineChart } from '../components/charts/LineChart';
import { EmptyState } from '../components/EmptyState';
import { Money } from '../components/Money';
import { percent } from '../lib/format';
import type { Overview } from '../lib/types';

const ACCENT = 'var(--accent)';
const SLATE = 'var(--cat-slate)';
const STONE = 'var(--cat-stone)';

/** Month-by-month income and spending, and how much of the income was kept. */
export function FlujoYAhorro({ overview, label }: { overview: Overview | undefined; label: string }) {
  const months = overview?.months ?? [];
  const empty = months.every((month) => month.income === 0 && month.expense === 0);
  const rate = overview?.totals.savings_rate ?? null;

  return (
    <Card>
      <SectionHeader
        title="Flujo de caja y tasa de ahorro"
        hint={label}
        action={
          rate !== null ? (
            <div className="text-right">
              <p className="text-label text-text-subtle">Ahorro del período</p>
              <p className="text-body font-semibold tnum">{percent(rate)}</p>
            </div>
          ) : undefined
        }
      />
      {empty ? (
        <EmptyState compact title="Sin movimientos en este período" />
      ) : (
        <>
          <div className="mt-3 mb-2">
            <Legend
              items={[
                { label: 'Ingresos', color: ACCENT },
                { label: 'Gastos', color: SLATE },
                { label: 'Neto', color: 'var(--text)', line: true },
              ]}
            />
          </div>
          <FlowChart months={months} height={240} />

          <div className="mt-6 pt-5 border-t border-line">
            <p className="text-body font-medium">Tasa de ahorro mensual</p>
            <p className="text-label text-text-subtle mb-2">
              Del dinero que entró cada mes, cuánto se quedó contigo. Un mes sin ingresos no tiene tasa.
            </p>
            <LineChart
              months={months.map((month) => month.month)}
              unit="percent"
              height={160}
              series={[
                {
                  id: 'rate',
                  label: 'Tasa de ahorro',
                  color: ACCENT,
                  values: months.map((month) => month.savings_rate),
                  area: true,
                },
              ]}
            />
          </div>
        </>
      )}
    </Card>
  );
}

/** Net worth, what is available and what the cards owe, at the end of each month. */
export function Patrimonio({ overview, label }: { overview: Overview | undefined; label: string }) {
  const balances = overview?.balances ?? [];
  const first = balances[0];
  const last = balances[balances.length - 1];
  const flat = balances.every((b) => b.net_worth === 0 && b.available === 0 && b.debt === 0);

  return (
    <Card>
      <SectionHeader
        title="Evolución de patrimonio y deuda"
        hint={`${label} · al cierre de cada mes`}
        action={
          last && first && balances.length > 1 ? (
            <div className="text-right">
              <p className="text-label text-text-subtle">Cambio del patrimonio</p>
              <Money
                amount={last.net_worth - first.net_worth}
                tone="auto"
                signed
                className="text-body font-semibold"
              />
            </div>
          ) : undefined
        }
      />
      {flat ? (
        <EmptyState compact title="Sin saldos que mostrar" />
      ) : (
        <>
          <div className="mt-3 mb-2">
            <Legend
              items={[
                { label: 'Patrimonio neto', color: ACCENT, line: true },
                { label: 'Disponible', color: SLATE, line: true },
                { label: 'Deuda en tarjetas', color: STONE, line: true },
              ]}
            />
          </div>
          <LineChart
            months={balances.map((b) => b.month)}
            unit="money"
            height={220}
            series={[
              { id: 'net', label: 'Patrimonio neto', color: ACCENT, values: balances.map((b) => b.net_worth), area: true },
              { id: 'available', label: 'Disponible', color: SLATE, values: balances.map((b) => b.available) },
              { id: 'debt', label: 'Deuda en tarjetas', color: STONE, values: balances.map((b) => b.debt) },
            ]}
          />
        </>
      )}
    </Card>
  );
}
