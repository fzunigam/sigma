import { useEffect, useRef, useState, type FormEvent } from 'react';
import { AlertCircle, ArrowRight, Minus, Plus } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { Button } from '../components/Button';
import { Modal } from '../components/Modal';
import { CategorySelect } from '../components/CategorySelect';
import { AmountInput, Checkbox, DateInput, Field, Input, Segmented, Select } from '../components/Field';
import { api, ApiError } from '../lib/api';
import { invalidateMoney } from '../lib/queries';
import { todayIso } from '../lib/format';
import type { Account, Category, Preferences } from '../lib/types';

type Kind = 'expense' | 'income' | 'transfer';

const PLACEHOLDER: Record<Kind, string> = {
  expense: 'Supermercado',
  income: 'Sueldo',
  transfer: 'Pago tarjeta',
};

interface Props {
  accounts: Account[];
  categories: Category[];
  preferences: Preferences;
  initialKind?: Kind;
  onClose: () => void;
  onDone: (message: string) => void;
}

/**
 * ⌘N from anywhere. Amount and description are all it takes; account, date and
 * the rest start at sensible values so a quick entry is three keystrokes and a
 * return. What you add here is confirmed — you typed it yourself, so there is
 * nothing left to review.
 */
export function QuickAdd({
  accounts,
  categories,
  preferences,
  initialKind = 'expense',
  onClose,
  onDone,
}: Props) {
  const client = useQueryClient();
  const [kind, setKind] = useState<Kind>(initialKind);
  const [amount, setAmount] = useState('');
  const [description, setDescription] = useState('');
  const [account, setAccount] = useState('');
  const [target, setTarget] = useState('');
  const [category, setCategory] = useState<string | null>(null);
  const [date, setDate] = useState(todayIso());
  const [notes, setNotes] = useState('');
  const [toClaim, setToClaim] = useState(false);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const amountField = useRef<HTMLInputElement>(null);

  // Money can only leave an account that holds it, never a card.
  const sources = kind === 'transfer' ? accounts.filter((item) => item.kind !== 'credit') : accounts;

  useEffect(() => {
    const preferred =
      kind === 'expense'
        ? preferences.default_expense_account
        : kind === 'income'
          ? preferences.default_income_account
          : '';
    setAccount(sources.some((item) => item.id === preferred) ? preferred : (sources[0]?.id ?? ''));
    setCategory(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError('');
    const value = Number(amount);
    if (!value) return setError('Escribe un monto.');
    if (kind !== 'transfer' && !description.trim()) return setError('Escribe una descripción.');
    if (kind === 'transfer' && (!account || !target || account === target)) {
      return setError('Elige dos cuentas distintas.');
    }

    setSaving(true);
    try {
      if (kind === 'transfer') {
        await api.createTransfer({
          from_account: account,
          to_account: target,
          amount: value,
          description: description.trim(),
          notes,
          date: date || null,
        });
      } else {
        await api.createMovement({
          kind,
          amount: value,
          description: description.trim(),
          account_id: account || null,
          category_id: category,
          notes,
          date: date || null,
          review_status: 'confirmed',
          to_claim: toClaim,
        });
      }
      invalidateMoney(client);
      onDone(
        kind === 'expense'
          ? 'Gasto registrado.'
          : kind === 'income'
            ? 'Ingreso registrado.'
            : 'Traspaso registrado.',
      );
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'No se pudo guardar.');
      setSaving(false);
    }
  }

  const noAccounts = accounts.length === 0;

  return (
    <Modal
      title="Nuevo movimiento"
      onClose={onClose}
      width="md"
      footer={
        <>
          <Button onClick={onClose}>Cancelar</Button>
          <Button variant="primary" loading={saving} disabled={noAccounts} onClick={submit}>
            {noAccounts ? 'Crea una cuenta primero' : 'Registrar'}
          </Button>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4">
        <Segmented
          ariaLabel="Tipo de movimiento"
          value={kind}
          onChange={(next) => {
            setKind(next);
            setError('');
          }}
          options={[
            { value: 'expense', label: 'Gasto', icon: <Minus size={12} /> },
            { value: 'income', label: 'Ingreso', icon: <Plus size={12} /> },
            { value: 'transfer', label: 'Traspaso', icon: <ArrowRight size={12} /> },
          ]}
        />

        <div className="grid grid-cols-2 gap-4">
          <Field label="Monto" htmlFor="qa-monto">
            <AmountInput
              id="qa-monto"
              ref={amountField}
              data-autofocus
              value={amount}
              onValueChange={setAmount}
              placeholder="0"
              disabled={noAccounts}
            />
          </Field>
          <Field label="Fecha" htmlFor="qa-fecha">
            <DateInput
              id="qa-fecha"
              value={date}
              onChange={(event) => setDate(event.target.value)}
              max={todayIso()}
              disabled={noAccounts}
            />
          </Field>
        </div>

        <Field
          label="Descripción"
          htmlFor="qa-descripcion"
          hint={kind === 'transfer' ? 'Opcional.' : undefined}
        >
          <Input
            id="qa-descripcion"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder={PLACEHOLDER[kind]}
            maxLength={200}
            disabled={noAccounts}
          />
        </Field>

        <div className="grid grid-cols-2 gap-4">
          <Field label={kind === 'transfer' ? 'Desde' : 'Cuenta'} htmlFor="qa-cuenta">
            <Select
              id="qa-cuenta"
              value={account}
              onChange={(event) => setAccount(event.target.value)}
              disabled={noAccounts}
            >
              {sources.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </Select>
          </Field>

          {kind === 'transfer' ? (
            <Field label="Hacia" htmlFor="qa-destino">
              <Select
                id="qa-destino"
                value={target}
                onChange={(event) => setTarget(event.target.value)}
              >
                <option value="">Elige una cuenta</option>
                {accounts
                  .filter((item) => item.id !== account)
                  .map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
              </Select>
            </Field>
          ) : (
            <Field label="Categoría" htmlFor="qa-categoria" hint="Opcional.">
              <CategorySelect
                id="qa-categoria"
                value={category}
                onChange={setCategory}
                categories={categories}
                kind={kind}
                disabled={noAccounts}
              />
            </Field>
          )}
        </div>

        <Field label="Notas" htmlFor="qa-notas" hint="Opcional.">
          <Input
            id="qa-notas"
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
            maxLength={1000}
            disabled={noAccounts}
          />
        </Field>

        {kind !== 'transfer' && (
          <Checkbox
            id="qa-rendir"
            label="Por rendir"
            hint="Queda en Rendiciones para pedir que te lo devuelvan."
            checked={toClaim}
            onChange={setToClaim}
          />
        )}

        {error && (
          <p className="flex items-start gap-2 text-xs text-negative">
            <AlertCircle size={13} className="mt-0.5 shrink-0" />
            {error}
          </p>
        )}
        {/* A real submit button, so Enter inside any field registers. */}
        <button type="submit" className="sr-only" tabIndex={-1}>
          Registrar
        </button>
      </form>
    </Modal>
  );
}
