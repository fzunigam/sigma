import { useState, type FormEvent } from 'react';
import { ReceiptText, X } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { ActivityRow } from '../components/ActivityRow';
import { Button } from '../components/Button';
import { Card, Page, PageHeader, SectionHeader } from '../components/Card';
import { EmptyState } from '../components/EmptyState';
import { Field, Input } from '../components/Field';
import { Money } from '../components/Money';
import { api, ApiError } from '../lib/api';
import { useBulkChange } from '../lib/bulkChange';
import { money } from '../lib/format';
import { invalidateMoney, useActivity } from '../lib/queries';
import type { Activity, Category } from '../lib/types';
import type { Notify } from './CuentaModales';
import { RendicionesHistorial, totalLabel } from './RendicionesHistorial';

interface Props {
  categories: Category[];
  notify: Notify;
  onEdit: (item: Activity) => void;
  onGoToMovements: () => void;
}

const sum = (items: Activity[], kind: Activity['kind']) =>
  items.reduce((total, item) => (item.kind === kind ? total + item.amount : total), 0);

/**
 * What someone else has to pay back. Movements get here by being marked "Por
 * rendir"; closing them makes a claim with its total, and the list starts over.
 * It has nothing to do with reconciling, which compares an account with the bank.
 */
export function Rendiciones({ categories, notify, onEdit, onGoToMovements }: Props) {
  const client = useQueryClient();
  const activity = useActivity({ to_claim: true });
  const bulk = useBulkChange(categories, notify.error);
  const [name, setName] = useState('');
  const [saving, setSaving] = useState(false);

  const items = activity.data ?? [];
  const spent = sum(items, 'expense');
  const received = sum(items, 'income');
  const total = spent - received;

  async function undo(id: string) {
    try {
      await api.undoClaim(id);
      invalidateMoney(client);
      notify.success('Rendición deshecha: sus movimientos vuelven a estar por rendir.');
    } catch (caught) {
      notify.error(caught instanceof ApiError ? caught.message : 'No se pudo deshacer.');
    }
  }

  async function close(event: FormEvent) {
    event.preventDefault();
    if (saving || items.length === 0) return;
    setSaving(true);
    try {
      const claim = await api.createClaim(name);
      setName('');
      invalidateMoney(client);
      notify.success(`Rendición lista por ${money(claim.total)}.`, {
        label: 'Deshacer',
        run: () => {
          setName(claim.name);
          void undo(claim.id);
        },
      });
    } catch (caught) {
      notify.error(caught instanceof ApiError ? caught.message : 'No se pudo rendir.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="@container">
      <Page>
        <PageHeader title="Rendiciones" hint="Lo que pagaste y te tienen que devolver." />

        <div className="grid gap-4 @3xl:grid-cols-[minmax(0,1fr)_300px] items-start">
          <Card padded={false} className="min-w-0 overflow-hidden">
            <SectionHeader
              title="Por rendir"
              hint={
                items.length > 0
                  ? `${items.length} ${items.length === 1 ? 'movimiento marcado' : 'movimientos marcados'}`
                  : undefined
              }
              className="p-5 pb-3"
            />
            {activity.isLoading ? null : items.length === 0 ? (
              <EmptyState
                title="Nada por rendir"
                hint="Marca «Por rendir» en un gasto o ingreso, al registrarlo o desde su detalle en Movimientos, y aparecerá aquí."
                action={
                  <Button size="sm" onClick={onGoToMovements}>
                    Ir a Movimientos
                  </Button>
                }
              />
            ) : (
              <ul className="@container divide-y divide-line" role="listbox" aria-label="Por rendir">
                {items.map((item) => (
                  <ActivityRow
                    key={item.id}
                    item={item}
                    showDate
                    claimList
                    onOpen={onEdit}
                    action={
                      <button
                        type="button"
                        onClick={(event) => {
                          event.stopPropagation();
                          bulk.mutate({ ids: [item.id], to_claim: false });
                        }}
                        aria-label={`No rendir ${item.description}`}
                        title="No rendir"
                        className="grid place-items-center size-7 rounded-[6px] text-text-subtle
                          hover:text-text hover:bg-surface-hover transition-colors shrink-0"
                      >
                        <X size={14} />
                      </button>
                    }
                  />
                ))}
              </ul>
            )}
          </Card>

          <Card>
            <p className="eyebrow">{totalLabel(total)}</p>
            <Money
              amount={Math.abs(total)}
              figure
              className="block text-[26px] leading-none font-display tracking-[-0.02em] mt-3"
            />
            {received > 0 && (
              <dl className="mt-4 space-y-1.5 text-xs text-text-muted">
                <Line label="Gastos" amount={spent} />
                <Line label="Ingresos que se descuentan" amount={received} />
              </dl>
            )}
            <form onSubmit={close} className="mt-5 space-y-4">
              <Field label="Nombre" htmlFor="rendicion-nombre" hint="Opcional, para reconocerla después.">
                <Input
                  id="rendicion-nombre"
                  value={name}
                  maxLength={80}
                  placeholder="Viaje de trabajo"
                  onChange={(event) => setName(event.target.value)}
                />
              </Field>
              <Button
                type="submit"
                variant="primary"
                full
                loading={saving}
                disabled={items.length === 0}
                icon={<ReceiptText size={14} />}
              >
                Rendir
              </Button>
            </form>
          </Card>
        </div>

        <RendicionesHistorial onUndo={undo} notify={notify} />
      </Page>
    </div>
  );
}

function Line({ label, amount }: { label: string; amount: number }) {
  return (
    <div className="flex justify-between gap-3">
      <dt>{label}</dt>
      <dd>
        <Money amount={amount} />
      </dd>
    </div>
  );
}
