import { useRef, useState, type FormEvent } from 'react';
import { AmountInput, DateInput, Field, Input } from '../components/Field';
import { ApiError } from '../lib/api';
import { todayIso } from '../lib/format';
import type { Debt, DebtInput } from '../lib/types';

/** The state of a debt being written down or corrected; the button lives with the caller. */
export function useDebtForm(save: (input: DebtInput) => Promise<void>, debt?: Debt) {
  const [person, setPerson] = useState(debt?.person ?? '');
  const [amount, setAmount] = useState(debt ? String(debt.amount) : '');
  const [note, setNote] = useState(debt?.note ?? '');
  const [date, setDate] = useState(debt?.date ?? todayIso());
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const personRef = useRef<HTMLInputElement>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (saving) return;
    if (!person.trim()) return setError('Escribe quién te debe.');
    if (!Number(amount)) return setError('Escribe cuánto te debe.');
    setError('');
    setSaving(true);
    try {
      await save({ person, amount: Number(amount), note, date: date || todayIso() });
      if (!debt) {
        // Ready for the next one.
        setPerson('');
        setAmount('');
        setNote('');
        setDate(todayIso());
        personRef.current?.focus();
      }
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'No se pudo guardar.');
    } finally {
      setSaving(false);
    }
  }

  return {
    submit,
    saving,
    error,
    setError,
    personRef,
    person,
    setPerson,
    amount,
    setAmount,
    note,
    setNote,
    date,
    setDate,
  };
}

export function DebtFields({ id, form }: { id: string; form: ReturnType<typeof useDebtForm> }) {
  return (
    <>
      <Field label="Quién" htmlFor={`${id}-persona`}>
        <Input
          id={`${id}-persona`}
          ref={form.personRef}
          value={form.person}
          maxLength={80}
          autoComplete="off"
          placeholder="Nombre"
          onChange={(event) => form.setPerson(event.target.value)}
        />
      </Field>
      <Field label="Cuánto" htmlFor={`${id}-monto`}>
        <AmountInput
          id={`${id}-monto`}
          value={form.amount}
          placeholder="0"
          onValueChange={form.setAmount}
        />
      </Field>
      <Field label="Por qué" htmlFor={`${id}-nota`} hint="Opcional.">
        <Input
          id={`${id}-nota`}
          value={form.note}
          maxLength={200}
          autoComplete="off"
          placeholder="Entradas del concierto"
          onChange={(event) => form.setNote(event.target.value)}
        />
      </Field>
      <Field label="Desde" htmlFor={`${id}-fecha`}>
        <DateInput
          id={`${id}-fecha`}
          value={form.date}
          onChange={(event) => form.setDate(event.target.value)}
        />
      </Field>
      {form.error && (
        <p role="alert" className="text-xs text-caution">
          {form.error}
        </p>
      )}
    </>
  );
}
