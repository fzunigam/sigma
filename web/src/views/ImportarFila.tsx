import type { KeyboardEvent } from 'react';
import { ArrowRight, Link2, Sparkles } from 'lucide-react';
import { CategoryDot } from '../components/CategoryDot';
import { Input } from '../components/Field';
import { Money } from '../components/Money';
import { shortDate } from '../lib/format';
import type { ResolvedRow } from '../lib/importRows';
import type {
  ImportPreviewRow,
  ImportRowAction,
  ImportRowEdit,
  ImportRowStatus,
} from '../lib/types';

/** New rows carry no badge: it is what most of them are. */
const STATUS_META: Record<Exclude<ImportRowStatus, 'new' | 'rule_matched'>, Badge> = {
  manual_duplicate: { label: 'Posible duplicado', tone: 'bg-caution/15 text-caution' },
  duplicate: { label: 'Ya importado', tone: 'bg-surface-hover text-text-subtle' },
  card_payment: { label: 'Pago de tarjeta', tone: 'bg-accent-soft text-accent' },
  transfer_match: { label: 'Traspaso entre cuentas', tone: 'bg-accent-soft text-accent' },
};

interface Badge {
  label: string;
  tone: string;
}

function badgeOf(row: ImportPreviewRow): Badge | null {
  if (row.transfer_match?.confidence === 'possible') {
    return { label: 'Posible traspaso', tone: 'bg-caution/15 text-caution' };
  }
  return row.status === 'new' || row.status === 'rule_matched' ? null : STATUS_META[row.status];
}

/** In a narrow window the custom name goes under the statement's instead of beside it. */
const COLUMNS = {
  names: 'flex-1 min-w-0 flex flex-col gap-1.5 @3xl:flex-row @3xl:items-center @3xl:gap-3',
  date: 'w-12 shrink-0',
  name: '@3xl:w-52 shrink-0',
  claim: 'w-12 shrink-0 text-center',
  amount: 'w-24 shrink-0 text-right',
  action: 'w-32 @3xl:w-40 shrink-0',
};

/** Column titles, pinned while the rows scroll. */
export function ImportarEncabezado() {
  return (
    <div
      className="sticky top-0 z-10 flex items-center gap-3 px-4 h-8 bg-surface border-b border-line
        text-label text-text-subtle"
    >
      <span className={COLUMNS.date}>Fecha</span>
      <div className={COLUMNS.names}>
        <span className="flex-1 min-w-0">Nombre en cartola</span>
        <span className={`hidden @3xl:block ${COLUMNS.name}`}>Nombre personalizado</span>
      </div>
      <span className={COLUMNS.claim}>Rendir</span>
      <span className={COLUMNS.amount}>Monto</span>
      <span className={COLUMNS.action}>Qué hacer</span>
    </div>
  );
}

/** Enter goes to the next name, so a whole statement can be named without the mouse. */
function focusNextName(event: KeyboardEvent<HTMLInputElement>) {
  if (event.key !== 'Enter') return;
  event.preventDefault();
  const names = [...document.querySelectorAll<HTMLInputElement>('input[data-import-name]')];
  names[names.indexOf(event.currentTarget) + (event.shiftKey ? -1 : 1)]?.focus();
}

interface Props {
  row: ImportPreviewRow;
  state: ResolvedRow;
  /** The other account, when the row is a transfer between the person's own accounts. */
  transferName: string | null;
  onEdit: (edit: ImportRowEdit) => void;
}

/** One line of the statement and what will be done with it. */
export function ImportarFila({ row, state, transferName, onEdit }: Props) {
  const { action, name, editable, claimable, toClaim } = state;
  const match = row.transfer_match;
  const badge = badgeOf(row);
  const signed = row.kind === 'expense' ? -row.amount : row.amount;

  return (
    <div
      className={`flex items-center gap-3 px-4 py-2 min-h-[50px] text-body transition-colors ${
        action === 'skip' ? 'opacity-55' : 'hover:bg-surface-hover/50'
      }`}
    >
      <span className={`${COLUMNS.date} text-label text-text-subtle tnum`}>
        {shortDate(row.date)}
      </span>

      <div className={COLUMNS.names}>
        <div className="@3xl:flex-1 min-w-0">
          <p className="truncate font-medium text-text" title={row.raw_description}>
            {row.raw_description}
          </p>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-label text-text-subtle">
            {badge && (
              <span className={`px-1.5 rounded shrink-0 ${badge.tone}`}>{badge.label}</span>
            )}
            {row.rule_name && (
              <span className="inline-flex items-center gap-1 text-accent min-w-0">
                <Sparkles size={10} className="shrink-0" />
                <span className="truncate">Regla: {row.rule_name}</span>
              </span>
            )}
            {row.category_name && row.category_color && (
              <span className="inline-flex items-center gap-1 text-text-muted shrink-0">
                <CategoryDot color={row.category_color} size={7} /> {row.category_name}
              </span>
            )}
            {transferName && editable && (
              <span className="inline-flex items-center gap-1 text-text-muted shrink-0">
                <ArrowRight size={11} /> Traspaso {row.kind === 'income' ? 'desde' : 'a'} {transferName}
              </span>
            )}
            {row.source_amount && <span>({row.source_amount})</span>}
            {row.manual_match && (
              <span className="text-caution">
                Manual existente: «{row.manual_match.description}» ({shortDate(row.manual_match.date)})
              </span>
            )}
            {match && (
              <span className="inline-flex items-center gap-1 text-accent min-w-0">
                <Link2 size={10} className="shrink-0" />
                <span className="truncate">
                  {match.type === 'transfer' ? 'Ya registrado como traspaso' : 'Es la otra mitad de'}{' '}
                  «{match.description}» · {shortDate(match.date)}
                </span>
              </span>
            )}
          </div>
        </div>

        <div className={editable ? COLUMNS.name : `hidden @3xl:block ${COLUMNS.name}`}>
          {editable && (
            <Input
              data-import-name
              aria-label={`Nombre personalizado para ${row.raw_description}`}
              placeholder="Nombre opcional"
              maxLength={200}
              value={name}
              onChange={(event) => onEdit({ name: event.target.value })}
              onKeyDown={focusNextName}
              className="h-8 px-2.5 text-body"
            />
          )}
        </div>
      </div>

      <div className={COLUMNS.claim}>
        {claimable && (
          <input
            type="checkbox"
            aria-label={`Rendir ${name || row.raw_description}`}
            title="Sumar a lo que está por rendir"
            checked={toClaim}
            onChange={(event) => onEdit({ toClaim: event.target.checked })}
            className="block mx-auto size-4 accent-[var(--accent)] cursor-pointer"
          />
        )}
      </div>

      <Money amount={signed} tone="auto" signed className={COLUMNS.amount} />

      <select
        aria-label={`Qué hacer con ${row.raw_description}`}
        value={action}
        onChange={(event) => onEdit({ action: event.target.value as ImportRowAction })}
        className={`${COLUMNS.action} h-8 px-2 rounded-[7px] bg-field border border-field-line text-label
          text-text focus:border-accent focus:outline-none`}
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
