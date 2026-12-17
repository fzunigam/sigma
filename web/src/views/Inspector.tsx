import { useEffect, useRef, useState } from 'react';
import { Check, Minus, Plus, RotateCcw } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { Button } from '../components/Button';
import { CategorySelect } from '../components/CategorySelect';
import { AmountInput, DateInput, Field, Input, Segmented, Select } from '../components/Field';
import { Money } from '../components/Money';
import { InspectorRuleCard } from './InspectorRuleCard';
import { api, ApiError } from '../lib/api';
import { invalidateMoney } from '../lib/queries';
import { todayIso } from '../lib/format';
import type { Account, Activity, Category, MovementKind } from '../lib/types';

interface Props {
  item: Activity;
  accounts: Account[];
  categories: Category[];
  /** Confirm with nothing to save first: handled optimistically by the list. */
  onConfirmOnly: () => void;
  /** After confirming, move to the next row waiting for review. */
  onAdvance: () => void;
  onDeleted: () => void;
  onManageCategories: () => void;
}

interface Edits {
  kind?: MovementKind;
  amount?: string;
  description?: string;
  account?: string;
  target?: string;
  category?: string | null;
  date?: string;
  notes?: string;
}

const KIND_LABEL = { expense: 'Gasto', income: 'Ingreso', transfer: 'Traspaso' } as const;

/**
 * The detail half of the split view. Every field edits in place and is saved
 * the moment it loses focus (or, for choices, the moment you make one), so
 * there is no Save button to forget. "Confirmar" saves whatever is pending,
 * marks the row as reviewed and hands focus to the next one in the queue.
 */
