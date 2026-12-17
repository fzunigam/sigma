import { useState } from 'react';
import { ArrowRight, Link2 } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { Button } from '../components/Button';
import { Money } from '../components/Money';
import { api, ApiError } from '../lib/api';
import { shortDate } from '../lib/format';
import { invalidateMoney, useTransferSuggestions } from '../lib/queries';
import type { TransferSuggestion } from '../lib/types';
import type { Notify } from './CuentaModales';

/** Movements that look like one payment recorded in two accounts. */
export function MovimientosVincular({ notify }: { notify: Notify }) {
  const client = useQueryClient();
  const suggestions = useTransferSuggestions().data ?? [];
  // "Ahora no" lasts until the app is closed; settling either half makes it vanish for good.
  const [skipped, setSkipped] = useState<Set<string>>(new Set());
  const [expanded, setExpanded] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);

  const pending = suggestions.filter((one) => !skipped.has(one.id));
  if (pending.length === 0) return null;
  const shown = expanded ? pending : pending.slice(0, 1);

  async function link(suggestion: TransferSuggestion) {
    setBusy(suggestion.id);
    try {
      const made = await api.linkTransfer(
        suggestion.type === 'pair'
          ? { expense_id: suggestion.expense.id, income_id: suggestion.income.id }
          : { transfer_id: suggestion.transfer_id, movement_id: suggestion.movement.id },
      );
      invalidateMoney(client);
      notify.success(`Vinculado: ${suggestion.from_account} → ${suggestion.to_account}.`, {
        label: 'Deshacer',
        run: () => {
          void api.unlinkTransfer(made.id).then(() => invalidateMoney(client));
        },
      });
    } catch (caught) {
      notify.error(caught instanceof ApiError ? caught.message : 'No se pudo vincular.');
    } finally {
      setBusy(null);
    }
  }

  return (
    <section
      aria-label="Posibles traspasos entre tus cuentas"
      className="shrink-0 rounded-[var(--radius-control)] border border-line bg-surface
        divide-y divide-line animate-rise"
    >
      {shown.map((one) => (
        <div key={one.id} className="flex items-center gap-3 px-4 py-2.5">
          <Link2 size={14} className="text-accent shrink-0" aria-hidden />
          <div className="flex-1 min-w-0">
            <p className="text-body font-medium truncate">
              {one.confidence === 'high' ? 'Parece un traspaso' : 'Podría ser un traspaso'}
              <span className="font-normal text-text-muted">
                {' · '}
                {one.from_account} <ArrowRight size={11} className="inline -mt-0.5" />{' '}
                {one.to_account}
              </span>
            </p>
            <p className="text-label text-text-subtle truncate">
              {one.type === 'pair'
                ? `Cargo «${one.expense.description}» y abono «${one.income.description}»`
                : `«${one.movement.description}» repite un traspaso que ya está registrado`}
              {' · '}
              {shortDate(one.date)}
            </p>
          </div>
          <Money amount={one.amount} className="text-body shrink-0" />
          <Button
            size="sm"
            variant="primary"
            loading={busy === one.id}
            onClick={() => void link(one)}
          >
            Vincular como 1 traspaso ({one.from_account} → {one.to_account})
          </Button>
          <button
            type="button"
            onClick={() => setSkipped((current) => new Set(current).add(one.id))}
            className="text-label text-text-subtle hover:text-text transition-colors shrink-0"
          >
            Ahora no
          </button>
        </div>
      ))}
      {pending.length > 1 && (
        <button
          type="button"
          onClick={() => setExpanded((open) => !open)}
          className="w-full px-4 py-1.5 text-label text-text-subtle hover:text-text
            hover:bg-surface-hover transition-colors text-left"
        >
          {expanded ? 'Mostrar menos' : `Ver los otros ${pending.length - 1}`}
        </button>
      )}
    </section>
  );
}
