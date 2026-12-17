import { useState } from 'react';
import { Button } from '../components/Button';
import { Field, Select } from '../components/Field';
import type { CsvMapping, ImportPreview } from '../lib/types';

interface Props {
  preview: ImportPreview;
  onApply: (mapping: CsvMapping) => void;
}

/** Which column of a generic CSV holds what. Shown only for files Sigma does not know. */
export function ImportarCsvMapping({ preview, onApply }: Props) {
  const last = preview.csv_headers.length - 1;
  const suggested = preview.suggested_mapping;
  const [dateCol, setDateCol] = useState<number>(suggested?.date_col ?? 0);
  const [descCol, setDescCol] = useState<number>(suggested?.description_col ?? Math.min(1, last));
  const [mode, setMode] = useState<'signed' | 'split'>(
    suggested?.debit_col !== null && suggested?.debit_col !== undefined ? 'split' : 'signed',
  );
  const [amountCol, setAmountCol] = useState<number>(suggested?.amount_col ?? Math.min(2, last));
  const [debitCol, setDebitCol] = useState<number>(suggested?.debit_col ?? Math.min(2, last));
  const [creditCol, setCreditCol] = useState<number>(suggested?.credit_col ?? Math.min(3, last));

  const columns = (id: string, label: string, value: number, set: (next: number) => void) => (
    <Field label={label} htmlFor={id}>
      <Select id={id} value={String(value)} onChange={(event) => set(Number(event.target.value))}>
        {preview.csv_headers.map((header, index) => (
          <option key={index} value={index}>
            {header || `Columna ${index + 1}`}
          </option>
        ))}
      </Select>
    </Field>
  );

  return (
    <div className="mt-4 pt-4 border-t border-line space-y-3">
      <p className="eyebrow">Columnas del archivo CSV</p>
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 items-end">
        {columns('csv-date', 'Fecha', dateCol, setDateCol)}
        {columns('csv-desc', 'Descripción', descCol, setDescCol)}
        <Field label="Montos" htmlFor="csv-mode">
          <Select
            id="csv-mode"
            value={mode}
            onChange={(event) => setMode(event.target.value as 'signed' | 'split')}
          >
            <option value="signed">Una columna (+/-)</option>
            <option value="split">Cargo y Abono</option>
          </Select>
        </Field>
        {mode === 'signed' ? (
          columns('csv-amt', 'Columna del monto', amountCol, setAmountCol)
        ) : (
          <>
            {columns('csv-deb', 'Cargo', debitCol, setDebitCol)}
            {columns('csv-cred', 'Abono', creditCol, setCreditCol)}
          </>
        )}
        <Button
          onClick={() =>
            onApply({
              date_col: dateCol,
              description_col: descCol,
              ...(mode === 'signed'
                ? { amount_col: amountCol }
                : { debit_col: debitCol, credit_col: creditCol }),
              delimiter: preview.csv_delimiter,
              has_header: true,
            })
          }
        >
          Aplicar columnas
        </Button>
      </div>
    </div>
  );
}