export function Inspector({
  item,
  accounts,
  categories,
  onConfirmOnly,
  onAdvance,
  onDeleted,
  onManageCategories,
}: Props) {
  const client = useQueryClient();
  const isTransfer = item.record === 'transfer';
  const toReview = item.review_status === 'to_review';
  const reconciled = item.reconciliation_id !== null;

  const [edits, setEdits] = useState<Edits>({});
  const [error, setError] = useState('');
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const busy = useRef(false);

  // A different row starts from a clean slate.
  useEffect(() => {
    setEdits({});
    setError('');
    setConfirmingDelete(false);
  }, [item.id]);

  const base: Required<Edits> = {
    kind: item.kind === 'income' ? 'income' : 'expense',
    amount: String(item.amount),
    description: item.description,
    account: item.account_id,
    target: item.to_account_id ?? '',
    category: item.category_id,
    date: item.date,
    notes: item.notes,
  };
  const get = <K extends keyof Edits>(key: K): Required<Edits>[K] =>
    (key in edits ? edits[key] : base[key]) as Required<Edits>[K];

  const sources = isTransfer ? accounts.filter((one) => one.kind !== 'credit') : accounts;

  /** Save what changed. `extra` carries a choice made this very moment. */
  async function commit(extra: Edits = {}, confirm = false): Promise<boolean> {
    const merged = { ...edits, ...extra };
    if (Object.keys(merged).length === 0 && !confirm) return true;
    if (busy.current) return false;

    const amount = Number(merged.amount ?? item.amount);
    const description = (merged.description ?? item.description).trim();
    if (!amount) return fail('Escribe un monto.');
    if (!isTransfer && !description) return fail('Escribe una descripción.');
    const from = merged.account ?? item.account_id;
    const to = merged.target ?? item.to_account_id ?? '';
    if (isTransfer && (!to || from === to)) return fail('Elige dos cuentas distintas.');

    busy.current = true;
    try {
      const common = {
        ...(merged.amount !== undefined && { amount }),
        ...(merged.description !== undefined && { description }),
        ...(merged.date !== undefined && { date: merged.date }),
        ...(merged.notes !== undefined && { notes: merged.notes }),
        ...(confirm && { review_status: 'confirmed' as const }),
      };
      if (isTransfer) {
        await api.updateTransfer(item.id, {
          ...common,
          ...(merged.account !== undefined && { from_account: merged.account }),
          ...(merged.target !== undefined && { to_account: merged.target }),
        });
      } else {
        await api.updateMovement(item.id, {
          ...common,
          ...(merged.kind !== undefined && { kind: merged.kind }),
          ...(merged.account !== undefined && { account_id: merged.account }),
          ...('category' in merged && { category_id: merged.category ?? null }),
        });
      }
      setError('');
      setEdits({});
      invalidateMoney(client);
      return true;
    } catch (caught) {
      // Show the server's own explanation, and put the fields back as they were.
      setEdits({});
      return fail(caught instanceof ApiError ? caught.message : 'No se pudo guardar.');
    } finally {
      busy.current = false;
    }
  }

  function fail(message: string): false {
    setError(message);
    return false;
  }

  function choose(patch: Edits) {
    setEdits((current) => ({ ...current, ...patch }));
    void commit(patch);
  }

  async function confirm() {
    if (!toReview || busy.current) return;
    const dirty = Object.keys(edits).length > 0;
    if (dirty) {
      if (!(await commit({}, true))) return;
    } else {
      onConfirmOnly();
    }
    onAdvance();
  }

  async function reopen() {
    try {
      if (isTransfer) await api.setTransferReview(item.id, 'to_review');
      else await api.setMovementReview(item.id, 'to_review');
      invalidateMoney(client);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'No se pudo cambiar.');
    }
  }

  async function remove() {
    try {
      if (isTransfer) await api.deleteTransfer(item.id);
      else await api.deleteMovement(item.id);
      invalidateMoney(client);
      onDeleted();
    } catch (caught) {
      setConfirmingDelete(false);
      setError(caught instanceof ApiError ? caught.message : 'No se pudo eliminar.');
    }
  }

  // Enter confirms, from anywhere that is not a control with its own Enter.
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Enter' || event.metaKey || event.ctrlKey || event.shiftKey) return;
      const target = event.target as HTMLElement;
      if (target.closest('textarea, select, button, a, [role="dialog"]')) return;
      if (document.querySelector('[role="dialog"]')) return;
      event.preventDefault();
      void confirm();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  const signed = item.kind === 'expense' ? -item.amount : item.amount;
  const id = (name: string) => `insp-${name}`;
  const save = () => void commit();

  return (
    <aside
      aria-label="Detalle del movimiento"
      className="flex flex-col min-h-0 bg-surface-raised border border-line
        rounded-[var(--radius-panel)] shadow-[var(--shadow-panel)] overflow-hidden"
    >
      <header className="px-5 pt-5 pb-4 border-b border-line">
        <div className="flex items-center justify-between">
          <p className="eyebrow">{KIND_LABEL[item.kind]}</p>
          {toReview ? (
            <span className="flex items-center gap-1.5 text-label text-caution">
              <span className="size-1.5 rounded-full bg-caution" /> Por revisar
            </span>
          ) : (
            <span className="flex items-center gap-1 text-label text-text-subtle">
              <Check size={11} /> Confirmado
            </span>
          )}
        </div>
        <Money
          amount={signed}
          tone={isTransfer ? 'neutral' : 'auto'}
          signed={!isTransfer}
          figure
          className="block text-[26px] font-display tracking-[-0.02em] mt-2"
        />
        {item.raw_description && item.raw_description !== item.description && (
          <p className="text-label text-text-subtle mt-2 truncate" title={item.raw_description}>
            Texto original: <span data-selectable>{item.raw_description}</span>
          </p>
        )}
      </header>

      <div className="flex-1 min-h-0 overflow-y-auto px-5 py-4 space-y-4">
        {!isTransfer && (
          <InspectorRuleCard
            item={item}
            categoryId={get('category')}
            categoryName={
              categories.find((c) => c.id === get('category'))?.name ?? item.category_name
            }
            description={get('description')}
          />
        )}

        {!isTransfer && (
          <Segmented
            ariaLabel="Tipo de movimiento"
            value={get('kind')}
            onChange={(kind) => choose({ kind })}
            options={[
              { value: 'expense', label: 'Gasto', icon: <Minus size={12} /> },
              { value: 'income', label: 'Ingreso', icon: <Plus size={12} /> },
            ]}
          />
        )}

        <Field label="Descripción" htmlFor={id('descripcion')} hint={isTransfer ? 'Opcional.' : undefined}>
          <Input
            id={id('descripcion')}
            value={get('description')}
            onChange={(event) => setEdits({ ...edits, description: event.target.value })}
            onBlur={save}
            maxLength={200}
          />
        </Field>

        <Field label="Monto" htmlFor={id('monto')}>
          <AmountInput
            id={id('monto')}
            value={get('amount')}
            onValueChange={(amount) => setEdits({ ...edits, amount })}
            onBlur={save}
          />
        </Field>

        {!isTransfer && (
          <Field label="Categoría" htmlFor={id('categoria')}>
            <CategorySelect
              id={id('categoria')}
              value={get('category')}
              onChange={(category) => choose({ category })}
              categories={categories}
              kind={get('kind')}
              current={{ id: item.category_id, name: item.category_name }}
            />
            <button
              type="button"
              onClick={onManageCategories}
              className="text-label text-text-subtle hover:text-accent transition-colors"
            >
              Gestionar categorías
            </button>
          </Field>
        )}

        <Field label={isTransfer ? 'Desde' : 'Cuenta'} htmlFor={id('cuenta')}>
          <Select
            id={id('cuenta')}
            value={get('account')}
            onChange={(event) => choose({ account: event.target.value })}
          >
            {sources.map((one) => (
              <option key={one.id} value={one.id}>
                {one.name}
              </option>
            ))}
            {/* Keeps an archived account readable instead of silently switching it. */}
            {!sources.some((one) => one.id === get('account')) && (
              <option value={get('account')}>{item.account_name}</option>
            )}
          </Select>
        </Field>

        {isTransfer && (
          <Field label="Hacia" htmlFor={id('destino')}>
            <Select
              id={id('destino')}
              value={get('target')}
              onChange={(event) => choose({ target: event.target.value })}
            >
              {accounts
                .filter((one) => one.id !== get('account'))
                .map((one) => (
                  <option key={one.id} value={one.id}>
                    {one.name}
                  </option>
                ))}
              {!accounts.some((one) => one.id === get('target')) && (
                <option value={get('target')}>{item.to_account_name}</option>
              )}
            </Select>
          </Field>
        )}

        <Field label="Fecha" htmlFor={id('fecha')}>
          <DateInput
            id={id('fecha')}
            value={get('date')}
            max={todayIso()}
            onChange={(event) => setEdits({ ...edits, date: event.target.value })}
            onBlur={save}
          />
        </Field>

        <Field label="Notas" htmlFor={id('notas')} hint="Opcional.">
          <textarea
            id={id('notas')}
            value={get('notes')}
            rows={3}
            maxLength={1000}
            onChange={(event) => setEdits({ ...edits, notes: event.target.value })}
            onBlur={save}
            className="w-full px-3 py-2 bg-field border border-field-line resize-none
              rounded-[var(--radius-control)] text-sm text-text placeholder:text-text-subtle
              hover:border-line-strong focus:border-accent focus:outline-none
              focus:ring-3 focus:ring-accent-soft"
          />
        </Field>

        {reconciled && (
          <p className="text-label text-text-subtle">Ya fue conciliado, así que no vuelve a revisión.</p>
        )}
        {error && <p className="text-xs text-negative">{error}</p>}
      </div>

      <footer className="flex items-center gap-2 p-4 border-t border-line">
        {confirmingDelete ? (
          <>
            <p className="flex-1 text-xs text-text-muted">Se descuenta de los saldos.</p>
            <Button size="sm" onClick={() => setConfirmingDelete(false)}>
              No
            </Button>
            <Button size="sm" variant="danger" onClick={remove}>
              Eliminar
            </Button>
          </>
        ) : (
          <>
            <Button variant="ghost" onClick={() => setConfirmingDelete(true)}>
              Eliminar
            </Button>
            {toReview ? (
              <Button variant="primary" className="flex-1" icon={<Check size={14} />} onClick={confirm}>
                Confirmar (↵)
              </Button>
            ) : (
              <Button
                className="flex-1"
                icon={<RotateCcw size={13} />}
                disabled={reconciled}
                onClick={reopen}
              >
                Volver a revisar
              </Button>
            )}
          </>
        )}
      </footer>
    </aside>
  );
}
