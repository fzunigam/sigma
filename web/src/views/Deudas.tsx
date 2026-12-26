import { useState, type ReactNode } from 'react';
import { Check, Plus, RotateCcw } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { Button } from '../components/Button';
import { Card, Page, PageHeader, SectionHeader } from '../components/Card';
import { EmptyState } from '../components/EmptyState';
import { Money } from '../components/Money';
import { api, ApiError } from '../lib/api';
import { money, shortDate } from '../lib/format';
import { keys, useDebts } from '../lib/queries';
import type { Debt } from '../lib/types';
import type { Notify } from './CuentaModales';
import { DebtFields, useDebtForm } from './DeudaForm';
import { DeudaModal } from './DeudaModal';

const sum = (debts: Debt[]) => debts.reduce((total, debt) => total + debt.amount, 0);

/**
 * What other people owe, as a reminder. It is a register and nothing else: no
 * account, movement or report knows about it, so nothing here moves a balance.
 */
export function Deudas({ notify }: { notify: Notify }) {
  const client = useQueryClient();
  const debts = useDebts();
  const [editing, setEditing] = useState<Debt | null>(null);

  const all = debts.data ?? [];
  const owed = all.filter((debt) => !debt.paid_at);
  const paid = all
    .filter((debt) => debt.paid_at)
    .sort((a, b) => b.paid_at!.localeCompare(a.paid_at!));
  const people = byPerson(owed);

  const reload = () => client.invalidateQueries({ queryKey: keys.debts });

  const form = useDebtForm(async (input) => {
    await api.createDebt(input);
    void reload();
  });

  async function setPaid(debt: Debt, value: boolean) {
    try {
      await api.setDebtPaid(debt.id, value);
      void reload();
      if (value) {
        notify.success(`${debt.person} te pagó ${money(debt.amount)}.`, {
          label: 'Deshacer',
          run: () => void setPaid(debt, false),
        });
      }
    } catch (caught) {
      notify.error(caught instanceof ApiError ? caught.message : 'No se pudo guardar.');
    }
  }

  const pay = (debt: Debt) => (
    <Button
      size="sm"
      icon={<Check size={12} />}
      onClick={() => setPaid(debt, true)}
      aria-label={`${debt.person} ya me pagó ${money(debt.amount)}`}
    >
      Ya me pagó
    </Button>
  );

  return (
    <div className="@container">
      <Page>
        <PageHeader
          title="Me deben"
          hint="Para no olvidarlo. Es solo un registro: no cambia tus saldos, movimientos ni reportes."
        />

        <div className="grid gap-4 @3xl:grid-cols-[minmax(0,1fr)_300px] items-start">
          <div className="min-w-0 space-y-4">
            <Card padded={false} className="overflow-hidden">
              <SectionHeader title="Pendiente" className="p-5 pb-3" />
              {debts.isError ? (
                <EmptyState compact title="No se pudo cargar" hint={debts.error.message} />
              ) : debts.isLoading ? null : owed.length === 0 ? (
                <EmptyState title="Nadie te debe plata" hint="Cuando prestes o pagues por alguien, anótalo aquí." />
              ) : (
                <ul className="divide-y divide-line">
                  {people.map(([first, ...rest]) =>
                    rest.length === 0 ? (
                      <Row
                        key={first.id}
                        debt={first}
                        title={first.person}
                        detail={detail(first)}
                        onOpen={setEditing}
                        action={pay(first)}
                      />
                    ) : (
                      <li key={first.id}>
                        <div className="flex items-center justify-between gap-3 px-5 pt-3 pb-1">
                          <h3 className="text-body font-medium truncate">{first.person}</h3>
                          <span className="text-label text-text-subtle shrink-0">
                            En total{' '}
                            <Money amount={sum([first, ...rest])} className="text-body font-medium" />
                          </span>
                        </div>
                        <ul className="pb-1">
                          {[first, ...rest].map((debt) => (
                            <Row
                              key={debt.id}
                              debt={debt}
                              nested
                              title={debt.note || 'Sin detalle'}
                              detail={shortDate(debt.date)}
                              onOpen={setEditing}
                              action={pay(debt)}
                            />
                          ))}
                        </ul>
                      </li>
                    ),
                  )}
                </ul>
              )}
            </Card>

            {paid.length > 0 && (
              <Card padded={false} className="overflow-hidden">
                <SectionHeader title="Ya pagadas" className="p-5 pb-3" />
                <ul className="divide-y divide-line">
                  {paid.map((debt) => (
                    <Row
                      key={debt.id}
                      debt={debt}
                      title={debt.person}
                      detail={`${debt.note ? `${debt.note} · ` : ''}pagada el ${shortDate(debt.paid_at!)}`}
                      onOpen={setEditing}
                      action={
                        <Button
                          size="sm"
                          variant="ghost"
                          icon={<RotateCcw size={12} />}
                          onClick={() => setPaid(debt, false)}
                          aria-label={`${debt.person} todavía me debe ${money(debt.amount)}`}
                        >
                          Aún me debe
                        </Button>
                      }
                    />
                  ))}
                </ul>
              </Card>
            )}
          </div>

          <Card>
            <p className="eyebrow">Te deben</p>
            <Money
              amount={sum(owed)}
              figure
              className="block text-[26px] leading-none font-display tracking-[-0.02em] mt-3"
            />
            <form onSubmit={form.submit} className="mt-5 space-y-4">
              <DebtFields id="deuda" form={form} />
              <Button type="submit" variant="primary" full loading={form.saving} icon={<Plus size={14} />}>
                Anotar
              </Button>
            </form>
          </Card>
        </div>
      </Page>

      {editing && (
        <DeudaModal
          debt={editing}
          onClose={() => setEditing(null)}
          onSave={async (input) => {
            await api.updateDebt(editing.id, input);
            void reload();
            setEditing(null);
          }}
          onDelete={async () => {
            await api.deleteDebt(editing.id);
            void reload();
            setEditing(null);
            notify.success('Deuda eliminada.');
          }}
        />
      )}
    </div>
  );
}

function Row({
  debt,
  title,
  detail: subtitle,
  nested = false,
  onOpen,
  action,
}: {
  debt: Debt;
  title: string;
  detail: string;
  nested?: boolean;
  onOpen: (debt: Debt) => void;
  action: ReactNode;
}) {
  return (
    <li className="flex items-center gap-3 pr-5 hover:bg-surface-hover transition-colors">
      <button
        type="button"
        onClick={() => onOpen(debt)}
        title="Editar"
        className={`flex items-center gap-3 min-w-0 flex-1 h-12 text-left ${nested ? 'pl-8' : 'pl-5'}`}
      >
        <span className="min-w-0 flex-1">
          <span className={`block text-body truncate ${nested ? 'text-text-muted' : 'font-medium'}`}>
            {title}
          </span>
          <span className="block text-label text-text-subtle truncate">{subtitle}</span>
        </span>
        <Money amount={debt.amount} className={`text-body ${nested ? '' : 'font-medium'}`} />
      </button>
      {action}
    </li>
  );
}

const detail = (debt: Debt) =>
  debt.note ? `${debt.note} · ${shortDate(debt.date)}` : shortDate(debt.date);

/** One group per person, most recent first. "José" and "jose" are the same one. */
function byPerson(debts: Debt[]): Debt[][] {
  const groups = new Map<string, Debt[]>();
  for (const debt of debts) {
    const key = debt.person.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    groups.set(key, [...(groups.get(key) ?? []), debt]);
  }
  return [...groups.values()];
}
