import { useEffect, useState } from 'react';
import { Check } from 'lucide-react';
import { ActivityRow } from '../components/ActivityRow';
import { Button } from '../components/Button';
import { Card, SectionHeader } from '../components/Card';
import { EmptyState } from '../components/EmptyState';
import { useBulkChange } from '../lib/bulkChange';
import { useActivity } from '../lib/queries';
import type { Activity, Category } from '../lib/types';

interface Props {
  accountId: string;
  /** Only what the close would cover: up to the cut-off day. */
  cutoff: string;
  categories: Category[];
  onEdit: (item: Activity) => void;
  onError: (text: string) => void;
}

/**
 * The rows of this account still waiting for a look, to be confirmed one by
 * one before closing. `↵` confirms the open row and moves to the next, the same
 * rhythm as Movimientos; closing confirms whatever is left anyway.
 */
export function PorRevisar({ accountId, cutoff, categories, onEdit, onError }: Props) {
  const activity = useActivity({
    account_id: accountId,
    review_status: 'to_review',
    date_to: cutoff,
  });
  const bulk = useBulkChange(categories, onError);
  const items = activity.data ?? [];
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const selected = items.find((item) => item.id === selectedId) ?? items[0] ?? null;

  function confirm(item: Activity) {
    const at = items.findIndex((row) => row.id === item.id);
    const next = items[at + 1] ?? items[at - 1];
    setSelectedId(next?.id ?? null);
    bulk.mutate({ ids: [item.id], review_status: 'confirmed' });
  }

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey || !selected) return;
      const target = event.target as HTMLElement;
      if (target.closest('input, textarea, select, button, [contenteditable]')) return;
      if (document.querySelector('[role="dialog"]')) return;
      const at = items.findIndex((row) => row.id === selected.id);
      if (event.key === 'Enter') {
        event.preventDefault();
        confirm(selected);
      } else if (event.key === 'ArrowDown' || event.key.toLowerCase() === 'j') {
        event.preventDefault();
        setSelectedId(items[Math.min(at + 1, items.length - 1)].id);
      } else if (event.key === 'ArrowUp' || event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setSelectedId(items[Math.max(at - 1, 0)].id);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  return (
    <Card padded={false}>
      <SectionHeader
        title="Por revisar"
        hint={
          items.length === 0
            ? 'Nada pendiente en esta cuenta'
            : `${items.length} ${items.length === 1 ? 'movimiento' : 'movimientos'} · ↵ confirma y pasa al siguiente`
        }
        className="p-5 pb-3"
        action={
          items.length > 1 ? (
            <Button
              size="sm"
              icon={<Check size={12} />}
              onClick={() => bulk.mutate({ ids: items.map((item) => item.id), review_status: 'confirmed' })}
            >
              Confirmar todos
            </Button>
          ) : undefined
        }
      />
      {items.length === 0 ? (
        <EmptyState compact title="Todo revisado" hint="Puedes cerrar la conciliación." />
      ) : (
        <ul className="@container divide-y divide-line max-h-[340px] overflow-y-auto" role="listbox">
          {items.map((item) => (
            <ActivityRow
              key={item.id}
              item={item}
              showDate
              selected={item.id === selected?.id}
              onOpen={(row) => (row.id === selected?.id ? onEdit(row) : setSelectedId(row.id))}
              action={
                <button
                  type="button"
                  onClick={(event) => {
                    event.stopPropagation();
                    confirm(item);
                  }}
                  aria-label="Confirmar"
                  title="Confirmar (↵)"
                  className="grid place-items-center size-7 rounded-[6px] text-text-subtle
                    hover:text-accent hover:bg-accent-soft transition-colors shrink-0"
                >
                  <Check size={14} />
                </button>
              }
            />
          ))}
        </ul>
      )}
    </Card>
  );
}
