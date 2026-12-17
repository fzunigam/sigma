import { useEffect, useState } from 'react';
import { ArrowLeft, Check } from 'lucide-react';
import { Button } from '../components/Button';
import { Card, Page, PageHeader } from '../components/Card';
import { Checkbox, AmountInput, DateInput, Field, Input } from '../components/Field';
import { Money } from '../components/Money';
import { api, ApiError } from '../lib/api';
import { money, shortDate, todayIso } from '../lib/format';
import { useReconciliationPreview } from '../lib/queries';
import type { Account, Activity, Category } from '../lib/types';
import { ConciliarHistorial } from './ConciliarHistorial';
import { PorRevisar } from './ConciliarPorRevisar';
import { reconciliationStatus } from './ResumenBandeja';

interface Props {
  account: Account;
  categories: Category[];
  onBack: () => void;
  onEdit: (item: Activity) => void;
  onChanged: () => void;
  notify: { success: (text: string) => void; error: (text: string) => void };
}

/**
 * Closing an account at month end, step by step: see what Sigma calculates,
 * type what the bank says, watch the difference live, confirm what is still
 * waiting, and close. A card is compared by what it owes — the used credit
 * line — because that is how Sigma keeps it.
 */
export function Conciliar({ account, categories, onBack, onEdit, onChanged, notify }: Props) {
  const isCard = account.kind === 'credit';
  const [date, setDate] = useState<string | undefined>(undefined);
  const [text, setText] = useState('');
  const [adjust, setAdjust] = useState(false);
  const [notes, setNotes] = useState('');
  const [prefilled, setPrefilled] = useState(false);
  const [closing, setClosing] = useState(false);
  const [error, setError] = useState('');

  const preview = useReconciliationPreview(account.id, date);
  const data = preview.data;
  const cutoff = data?.date ?? date ?? todayIso();

  // The last imported statement already says what the bank holds, and as of when.
  useEffect(() => {
    if (prefilled || !data) return;
    setPrefilled(true);
    const statement = data.statement;
    if (statement && !statement.used) {
      setText(String(statement.balance));
      if (statement.date && statement.date <= todayIso()) setDate(statement.date);
    }
  }, [data, prefilled]);

  const statement = text === '' ? null : Number(text);
  const difference = statement === null || !data ? null : statement - data.calculated_balance;
  const balanced = difference === 0;
  const status = reconciliationStatus(data?.last_reconciliation?.date);

  async function close() {
    if (statement === null) return;
    setClosing(true);
    setError('');
    try {
      const result = await api.reconcile({
        account_id: account.id,
        statement_balance: statement,
        date: cutoff,
        adjust: adjust && difference !== 0,
        notes,
      });
      notify.success(
        result.difference === 0
          ? `${account.name}: conciliada, el saldo cuadra.`
          : result.adjusted
            ? `${account.name}: conciliada con un ajuste de ${money(Math.abs(result.difference ?? 0))}.`
            : `${account.name}: conciliada con una diferencia de ${money(Math.abs(result.difference ?? 0))}.`,
      );
      onChanged();
      onBack();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'No se pudo cerrar la conciliación.');
    } finally {
      setClosing(false);
    }
  }

  return (
    <div className="@container">
      <Page>
        <PageHeader
          title={`Conciliar ${account.name}`}
          hint={
            isCard
              ? 'Compara lo que Sigma cree que debes con el cupo utilizado que dice tu banco.'
              : 'Compara el saldo de Sigma con el que dice tu banco.'
          }
          action={
            <Button variant="ghost" icon={<ArrowLeft size={14} />} onClick={onBack}>
              Volver
            </Button>
          }
        />

        <div className="grid gap-4 @3xl:grid-cols-[minmax(0,1fr)_300px] items-start">
          <div className="space-y-4 min-w-0">
            <Card>
              <div className="grid gap-5 @xl:grid-cols-3">
                <div>
                  <p className="eyebrow">{isCard ? 'Deuda en Sigma' : 'Saldo en Sigma'}</p>
                  <Money
                    amount={data?.calculated_balance ?? account.balance}
                    figure
                    className="block text-[26px] leading-none font-display tracking-[-0.02em] mt-3"
                  />
                  <p className="text-label text-text-subtle mt-2">al {shortDate(cutoff)}</p>
                </div>

                <Field
                  label={isCard ? 'Cupo utilizado según el banco' : 'Saldo real del banco'}
                  htmlFor="statement-balance"
                  hint={
                    data?.statement && !data.statement.used && text === String(data.statement.balance)
                      ? `Leído de la cartola ${data.statement.filename}.`
                      : isCard
                        ? 'Lo que el banco dice que debes.'
                        : undefined
                  }
                >
                  <AmountInput
                    id="statement-balance"
                    data-autofocus
                    value={text}
                    onValueChange={setText}
                    placeholder="0"
                  />
                </Field>

                <div>
                  <p className="eyebrow">Diferencia</p>
                  {difference === null ? (
                    <p className="text-body text-text-subtle mt-3">—</p>
                  ) : (
                    <Money
                      amount={difference}
                      signed={difference !== 0}
                      figure
                      className="block text-[26px] leading-none font-display tracking-[-0.02em] mt-3"
                    />
                  )}
                  <p
                    className={`text-label mt-2 flex items-center gap-1.5 ${
                      balanced ? 'text-accent' : 'text-text-subtle'
                    }`}
                  >
                    {balanced ? (
                      <>
                        <Check size={12} /> Cuadra
                      </>
                    ) : difference === null ? (
                      'Escribe el saldo del banco.'
                    ) : (
                      <>
                        <span className="size-1.5 rounded-full bg-caution" aria-hidden />
                        {difference > 0
                          ? isCard
                            ? 'El banco dice que debes más'
                            : 'El banco tiene más que Sigma'
                          : isCard
                            ? 'El banco dice que debes menos'
                            : 'El banco tiene menos que Sigma'}
                      </>
                    )}
                  </p>
                </div>
              </div>

              <div className="mt-5 pt-5 border-t border-line grid gap-4 @xl:grid-cols-[200px_minmax(0,1fr)]">
                <Field label="Fecha de corte" htmlFor="cutoff" hint="El saldo se calcula a esta fecha.">
                  <DateInput
                    id="cutoff"
                    value={cutoff}
                    max={todayIso()}
                    onChange={(event) => event.target.value && setDate(event.target.value)}
                  />
                </Field>
                <Field label="Nota (opcional)" htmlFor="notes">
                  <Input
                    id="notes"
                    value={notes}
                    maxLength={200}
                    placeholder="Ej.: cartola de noviembre"
                    onChange={(event) => setNotes(event.target.value)}
                  />
                </Field>
              </div>
            </Card>

            {difference !== null && difference !== 0 && (
              <Card>
                <Checkbox
                  id="adjust"
                  checked={adjust}
                  onChange={setAdjust}
                  label={`Registrar un ajuste de ${money(Math.abs(difference))}`}
                  hint="Sigma agrega un movimiento «Ajuste de conciliación» para que el saldo coincida con el banco. Si prefieres buscar el movimiento que falta, déjalo sin marcar: la diferencia queda anotada igual."
                />
              </Card>
            )}

            <PorRevisar
              accountId={account.id}
              cutoff={cutoff}
              categories={categories}
              onEdit={onEdit}
              onError={notify.error}
            />
          </div>

          <aside className="space-y-4 min-w-0">
            <Card>
              <p className="eyebrow">Esta cuenta</p>
              <p className={`text-body font-medium mt-2 ${status.done ? '' : 'text-caution'}`}>
                {data?.last_reconciliation
                  ? `Última conciliación: ${shortDate(data.last_reconciliation.date)}`
                  : 'Nunca conciliada'}
              </p>
              <p className="text-label text-text-subtle mt-1">{status.text}</p>

              {data && (
                <p className="text-xs text-text-muted mt-4 leading-relaxed">
                  Al cerrar se sellan <strong className="font-medium text-text">{data.unreconciled_count}</strong>{' '}
                  {data.unreconciled_count === 1 ? 'movimiento' : 'movimientos'} hasta el{' '}
                  {shortDate(cutoff)}
                  {data.to_review_count > 0 &&
                    `; los ${data.to_review_count} que siguen por revisar quedan confirmados`}
                  .
                </p>
              )}

              <Button
                variant="primary"
                full
                className="mt-5"
                disabled={statement === null || !data}
                loading={closing}
                icon={<Check size={14} />}
                onClick={close}
              >
                Cerrar conciliación
              </Button>
              {error && (
                <p role="alert" className="text-xs text-negative mt-3">
                  {error}
                </p>
              )}
            </Card>

            <ConciliarHistorial accountId={account.id} limit={5} title="Cierres de esta cuenta" />
          </aside>
        </div>
      </Page>
    </div>
  );
}
