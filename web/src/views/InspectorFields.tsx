import { Minus, Plus } from 'lucide-react';
import { CategorySelect } from '../components/CategorySelect';
import { AmountInput, DateInput, Field, Input, Segmented, Select } from '../components/Field';
import { todayIso } from '../lib/format';
import type { Account, Activity, Category, MovementKind } from '../lib/types';

/** What the person has typed or chosen and not yet saved. */
export interface Edits {
  kind?: MovementKind;
  amount?: string;
  description?: string;
  account?: string;
  target?: string;
  category?: string | null;
  date?: string;
  notes?: string;
}

interface Props {
  item: Activity;
  accounts: Account[];
  categories: Category[];
  /** The value of a field: what is being edited, or what the row has. */
  get: <K extends keyof Edits>(key: K) => Required<Edits>[K];
  /** Keep typing: remember the change, save later (on blur). */
  type: (patch: Edits) => void;
  /** Make a choice: remember it and save at once. */
  choose: (patch: Edits) => void;
  save: () => void;
  onManageCategories: () => void;
}

const fieldId = (name: string) => `insp-${name}`;

/** Every editable field of a movement or a transfer; each saves when it loses focus. */
export function InspectorFields({
  item,
  accounts,
  categories,
  get,
  type,
  choose,
  save,
  onManageCategories,
}: Props) {
  const isTransfer = item.record === 'transfer';
  const sources = isTransfer ? accounts.filter((one) => one.kind !== 'credit') : accounts;

  return (
    <>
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

      <Field
        label="Descripción"
        htmlFor={fieldId('descripcion')}
        hint={isTransfer ? 'Opcional.' : undefined}
      >
        <Input
          id={fieldId('descripcion')}
          value={get('description')}
          onChange={(event) => type({ description: event.target.value })}
          onBlur={save}
          maxLength={200}
        />
      </Field>

      <Field label="Monto" htmlFor={fieldId('monto')}>
        <AmountInput
          id={fieldId('monto')}
          value={get('amount')}
          onValueChange={(amount) => type({ amount })}
          onBlur={save}
        />
      </Field>

      {!isTransfer && (
        <Field label="Categoría" htmlFor={fieldId('categoria')}>
          <CategorySelect
            id={fieldId('categoria')}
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

      <Field label={isTransfer ? 'Desde' : 'Cuenta'} htmlFor={fieldId('cuenta')}>
        <Select
          id={fieldId('cuenta')}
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
        <Field label="Hacia" htmlFor={fieldId('destino')}>
          <Select
            id={fieldId('destino')}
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

      <Field label="Fecha" htmlFor={fieldId('fecha')}>
        <DateInput
          id={fieldId('fecha')}
          value={get('date')}
          max={todayIso()}
          onChange={(event) => type({ date: event.target.value })}
          onBlur={save}
        />
      </Field>

      <Field label="Notas" htmlFor={fieldId('notas')} hint="Opcional.">
        <textarea
          id={fieldId('notas')}
          value={get('notes')}
          rows={3}
          maxLength={1000}
          onChange={(event) => type({ notes: event.target.value })}
          onBlur={save}
          className="w-full px-3 py-2 bg-field border border-field-line resize-none
            rounded-[var(--radius-control)] text-sm text-text placeholder:text-text-subtle
            hover:border-line-strong focus:border-accent focus:outline-none
            focus:ring-3 focus:ring-accent-soft"
        />
      </Field>
    </>
  );
}
