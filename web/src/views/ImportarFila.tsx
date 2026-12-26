import { ArrowRight, Link2, Sparkles } from 'lucide-react';
import { CategoryDot } from '../components/CategoryDot';
import { Money } from '../components/Money';
import { shortDate } from '../lib/format';
import type { ImportPreviewRow, ImportRowAction, ImportRowStatus } from '../lib/types';

const STATUS_META: Record<ImportRowStatus, { label: string; tone: string }> = {
  new: { label: 'Nuevo', tone: 'bg-surface-hover text-text-muted' },
  rule_matched: { label: 'Regla aplicada', tone: 'bg-accent-soft text-accent' },
  manual_duplicate: { label: 'Posible duplicado', tone: 'bg-caution/15 text-caution' },
  duplicate: { label: 'Ya importado', tone: 'bg-surface-hover text-text-subtle' },
  card_payment: { label: 'Pago de tarjeta', tone: 'bg-accent-soft text-accent' },
  transfer_match: { label: 'Traspaso entre cuentas', tone: 'bg-accent-soft text-accent' },
};

interface Props {
  row: ImportPreviewRow;
  action: ImportRowAction;
  /** The other account, when the row is a transfer between the person's own accounts. */
  transferName: string | null;
  onAction: (action: ImportRowAction) => void;
}

/** One line of the statement and what will be done with it. */
export function ImportarFila({ row, action, transferName, onAction }: Props) {
  const match = row.transfer_match;
  const badge =
    match?.confidence === 'possible'
      ? { label: 'Posible traspaso', tone: 'bg-caution/15 text-caution' }
      : STATUS_META[row.status];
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
          {transferName && action === 'import' && (
            <span className="inline-flex items-center gap-1 text-label text-text-muted shrink-0">
              <ArrowRight size={11} /> Traspaso {row.kind === 'income' ? 'desde' : 'a'} {transferName}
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
          {match && (
            <span className="inline-flex items-center gap-1 text-accent truncate">
              <Link2 size={10} className="shrink-0" />
              {match.type === 'transfer' ? 'Ya registrado como traspaso' : 'Es la otra mitad de'}{' '}
              «{match.description}» · {shortDate(match.date)}
            </span>
          )}
        </div>
      </div>

      <span className={`px-2 py-0.5 rounded-full text-[11px] shrink-0 ${badge.tone}`}>
        {badge.label}
      </span>

      <Money amount={signed} tone="auto" signed className="w-24 text-right shrink-0" />

      <select
        aria-label={`Qué hacer con ${row.description}`}
        value={action}
        onChange={(event) => onAction(event.target.value as ImportRowAction)}
        className="h-7 w-52 px-2 rounded-[7px] bg-field border border-field-line text-label text-text
          focus:border-accent focus:outline-none shrink-0"
      >
        <option value="import">
          {row.status === 'card_payment' && transferName ? 'Registrar como traspaso' : 'Importar'}
        </option>
        <option value="skip">Omitir</option>
        {row.manual_match && <option value="link_manual">Vincular manual</option>}
        {match && (
          <option value="link_transfer">
            Vincular como 1 traspaso ({match.from_account} → {match.to_account})
          </option>
        )}
      </select>
    </div>
  );
}
