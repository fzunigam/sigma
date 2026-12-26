import { useState } from 'react';
import { ChevronRight, FileDown, RotateCcw } from 'lucide-react';
import { ActivityRow } from '../components/ActivityRow';
import { Button } from '../components/Button';
import { Card, SectionHeader } from '../components/Card';
import { EmptyState } from '../components/EmptyState';
import { Modal } from '../components/Modal';
import { Money } from '../components/Money';
import { api } from '../lib/api';
import * as bridge from '../lib/bridge';
import { shortDate } from '../lib/format';
import { useClaimMovements, useClaims } from '../lib/queries';
import type { Claim } from '../lib/types';
import type { Notify } from './CuentaModales';

/** An advance larger than the spending leaves money to give back, not to ask for. */
export function totalLabel(total: number): string {
  return total < 0 ? 'Total que devuelves' : 'Total a pedir';
}

const title = (claim: Claim) => claim.name || `Rendición del ${shortDate(claim.date)}`;
const subtitle = ({ date, movement_count: amount }: Claim) =>
  `${shortDate(date)} · ${
    amount === 0 ? 'solo el total' : `${amount} ${amount === 1 ? 'movimiento' : 'movimientos'}`
  }`;

/** The claims so far, newest first. Each one opens to show what it took. */
export function RendicionesHistorial({
  onUndo,
  notify,
}: {
  onUndo: (id: string) => Promise<void>;
  notify: Notify;
}) {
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
                      {subtitle(claim)}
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
          notify={notify}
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
  notify,
  onClose,
  onUndo,
}: {
  claim: Claim;
  notify: Notify;
  onClose: () => void;
  onUndo: () => void;
}) {
  const movements = useClaimMovements(claim.id);
  const rows = movements.data ?? [];

  async function exportPdf() {
    try {
      const saved = await bridge.exportClaim(claim.id);
      if (!saved.available) {
        // `npm run dev`: no native dialog, so let the browser download it.
        window.location.assign(api.claimPdfUrl(claim.id));
      } else if (saved.error) {
        notify.error(saved.error);
      } else if (saved.path) {
        notify.success(`Guardado en ${saved.path.split(/[\\/]/).slice(-2).join('/')}.`);
      }
    } catch {
      notify.error('No se pudo guardar el archivo.');
    }
  }

  return (
    <Modal
      width="lg"
      title={title(claim)}
      hint={subtitle(claim)}
      onClose={onClose}
      footer={
        <>
          {claim.movement_count > 0 && (
            <Button variant="ghost" icon={<RotateCcw size={13} />} onClick={onUndo}>
              Deshacer rendición
            </Button>
          )}
          <Button onClick={onClose}>Cerrar</Button>
          <Button variant="primary" icon={<FileDown size={14} />} onClick={exportPdf}>
            Exportar PDF
          </Button>
        </>
      }
    >
      <div className="flex items-baseline justify-between rounded-[var(--radius-control)] bg-canvas border border-line p-4">
        <span className="text-label text-text-subtle">{totalLabel(claim.total)}</span>
        <Money amount={Math.abs(claim.total)} className="text-body font-semibold" />
      </div>
      {claim.movement_count === 0 && (
        <p className="text-xs text-text-subtle mt-3">
          Viene de una versión de Sigma que no guardaba qué movimientos incluía.
        </p>
      )}
      <ul className="@container divide-y divide-line max-h-[320px] overflow-y-auto -mx-2 mt-3">
        {rows.map((row) => (
          <ActivityRow key={row.id} item={row} showDate claimList onOpen={() => undefined} />
        ))}
      </ul>
    </Modal>
  );
}
