import { useState } from 'react';
import { Check, TriangleAlert } from 'lucide-react';
import { Button } from '../components/Button';
import { Card } from '../components/Card';
import { Field, Select } from '../components/Field';
import { Money } from '../components/Money';
import { shortDate } from '../lib/format';
import { resolveRow } from '../lib/importRows';
import { ImportarCsvMapping } from './ImportarCsvMapping';
import { ImportarEncabezado, ImportarFila } from './ImportarFila';
import type {
  Account,
  CsvMapping,
  ImportPreview,
  ImportPreviewRow,
  ImportRowEdit,
  ImportRowStatus,
} from '../lib/types';

interface Props {
  preview: ImportPreview;
  accounts: Account[];
  accountId: string;
  onAccountChange: (id: string) => void;
  /** Account the card payments in the statement came from; empty while unknown. */
  payerId: string;
  onPayerChange: (id: string) => void;
  edits: Record<number, ImportRowEdit>;
  onEdit: (index: number, edit: ImportRowEdit) => void;
  onApplyCsvMapping: (mapping: CsvMapping) => void;
  onConfirm: () => void;
  onCancel: () => void;
  committing: boolean;
}

export function ImportarPreview({
  preview,
  accounts,
  accountId,
  onAccountChange,
  payerId,
  onPayerChange,
  edits,
  onEdit,
  onApplyCsvMapping,
  onConfirm,
  onCancel,
  committing,
}: Props) {
  const [filter, setFilter] = useState<'all' | ImportRowStatus>('all');
  const visibleRows =
    filter === 'all' ? preview.rows : preview.rows.filter((r) => r.status === filter);

  const resolve = (row: ImportPreviewRow) => resolveRow(row, edits[row.index], preview, payerId);
  const resolved = preview.rows.map(resolve);
  const toImportCount = resolved.filter((row) => row.action === 'import').length;
  const toLinkCount = resolved.filter(
    (row) => row.action === 'link_manual' || row.action === 'link_transfer',
  ).length;
  const toClaim = preview.rows.filter((_, i) => resolved[i]?.toClaim);
  // Same sum as Rendiciones: income is money already advanced.
  const claimTotal = toClaim.reduce(
    (total, row) => total + (row.kind === 'expense' ? row.amount : -row.amount),
    0,
  );
  const payments = preview.counts.card_payment;
  const toCard = accounts.find((acc) => acc.id === accountId)?.kind === 'credit';
  const toSkipCount = preview.rows.length - toImportCount - toLinkCount;

  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <span className="px-2 py-0.5 rounded-full bg-accent-soft text-accent text-label font-medium">
                {preview.source_label}
              </span>
              <span className="text-xs text-text-subtle">{preview.filename}</span>
            </div>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-text-muted pt-1">
              {preview.period_start && preview.period_end && (
                <span>
                  Período: {shortDate(preview.period_start)} – {shortDate(preview.period_end)}
                </span>
              )}
              {preview.statement_balance !== null && (
                <span>
                  Saldo informado:{' '}
                  <Money amount={preview.statement_balance} className="font-medium text-text" />
                </span>
              )}
            </div>
          </div>

          <div className="flex items-end gap-3">
            <div className="w-56">
              <Field label="Cuenta destino" htmlFor="imp-account">
                <Select
                  id="imp-account"
                  value={accountId}
                  onChange={(event) => onAccountChange(event.target.value)}
                >
                  <option value="">Elige una cuenta…</option>
                  {accounts.map((acc) => (
                    <option key={acc.id} value={acc.id}>
                      {acc.name}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
            <Button onClick={onCancel}>Cancelar</Button>
            <Button
              variant="primary"
              icon={<Check size={14} />}
              disabled={!accountId || (toImportCount === 0 && toLinkCount === 0)}
              loading={committing}
              onClick={onConfirm}
            >
              Importar {toImportCount}
              {toLinkCount > 0 ? ` · Vincular ${toLinkCount}` : ''}
            </Button>
          </div>
        </div>

        {preview.warnings.length > 0 && (
          <div className="mt-3 flex items-start gap-2 rounded-[var(--radius-control)] bg-caution/10 px-3 py-2 text-xs text-caution">
            <TriangleAlert size={14} className="shrink-0 mt-0.5" />
            <div>{preview.warnings.join(' ')}</div>
          </div>
        )}

        {toCard && payments > 0 && (
          <div className="mt-4 pt-3 border-t border-line flex flex-wrap items-center gap-x-3 gap-y-2">
            <label htmlFor="imp-payer" className="text-xs text-text-muted">
              {payments === 1
                ? 'El pago de la tarjeta se registra como traspaso desde'
                : `Los ${payments} pagos de la tarjeta se registran como traspasos desde`}
            </label>
            <div className="w-56">
              <Select
                id="imp-payer"
                value={payerId}
                onChange={(event) => onPayerChange(event.target.value)}
              >
                <option value="">Elige una cuenta…</option>
                {accounts
                  .filter((acc) => acc.kind === 'debit')
                  .map((acc) => (
                    <option key={acc.id} value={acc.id}>
                      {acc.name}
                    </option>
                  ))}
              </Select>
            </div>
            {!payerId && (
              <span className="text-xs text-caution">Sin una cuenta de origen se omiten.</span>
            )}
          </div>
        )}

        {preview.source === 'csv' && preview.csv_headers.length > 0 && (
          <ImportarCsvMapping preview={preview} onApply={onApplyCsvMapping} />
        )}
      </Card>

      {preview.rows.length > 0 && (
        <Card padded={false} className="overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-b border-line">
            <div className="flex flex-wrap items-center gap-1.5">
              {(
                [
                  ['all', `Todos (${preview.counts.total})`],
                  ['new', `Nuevos (${preview.counts.new})`],
                  ['rule_matched', `Con regla (${preview.counts.rule_matched})`],
                  ['manual_duplicate', `Posible duplicado (${preview.counts.manual_duplicate})`],
                  ['duplicate', `Ya importados (${preview.counts.duplicate})`],
                  ['transfer_match', `Traspasos (${preview.counts.transfer_match})`],
                  ['card_payment', `Pagos de tarjeta (${preview.counts.card_payment})`],
                ] as const
              )
                .filter(([key]) => key === 'all' || preview.counts[key] > 0)
                .map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setFilter(key)}
                    className={`h-7 px-2.5 rounded-[7px] text-label transition-colors ${
                      filter === key
                        ? 'bg-surface-hover text-text font-medium'
                        : 'text-text-muted hover:text-text hover:bg-surface-hover/60'
                    }`}
                  >
                    {label}
                  </button>
                ))}
            </div>
            <p className="text-label text-text-subtle tnum">
              {toImportCount} a importar · {toSkipCount} omitidos
              {toClaim.length > 0 && (
                <>
                  {' · '}
                  <span className="text-text">
                    {toClaim.length} por rendir (<Money amount={claimTotal} />)
                  </span>
                </>
              )}
            </p>
          </div>

          <div className="@container max-h-[52vh] overflow-y-auto">
            <ImportarEncabezado />
            <div className="divide-y divide-line">
              {visibleRows.map((row) => {
                const state = resolve(row);
                return (
                  <ImportarFila
                    key={row.index}
                    row={row}
                    state={state}
                    transferName={
                      accounts.find((acc) => acc.id === state.transferAccountId)?.name ?? null
                    }
                    onEdit={(edit) => onEdit(row.index, edit)}
                  />
                );
              })}
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
