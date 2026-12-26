import { useState } from 'react';
import { ChevronRight, RotateCcw } from 'lucide-react';
import { ActivityRow } from '../components/ActivityRow';
import { Button } from '../components/Button';
import { Card, SectionHeader } from '../components/Card';
import { EmptyState } from '../components/EmptyState';
import { Modal } from '../components/Modal';
import { Money } from '../components/Money';
import { shortDate } from '../lib/format';
import { useClaimMovements, useClaims } from '../lib/queries';
import type { Claim } from '../lib/types';

/** An advance larger than the spending leaves money to give back, not to ask for. */
export function totalLabel(total: number): string {
  return total < 0 ? 'Total que devuelves' : 'Total a pedir';
}

const title = (claim: Claim) => claim.name || `Rendición del ${shortDate(claim.date)}`;
const count = (amount: number) => `${amount} ${amount === 1 ? 'movimiento' : 'movimientos'}`;

/** The claims so far, newest first. Each one opens to show what it took. */
export function RendicionesHistorial({ onUndo }: { onUndo: (id: string) => Promise<void> }) {
  const claims = useClaims();
  const [open, setOpen] = useState<Claim | null>(null);
  const items = claims.data ?? [];

  return (
    <>
      <Card padded={false} className="overflow-hidden">
        <SectionHeader title="Rendiciones hechas" className="p-5 pb-3" />
        {items.length === 0 ? (
          <EmptyState compact title="Aún no hay rendiciones" hint="Aquí quedan las que hagas." />
        ) : (
          <ul className="divide-y divide-line">
            {items.map((claim) => (
              <li key={claim.id}>
                <button
                  type="button"
                  onClick={() => setOpen(claim)}
                  className="flex items-center gap-3 w-full px-5 h-12 text-left
                    hover:bg-surface-hover transition-colors"
                >
                  <span className="min-w-0 flex-1">
                    <span className="block text-body font-medium truncate">{title(claim)}</span>
                    <span className="block text-label text-text-subtle">
                      {shortDate(claim.date)} · {count(claim.movement_count)}
                    </span>
                  </span>
                  <Money amount={claim.total} className="text-body font-medium" />
                  <ChevronRight size={14} className="text-text-subtle shrink-0" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {open && (
        <Detalle
          claim={open}
          onClose={() => setOpen(null)}
          onUndo={() => {
            setOpen(null);
            void onUndo(open.id);
          }}
        />
      )}
    </>
  );
}

function Detalle({
  claim,
  onClose,
  onUndo,
}: {
  claim: Claim;
  onClose: () => void;
  onUndo: () => void;
}) {
  const movements = useClaimMovements(claim.id);
  const rows = movements.data ?? [];

  return (
    <Modal
      width="lg"
      title={title(claim)}
      hint={`${shortDate(claim.date)} · ${count(claim.movement_count)}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" icon={<RotateCcw size={13} />} onClick={onUndo}>
            Deshacer rendición
          </Button>
          <Button onClick={onClose}>Cerrar</Button>
        </>
      }
    >
      <div className="flex items-baseline justify-between rounded-[var(--radius-control)] bg-canvas border border-line p-4">
        <span className="text-label text-text-subtle">{totalLabel(claim.total)}</span>
        <Money amount={Math.abs(claim.total)} className="text-body font-semibold" />
      </div>
      <ul className="@container divide-y divide-line max-h-[320px] overflow-y-auto -mx-2 mt-3">
        {rows.map((row) => (
          <ActivityRow key={row.id} item={row} showDate claimList onOpen={() => undefined} />
        ))}
      </ul>
    </Modal>
  );
}
