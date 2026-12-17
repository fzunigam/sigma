import { useState } from 'react';
import { ChevronDown, History, Repeat, X } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { Button } from '../components/Button';
import { Card, Page, PageHeader, SectionHeader } from '../components/Card';
import { CategoryDot } from '../components/CategoryDot';
import { EmptyState } from '../components/EmptyState';
import { Money } from '../components/Money';
import { api, ApiError } from '../lib/api';
import { shortDate } from '../lib/format';
import { keys, useRecurring } from '../lib/queries';
import type { MovFilters, RecurringItem } from '../lib/types';
import type { Notify } from './CuentaModales';

interface Props {
  notify: Notify;
  onGoToMovements: (filters: MovFilters) => void;
}

/**
 * The monthly commitments hiding in the history: subscriptions, fees, rent.
 * Sigma finds them by themselves; the only decisions left to the person are
 * "this one is not really a subscription" and "this one is, even if it looks
 * irregular" (from the detail of a movement).
 */
export function Recurrentes({ notify, onGoToMovements }: Props) {
  const client = useQueryClient();
  const query = useRecurring();
  const [showDismissed, setShowDismissed] = useState(false);
  const report = query.data;

  async function decide(run: () => Promise<unknown>, message: string, undo?: () => Promise<unknown>) {
    try {
      await run();
      await client.invalidateQueries({ queryKey: keys.recurring });
      notify.success(
        message,
        undo
          ? {
              label: 'Deshacer',
              run: () => void undo().then(() => client.invalidateQueries({ queryKey: keys.recurring })),
            }
          : undefined,
      );
    } catch (caught) {
      notify.error(caught instanceof ApiError ? caught.message : 'No se pudo guardar.');
    }
  }

  const dismiss = (item: RecurringItem) =>
    decide(
      () => api.markRecurring({ status: 'dismissed', key: item.key, description: item.name }),
      `«${item.name}» ya no cuenta como recurrente.`,
      () => api.clearRecurringMark(item.key),
    );

  const forget = (item: RecurringItem) =>
    decide(() => api.clearRecurringMark(item.key), 'Vuelve a depender de su patrón.');

  return (
    <Page>
      <PageHeader
        title="Recurrentes"
        hint="Lo que se repite cada mes, detectado de tu historial confirmado."
      />

      {query.isLoading ? null : !report || report.items.length === 0 ? (
        <Card>
          <EmptyState
            title="Todavía no hay cobros que se repitan"
            hint="Aparecen solos cuando un gasto confirmado se repite dos meses seguidos por un monto parecido. También puedes marcar uno desde su detalle en Movimientos."
          />
        </Card>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <Stat label="Compromiso mensual" amount={report.totals.monthly} />
            <Stat label="Proyección anual" amount={report.totals.yearly} />
            <Card>
              <p className="eyebrow">Cobros activos</p>
              <p className="block text-[26px] leading-none font-display tracking-[-0.02em] mt-3 tnum">
                {report.totals.count}
              </p>
            </Card>
          </div>

          <section className="space-y-3">
            <SectionHeader title="Próximos cobros" hint="Ordenados por fecha estimada." />
            <Card padded={false} className="divide-y divide-line overflow-hidden">
              {report.items.map((item) => (
                <Row
                  key={item.key}
                  item={item}
                  onHistory={() => onGoToMovements({ search: item.search })}
                  onDismiss={() => void dismiss(item)}
                  onForget={() => void forget(item)}
                />
              ))}
            </Card>
          </section>
        </>
      )}

      {report && report.dismissed.length > 0 && (
        <section className="space-y-3">
          <button
            type="button"
            onClick={() => setShowDismissed((open) => !open)}
            aria-expanded={showDismissed}
            className="flex items-center gap-1.5 text-xs text-text-subtle hover:text-text transition-colors"
          >
            <ChevronDown
              size={13}
              className={`transition-transform ${showDismissed ? '' : '-rotate-90'}`}
            />
            {report.dismissed.length} {report.dismissed.length === 1 ? 'descartado' : 'descartados'}
          </button>
          {showDismissed && (
            <Card padded={false} className="divide-y divide-line overflow-hidden">
              {report.dismissed.map((one) => (
                <div key={one.key} className="flex items-center justify-between gap-3 px-4 py-2.5">
                  <span className="text-body text-text-muted truncate">{one.label}</span>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() =>
                      void decide(() => api.clearRecurringMark(one.key), 'Se vuelve a vigilar.')
                    }
                  >
                    Volver a considerar
                  </Button>
                </div>
              ))}
            </Card>
          )}
        </section>
      )}
    </Page>
  );
}

function Stat({ label, amount }: { label: string; amount: number }) {
  return (
    <Card>
      <p className="eyebrow">{label}</p>
      <Money
        amount={amount}
        figure
        className="block text-[26px] leading-none font-display tracking-[-0.02em] mt-3"
      />
    </Card>
  );
}

function Row({
  item,
  onHistory,
  onDismiss,
  onForget,
}: {
  item: RecurringItem;
  onHistory: () => void;
  onDismiss: () => void;
  onForget: () => void;
}) {
  const confirmed = item.status === 'confirmed';
  return (
    <div className="flex items-center gap-4 px-4 py-3">
      <span className="grid place-items-center size-8 rounded-full bg-surface-hover shrink-0">
        {item.category_color ? (
          <CategoryDot color={item.category_color} size={9} />
        ) : (
          <Repeat size={13} className="text-text-subtle" />
        )}
      </span>

      <div className="flex-1 min-w-0">
        <p className="text-body font-medium truncate">{item.name}</p>
        <p className="text-label text-text-subtle truncate">
          {confirmed ? 'Lo marcaste tú' : `${item.charges} cobros seguidos`} · {item.account_name}
          {item.category_name ? ` · ${item.category_name}` : ''}
        </p>
      </div>

      <div className="text-right shrink-0 w-32">
        <Money amount={item.amount} className="text-body font-medium" />
        <p className={`text-label ${item.overdue ? 'text-caution' : 'text-text-subtle'}`}>
          {item.overdue ? `Debió cobrarse el ${shortDate(item.next_date)}` : `Próximo: ${shortDate(item.next_date)}`}
        </p>
      </div>

      <div className="flex items-center gap-1 shrink-0">
        <Button size="sm" variant="ghost" icon={<History size={12} />} onClick={onHistory}>
          Historial
        </Button>
        <button
          type="button"
          onClick={confirmed ? onForget : onDismiss}
          aria-label={confirmed ? `Quitar la marca de ${item.name}` : `${item.name} no es recurrente`}
          title={confirmed ? 'Quitar mi marca' : 'No es recurrente'}
          className="grid place-items-center size-7 rounded-[6px] text-text-subtle
            hover:text-text hover:bg-surface-hover transition-colors"
        >
          <X size={13} />
        </button>
      </div>
    </div>
  );
}
