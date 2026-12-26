import { useRef, useState, type DragEvent } from 'react';
import { FileSpreadsheet, RotateCcw, Upload } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { Button } from '../components/Button';
import { Card, Page, PageHeader, SectionHeader } from '../components/Card';
import { EmptyState } from '../components/EmptyState';
import { Money } from '../components/Money';
import { ImportarPreview } from './ImportarPreview';
import { api, ApiError } from '../lib/api';
import { shortDate } from '../lib/format';
import { actionOf, transferAccountOf } from '../lib/importRows';
import { invalidateImports, useImports } from '../lib/queries';
import type { Account, CsvMapping, ImportPreview, ImportRowAction } from '../lib/types';
import type { Notify } from './CuentaModales';

interface Props {
  accounts: Account[];
  notify: Notify;
  onGoToMovements: () => void;
}

const SOURCE_LABELS: Record<string, string> = {
  santander_cta_cte: 'Santander Cta. Cte.',
  bancoestado_cuentarut: 'BancoEstado CuentaRUT',
  santander_tc: 'Santander TC',
  csv: 'CSV',
};

export function Importar({ accounts, notify, onGoToMovements }: Props) {
  const client = useQueryClient();
  const batchesQuery = useImports(true);
  const batches = batchesQuery.data ?? [];
  const inputRef = useRef<HTMLInputElement>(null);

  const [dragging, setDragging] = useState(false);
  const [loading, setLoading] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [error, setError] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [accountId, setAccountId] = useState('');
  const [payerId, setPayerId] = useState('');
  const [csvMapping, setCsvMapping] = useState<CsvMapping | null>(null);
  const [actions, setActions] = useState<Record<number, ImportRowAction>>({});
  const [undoingId, setUndoingId] = useState<string | null>(null);

  async function runPreview(
    selectedFile: File,
    opts?: { account_id?: string; csv_mapping?: CsvMapping },
  ) {
    setError('');
    setLoading(true);
    try {
      const result = await api.previewImport(selectedFile, opts);
      setFile(selectedFile);
      setPreview(result);
      setAccountId(opts?.account_id ?? result.suggested_account_id ?? accounts[0]?.id ?? '');
      setPayerId(result.payment_account_id ?? '');
      setCsvMapping(opts?.csv_mapping ?? result.suggested_mapping ?? null);
      setActions({});
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'No se pudo leer el archivo.');
    } finally {
      setLoading(false);
    }
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    const dropped = event.dataTransfer.files?.[0];
    if (dropped) void runPreview(dropped);
  }

  async function onAccountChange(nextAccount: string) {
    setAccountId(nextAccount);
    if (file && nextAccount) {
      await runPreview(file, {
        account_id: nextAccount,
        ...(csvMapping ? { csv_mapping: csvMapping } : {}),
      });
    }
  }

  async function onApplyCsvMapping(mapping: CsvMapping) {
    setCsvMapping(mapping);
    if (file) {
      await runPreview(file, {
        ...(accountId ? { account_id: accountId } : {}),
        csv_mapping: mapping,
      });
    }
  }

  async function onConfirm() {
    if (!preview || !accountId) return;
    setCommitting(true);
    setError('');
    try {
      const batch = await api.commitImport({
        account_id: accountId,
        source: preview.source,
        filename: preview.filename,
        statement_end_date: preview.statement_end_date,
        statement_balance: preview.statement_balance,
        remember_institution: true,
        csv_mapping: preview.source === 'csv' ? csvMapping : null,
        rows: preview.rows.map((r) => {
          const transferAccountId = transferAccountOf(r, preview, payerId);
          return {
            date: r.date,
            kind: r.kind,
            amount: r.amount,
            raw_description: r.raw_description,
            description: r.description,
            action: actionOf(r, actions[r.index], transferAccountId),
            category_id: r.category_id,
            transfer_account_id: transferAccountId,
            auto_confirm: r.auto_confirm,
            manual_movement_id: r.manual_match?.id ?? null,
            counterpart_type: r.transfer_match?.type ?? null,
            counterpart_id: r.transfer_match?.id ?? null,
          };
        }),
      });
      invalidateImports(client);
      setPreview(null);
      setFile(null);
      setActions({});
      const linked = batch.linked_count ?? 0;
      notify.success(
        `Importación lista: ${batch.imported_count} movimientos agregados` +
          (linked > 0 ? `, ${linked} vinculados` : '') +
          (batch.skipped_count > 0 ? `, ${batch.skipped_count} omitidos.` : '.'),
      );
      if (batch.imported_count + linked > 0) onGoToMovements();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'No se pudo completar la importación.');
    } finally {
      setCommitting(false);
    }
  }

  async function onUndo(batchId: string) {
    setUndoingId(batchId);
    try {
      const res = await api.undoImport(batchId);
      invalidateImports(client);
      const total = res.removed_movements + res.removed_transfers;
      notify.success(`Importación deshecha: ${total} ${total === 1 ? 'movimiento revertido' : 'movimientos revertidos'}.`);
    } catch (caught) {
      notify.error(caught instanceof ApiError ? caught.message : 'No se pudo deshacer la importación.');
    } finally {
      setUndoingId(null);
    }
  }

  return (
    <Page>
      <PageHeader
        title="Importar cartolas"
        hint="Arrastra un archivo .xlsx (Santander o BancoEstado), .pdf (Tarjeta Santander) o .csv."
      />

      {!preview ? (
        <Card>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            onClick={() => inputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') inputRef.current?.click();
            }}
            className={`flex flex-col items-center justify-center gap-3 py-12 px-6 rounded-[var(--radius-control)]
              border border-dashed transition-colors cursor-pointer ${
                dragging
                  ? 'border-accent bg-accent-soft/40'
                  : 'border-line-strong hover:border-accent/60 hover:bg-surface-hover/40'
              }`}
          >
            <div className="grid place-items-center size-11 rounded-full bg-surface-hover text-accent">
              <Upload size={20} />
            </div>
            <div className="text-center space-y-1">
              <p className="text-sm font-medium text-text">
                {loading ? 'Analizando cartola…' : 'Arrastra tu cartola aquí o haz clic para elegir'}
              </p>
              <p className="text-xs text-text-subtle">
                Detección automática de banco, deduplicación y aplicación de reglas.
              </p>
            </div>
            <input
              ref={inputRef}
              type="file"
              accept=".xlsx,.pdf,.csv"
              className="hidden"
              onChange={(e) => {
                const picked = e.target.files?.[0];
                if (picked) void runPreview(picked);
                e.target.value = '';
              }}
            />
          </div>
          {error && <p className="mt-3 text-xs text-negative">{error}</p>}
        </Card>
      ) : (
        <>
          {error && <p className="text-xs text-negative">{error}</p>}
          <ImportarPreview
            preview={preview}
            accounts={accounts}
            accountId={accountId}
            onAccountChange={(id) => void onAccountChange(id)}
            payerId={payerId}
            onPayerChange={setPayerId}
            actions={actions}
            onActionChange={(index, action) => setActions((prev) => ({ ...prev, [index]: action }))}
            onApplyCsvMapping={(mapping) => void onApplyCsvMapping(mapping)}
            onConfirm={() => void onConfirm()}
            onCancel={() => {
              setPreview(null);
              setFile(null);
              setActions({});
              setError('');
            }}
            committing={committing}
          />
        </>
      )}

      <section className="space-y-3">
        <SectionHeader title="Importaciones recientes" />
        {batches.length === 0 ? (
          <Card>
            <EmptyState
              title="Sin importaciones todavía"
              hint="Cuando importes una cartola aparecerá aquí, con la opción de deshacerla completa."
            />
          </Card>
        ) : (
          <Card padded={false} className="divide-y divide-line overflow-hidden">
            {batches.map((batch) => (
              <div key={batch.id} className="flex items-center justify-between gap-4 px-4 py-3">
                <div className="flex items-center gap-3 min-w-0">
                  <FileSpreadsheet size={16} className="text-text-subtle shrink-0" />
                  <div className="min-w-0">
                    <p className="text-body font-medium text-text truncate">
                      {batch.filename || SOURCE_LABELS[batch.source] || batch.source}
                    </p>
                    <p className="text-label text-text-subtle">
                      {batch.account_name ?? 'Cuenta'} ·{' '}
                      {SOURCE_LABELS[batch.source] ?? batch.source} · {batch.imported_count}{' '}
                      importados
                      {batch.skipped_count > 0 ? `, ${batch.skipped_count} omitidos` : ''}
                      {batch.statement_end_date ? ` · Corte ${shortDate(batch.statement_end_date)}` : ''}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-3 shrink-0">
                  {batch.statement_balance !== null && (
                    <Money amount={batch.statement_balance} className="text-label text-text-muted" />
                  )}
                  <Button
                    size="sm"
                    variant="ghost"
                    icon={<RotateCcw size={12} />}
                    loading={undoingId === batch.id}
                    onClick={() => void onUndo(batch.id)}
                  >
                    Deshacer importación
                  </Button>
                </div>
              </div>
            ))}
          </Card>
        )}
      </section>
    </Page>
  );
}
