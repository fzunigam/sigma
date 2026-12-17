import { useState } from 'react';
import { CreditCard, MoreHorizontal, Plus, Scale, Wallet } from 'lucide-react';
import { Card, Page, PageHeader, SectionHeader } from '../components/Card';
import { Button } from '../components/Button';
import { Money } from '../components/Money';
import { EmptyState } from '../components/EmptyState';
import { Field, Select } from '../components/Field';
import { api, ApiError } from '../lib/api';
import { money } from '../lib/format';
import type { Account, Summary } from '../lib/types';
import { ConciliarHistorial } from './ConciliarHistorial';
import { EditarCuenta, NuevaCuenta } from './CuentaModales';
import { reconciliationStatus } from './ResumenBandeja';

interface Props {
  summary: Summary;
  onChanged: () => void;
  onReconcile: (accountId: string) => void;
  notify: { success: (text: string) => void; error: (text: string) => void };
}

export function Cuentas({ summary, onChanged, onReconcile, notify }: Props) {
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Account | null>(null);
  const { accounts, preferences, last_reconciled: closed } = summary;

  async function savePreferences(patch: Partial<typeof preferences>) {
    try {
      await api.savePreferences({ ...preferences, ...patch });
      notify.success('Preferencia guardada.');
      onChanged();
    } catch (caught) {
      notify.error(caught instanceof ApiError ? caught.message : 'No se pudo guardar.');
    }
  }

  return (
    <Page>
      <PageHeader
        title="Cuentas"
        hint="Dónde tienes tu dinero y cuánto puedes gastar."
        action={
          <Button variant="primary" icon={<Plus size={14} />} onClick={() => setCreating(true)}>
            Nueva cuenta
          </Button>
        }
      />

      <Card padded={false}>
        {accounts.length === 0 ? (
          <EmptyState
            title="Todavía no tienes cuentas"
            hint="Crea una cuenta para empezar a registrar movimientos."
            action={
              <Button variant="primary" onClick={() => setCreating(true)}>
                Crear cuenta
              </Button>
            }
          />
        ) : (
          <ul className="divide-y divide-line">
            {accounts.map((account) => (
              <li key={account.id} className="flex items-center gap-3 px-6 py-3.5">
                <span
                  className="grid place-items-center size-7 rounded-full shrink-0
                    bg-surface-hover text-text-subtle"
                >
                  {account.kind === 'credit' ? <CreditCard size={13} /> : <Wallet size={13} />}
                </span>

                <div className="min-w-0 flex-1">
                  <p className="text-body font-medium truncate">{account.name}</p>
                  <p className="text-label text-text-subtle">
                    {account.kind === 'credit'
                      ? account.credit_limit > 0
                        ? `Cupo total ${money(account.credit_limit)}`
                        : 'Tarjeta de crédito · sin cupo definido'
                      : 'Cuenta de saldo'}
                    {' · '}
                    {reconciliationStatus(closed[account.id]).text}
                  </p>
                </div>

                <Button
                  size="sm"
                  icon={<Scale size={12} />}
                  onClick={() => onReconcile(account.id)}
                  aria-label={`Conciliar ${account.name}`}
                >
                  Conciliar
                </Button>

                <div className="text-right shrink-0 mr-1">
                  <Money amount={account.balance} className="block text-body font-medium" />
                  <p className="text-label text-text-subtle mt-0.5">
                    {account.kind === 'credit' ? 'gastado' : 'disponible'}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => setEditing(account)}
                  aria-label={`Opciones de ${account.name}`}
                  className="grid place-items-center size-7 rounded-[6px] text-text-subtle
                    hover:text-text hover:bg-surface-hover transition-colors shrink-0"
                >
                  <MoreHorizontal size={15} />
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {accounts.length > 0 && <ConciliarHistorial />}

      {accounts.length > 0 && (
        <Card>
          <SectionHeader
            title="Cuentas por defecto"
            hint="Las que aparecen preseleccionadas al registrar."
          />
          <div className="grid gap-4 sm:grid-cols-2 mt-4">
            <Field label="Para gastos" htmlFor="default-expense">
              <Select
                id="default-expense"
                value={preferences.default_expense_account}
                onChange={(event) =>
                  savePreferences({ default_expense_account: event.target.value })
                }
              >
                <option value="">Sin preferencia</option>
                {accounts.map((account) => (
                  <option key={account.id} value={account.id}>
                    {account.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Para ingresos" htmlFor="default-income">
              <Select
                id="default-income"
                value={preferences.default_income_account}
                onChange={(event) =>
                  savePreferences({ default_income_account: event.target.value })
                }
              >
                <option value="">Sin preferencia</option>
                {accounts.map((account) => (
                  <option key={account.id} value={account.id}>
                    {account.name}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
        </Card>
      )}

      {creating && (
        <NuevaCuenta
          onClose={() => setCreating(false)}
          onDone={() => {
            setCreating(false);
            onChanged();
          }}
          notify={notify}
        />
      )}

      {editing && (
        <EditarCuenta
          account={editing}
          onClose={() => setEditing(null)}
          onDone={() => {
            setEditing(null);
            onChanged();
          }}
          notify={notify}
        />
      )}
    </Page>
  );
}
