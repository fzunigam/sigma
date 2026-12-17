import { Link2, Repeat } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { api, ApiError } from '../lib/api';
import { invalidateMoney, keys } from '../lib/queries';
import type { Activity } from '../lib/types';
import type { Notify } from './CuentaModales';

interface Props {
  item: Activity;
  notify: Notify;
  onError: (text: string) => void;
}

/**
 * Two things worth doing from a row that are not editing it: splitting a
 * transfer that was linked from two statements, and telling Sigma that an
 * expense repeats every month.
 */
export function InspectorExtras({ item, notify, onError }: Props) {
  const client = useQueryClient();

  async function split() {
    try {
      await api.unlinkTransfer(item.id);
      invalidateMoney(client);
      notify.success('Separado en el cargo y el abono, otra vez por revisar.');
    } catch (caught) {
      onError(caught instanceof ApiError ? caught.message : 'No se pudo separar.');
    }
  }

  async function markRecurring() {
    try {
      const { key } = await api.markRecurring({ status: 'confirmed', description: item.description });
      void client.invalidateQueries({ queryKey: keys.recurring });
      notify.success('Quedó en Recurrentes.', {
        label: 'Deshacer',
        run: () => {
          void api.clearRecurringMark(key).then(() =>
            client.invalidateQueries({ queryKey: keys.recurring }),
          );
        },
      });
    } catch (caught) {
      onError(caught instanceof ApiError ? caught.message : 'No se pudo marcar.');
    }
  }

  const link = `inline-flex items-center gap-1.5 text-label text-text-subtle
    hover:text-accent transition-colors`;

  if (item.record === 'transfer' && item.linked) {
    return (
      <p className="text-label text-text-subtle leading-relaxed">
        Une el cargo y el abono de dos cartolas.{' '}
        <button type="button" onClick={split} className={`${link} underline underline-offset-2`}>
          <Link2 size={11} /> Separar
        </button>
      </p>
    );
  }

  if (item.record === 'movement' && item.kind === 'expense') {
    return (
      <button type="button" onClick={markRecurring} className={link}>
        <Repeat size={11} /> Se repite cada mes
      </button>
    );
  }
  return null;
}
