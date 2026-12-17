import { useState } from 'react';
import { ArrowRight, Check, Sparkles, TriangleAlert } from 'lucide-react';
import { Button } from '../components/Button';
import { Card } from '../components/Card';
import { CategoryDot } from '../components/CategoryDot';
import { Field, Select } from '../components/Field';
import { Money } from '../components/Money';
import { shortDate } from '../lib/format';
import type {
  Account,
  CsvMapping,
  ImportPreview,
  ImportPreviewRow,
  ImportRowAction,
  ImportRowStatus,
} from '../lib/types';

interface Props {
  preview: ImportPreview;
  accounts: Account[];
  accountId: string;
  onAccountChange: (id: string) => void;
  actions: Record<number, ImportRowAction>;
  onActionChange: (index: number, action: ImportRowAction) => void;
  onApplyCsvMapping: (mapping: CsvMapping) => void;
  onConfirm: () => void;
  onCancel: () => void;
  committing: boolean;
}

const STATUS_META: Record<ImportRowStatus, { label: string; tone: string }> = {
  new: { label: 'Nuevo', tone: 'bg-surface-hover text-text-muted' },
  rule_matched: { label: 'Regla aplicada', tone: 'bg-accent-soft text-accent' },
  manual_duplicate: { label: 'Posible duplicado', tone: 'bg-caution/15 text-caution' },
  duplicate: { label: 'Duplicado', tone: 'bg-surface-hover text-text-subtle' },
  card_payment: { label: 'Pago de tarjeta', tone: 'bg-caution/15 text-caution' },
};

