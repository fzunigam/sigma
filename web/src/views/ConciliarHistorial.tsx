import { useState } from 'react';
import { ChevronRight } from 'lucide-react';
import { ActivityRow } from '../components/ActivityRow';
import { Card, SectionHeader } from '../components/Card';
import { EmptyState } from '../components/EmptyState';
import { Modal } from '../components/Modal';
import { Money } from '../components/Money';
import { shortDate } from '../lib/format';
import { useReconciliationMovements, useReconciliations } from '../lib/queries';
import type { Reconciliation } from '../lib/types';

/** How a close ended, in words: balanced, with a gap, or with the gap booked. */
export function outcome(item: Reconciliation): string {
  if (item.difference === null) return 'Global (Sigma 1.x)';
  if (item.difference === 0) return 'Cuadrada';
  return item.adjusted ? 'Ajustada' : 'Con diferencia';
}

interface Props {
  /** Only this account's closes; every account when omitted. */
  accountId?: string;
  limit?: number;
  title?: string;
}

/** The closes so far, newest first. Each one opens to show what it sealed. */
export function ConciliarHistorial({ accountId, limit, title = 'Historial de cierres' }: Props) {
  const history = useReconciliations(accountId, limit);
  const [open, setOpen] = useState<Reconciliation | null>(null);
  const items = history.data ?? [];

  return (
    <>
      <Card padded={false}>
        <SectionHeader title={title} className="p-5 pb-3" />
        {items.length === 0 ? (
          <EmptyState compact title="Aún no hay cierres" hint="Aquí quedan los que hagas." />
        ) : (
          <ul className="divide-y divide-line">
            {items.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() => setOpen(item)}
                  className="flex items-center gap-3 w-full px-5 h-12 text-left
                    hover:bg-surface-hover transition-colors"
                >
                  <span className="min-w-0 flex-1">
                    <span className="block text-body font-medium truncate">
                      {shortDate(item.date)}
                      {!accountId && (
                        <span className="text-text-subtle font-normal">
                          {' · '}
                          {item.account_name ?? 'Todas las cuentas'}
                        </span>
                      )}
                    </span>
                    <span className="block text-label text-text-subtle">
                      {outcome(item)}
                      {item.movement_count > 0 && ` · ${item.movement_count} mov.`}
                    </span>
                  </span>
                  {item.difference !== null && item.difference !== 0 && (
                    <Money amount={item.difference} signed className="text-xs text-text-muted" />
                  )}
                  <ChevronRight size={14} className="text-text-subtle shrink-0" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {open && <Detalle item={open} onClose={() => setOpen(null)} />}
    </>
  );
}

function Detalle({ item, onClose }: { item: Reconciliation; onClose: () => void }) {
  const movements = useReconciliationMovements(item.id);
  const rows = movements.data ?? [];
  const isCard = item.account_kind === 'credit';

  return (
    <Modal
      width="lg"
      title={`${item.account_name ?? 'Conciliación global'} · ${shortDate(item.date)}`}
      hint={outcome(item)}
      onClose={onClose}
    >
      {item.statement_balance !== null && item.calculated_balance !== null && (
        <dl className="grid grid-cols-3 gap-4 rounded-[var(--radius-control)] bg-canvas border border-line p-4">
          <Figure label={isCard ? 'Deuda en Sigma' : 'Saldo en Sigma'} amount={item.calculated_balance} />
          <Figure
            label={isCard ? 'Cupo utilizado (banco)' : 'Saldo del banco'}
            amount={item.statement_balance}
          />
          <Figure label="Diferencia" amount={item.difference ?? 0} signed />
        </dl>
      )}

      {item.notes && <p className="text-xs text-text-muted mt-3">{item.notes}</p>}

      <p className="eyebrow mt-5 mb-1">
        {item.movement_count > 0 ? `Movimientos que cerró (${rows.length})` : 'Movimientos que cerró'}
      </p>
      {item.account_id === null && item.movement_count === 0 ? (
        <p className="text-xs text-text-subtle py-3">
          Esta conciliación viene de Sigma 1.x, que no guardaba qué movimientos cerraba.
        </p>
      ) : rows.length === 0 && !movements.isLoading ? (
        <p className="text-xs text-text-subtle py-3">Este cierre no sellaba movimientos.</p>
      ) : (
        <ul className="@container divide-y divide-line max-h-[320px] overflow-y-auto -mx-2">
          {rows.map((row) => (
            <ActivityRow key={row.id} item={row} showDate onOpen={() => undefined} />
          ))}
        </ul>
      )}
    </Modal>
  );
}

function Figure({ label, amount, signed = false }: { label: string; amount: number; signed?: boolean }) {
  return (
    <div>
      <dt className="text-label text-text-subtle">{label}</dt>
      <dd className="mt-1">
        <Money amount={amount} signed={signed && amount !== 0} className="text-body font-semibold" />
      </dd>
    </div>
  );
}