export function ImportarPreview({
  preview,
  accounts,
  accountId,
  onAccountChange,
  actions,
  onActionChange,
  onApplyCsvMapping,
  onConfirm,
  onCancel,
  committing,
}: Props) {
  const [filter, setFilter] = useState<'all' | ImportRowStatus>('all');
  const [csvDateCol, setCsvDateCol] = useState<number>(preview.suggested_mapping?.date_col ?? 0);
  const [csvDescCol, setCsvDescCol] = useState<number>(
    preview.suggested_mapping?.description_col ?? Math.min(1, preview.csv_headers.length - 1),
  );
  const [csvMode, setCsvMode] = useState<'signed' | 'split'>(
    preview.suggested_mapping?.debit_col !== null &&
      preview.suggested_mapping?.debit_col !== undefined
      ? 'split'
      : 'signed',
  );
  const [csvAmountCol, setCsvAmountCol] = useState<number>(
    preview.suggested_mapping?.amount_col ?? Math.min(2, preview.csv_headers.length - 1),
  );
  const [csvDebitCol, setCsvDebitCol] = useState<number>(
    preview.suggested_mapping?.debit_col ?? Math.min(2, preview.csv_headers.length - 1),
  );
  const [csvCreditCol, setCsvCreditCol] = useState<number>(
    preview.suggested_mapping?.credit_col ?? Math.min(3, preview.csv_headers.length - 1),
  );

  const visibleRows =
    filter === 'all' ? preview.rows : preview.rows.filter((r) => r.status === filter);

  const toImportCount = preview.rows.filter((r) => (actions[r.index] ?? r.action) === 'import').length;
  const toLinkCount = preview.rows.filter(
    (r) => (actions[r.index] ?? r.action) === 'link_manual',
  ).length;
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

        {preview.source === 'csv' && preview.csv_headers.length > 0 && (
          <div className="mt-4 pt-4 border-t border-line space-y-3">
            <p className="eyebrow">Mapeo de columnas CSV</p>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 items-end">
              <Field label="Fecha" htmlFor="csv-date">
                <Select
                  id="csv-date"
                  value={String(csvDateCol)}
                  onChange={(e) => setCsvDateCol(Number(e.target.value))}
                >
                  {preview.csv_headers.map((h, i) => (
                    <option key={i} value={i}>
                      {h || `Col ${i + 1}`}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Descripción" htmlFor="csv-desc">
                <Select
                  id="csv-desc"
                  value={String(csvDescCol)}
                  onChange={(e) => setCsvDescCol(Number(e.target.value))}
                >
                  {preview.csv_headers.map((h, i) => (
                    <option key={i} value={i}>
                      {h || `Col ${i + 1}`}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Montos" htmlFor="csv-mode">
                <Select
                  id="csv-mode"
                  value={csvMode}
                  onChange={(e) => setCsvMode(e.target.value as 'signed' | 'split')}
                >
                  <option value="signed">Una columna (+/-)</option>
                  <option value="split">Cargo y Abono</option>
                </Select>
              </Field>
              {csvMode === 'signed' ? (
                <Field label="Columna monto" htmlFor="csv-amt">
                  <Select
                    id="csv-amt"
                    value={String(csvAmountCol)}
                    onChange={(e) => setCsvAmountCol(Number(e.target.value))}
                  >
                    {preview.csv_headers.map((h, i) => (
                      <option key={i} value={i}>
                        {h || `Col ${i + 1}`}
                      </option>
                    ))}
                  </Select>
                </Field>
              ) : (
                <>
                  <Field label="Cargo" htmlFor="csv-deb">
                    <Select
                      id="csv-deb"
                      value={String(csvDebitCol)}
                      onChange={(e) => setCsvDebitCol(Number(e.target.value))}
                    >
                      {preview.csv_headers.map((h, i) => (
                        <option key={i} value={i}>
                          {h || `Col ${i + 1}`}
                        </option>
                      ))}
                    </Select>
                  </Field>
                  <Field label="Abono" htmlFor="csv-cred">
                    <Select
                      id="csv-cred"
                      value={String(csvCreditCol)}
                      onChange={(e) => setCsvCreditCol(Number(e.target.value))}
                    >
                      {preview.csv_headers.map((h, i) => (
                        <option key={i} value={i}>
                          {h || `Col ${i + 1}`}
                        </option>
                      ))}
                    </Select>
                  </Field>
                </>
              )}
              <Button
                onClick={() =>
                  onApplyCsvMapping({
                    date_col: csvDateCol,
                    description_col: csvDescCol,
                    ...(csvMode === 'signed'
                      ? { amount_col: csvAmountCol }
                      : { debit_col: csvDebitCol, credit_col: csvCreditCol }),
                    delimiter: preview.csv_delimiter,
                    has_header: true,
                  })
                }
              >
                Aplicar columnas
              </Button>
            </div>
          </div>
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
                  ['duplicate', `Duplicados (${preview.counts.duplicate})`],
                  ['card_payment', `Pagos tarjeta (${preview.counts.card_payment})`],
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
            </p>
          </div>

          <div className="divide-y divide-line max-h-[52vh] overflow-y-auto">
            {visibleRows.map((row) => (
              <PreviewRowItem
                key={row.index}
                row={row}
                action={actions[row.index] ?? row.action}
                onAction={(next) => onActionChange(row.index, next)}
              />
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}

function PreviewRowItem({
  row,
  action,
  onAction,
}: {
  row: ImportPreviewRow;
  action: ImportRowAction;
  onAction: (action: ImportRowAction) => void;
}) {
  const badge = STATUS_META[row.status];
  const skipped = action === 'skip';
  const signed = row.kind === 'expense' ? -row.amount : row.amount;

  return (
    <div
      className={`flex items-center gap-3 px-4 py-2.5 text-body transition-colors ${
        skipped ? 'opacity-55' : 'hover:bg-surface-hover/50'
      }`}
    >
      <span className="w-16 shrink-0 text-label text-text-subtle tnum">{shortDate(row.date)}</span>

      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 min-w-0">
          <span className="truncate font-medium text-text">{row.description}</span>
          {row.rule_name && (
            <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-accent-soft text-accent text-[11px] shrink-0">
              <Sparkles size={10} /> {row.rule_name}
            </span>
          )}
          {row.category_name && row.category_color && (
            <span className="inline-flex items-center gap-1 text-label text-text-muted shrink-0">
              <CategoryDot color={row.category_color} size={7} /> {row.category_name}
            </span>
          )}
          {row.transfer_account_name && (
            <span className="inline-flex items-center gap-1 text-label text-text-muted shrink-0">
              <ArrowRight size={11} /> Traspaso a {row.transfer_account_name}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2 text-label text-text-subtle truncate">
          {row.raw_description !== row.description && (
            <span className="truncate">{row.raw_description}</span>
          )}
          {row.source_amount && <span>({row.source_amount})</span>}
          {row.manual_match && (
            <span className="text-caution">
              Manual existente: «{row.manual_match.description}» ({shortDate(row.manual_match.date)})
            </span>
          )}
        </div>
      </div>

      <span className={`px-2 py-0.5 rounded-full text-[11px] shrink-0 ${badge.tone}`}>
        {badge.label}
      </span>

      <Money amount={signed} tone="auto" signed className="w-24 text-right shrink-0" />

      <select
        aria-label={`Acción para ${row.description}`}
        value={action}
        onChange={(e) => onAction(e.target.value as ImportRowAction)}
        className="h-7 px-2 rounded-[7px] bg-field border border-field-line text-label text-text
          focus:border-accent focus:outline-none shrink-0"
      >
        <option value="import">Importar</option>
        <option value="skip">Omitir</option>
        {row.manual_match && <option value="link_manual">Vincular manual</option>}
      </select>
    </div>
  );
}
