import type { ReactNode } from 'react';
import { ArrowRight, Check, Minus, Plus, ReceiptText } from 'lucide-react';
import type { Activity } from '../lib/types';
import { activityLabel, claimedLabel, shortDate } from '../lib/format';
import { CategoryLabel } from './CategoryDot';
import { Money } from './Money';

interface Props {
  item: Activity;
  /** The row the inspector is showing. */
  selected?: boolean;
  /** Part of a multiple selection. */
  checked?: boolean;
  /** Some other row is checked, so every row offers its checkbox. */
  selecting?: boolean;
  fresh?: boolean;
  /** Show the date in the row; lists grouped by day already say it in the header. */
  showDate?: boolean;
  /** In a list of claims: the receipt mark is implied and the description needs the account's room. */
  claimList?: boolean;
  tabIndex?: number;
  onOpen: (item: Activity) => void;
  /** Present only in lists that allow selecting several rows. */
  onToggleCheck?: (item: Activity) => void;
  /** A control after the amount, such as "Confirmar" in the reconciliation list. */
  action?: ReactNode;
}

/**
 * One movement or transfer, 46 px tall. Read left to right it is a sentence:
 * what it was, how it is filed, where it happened — with the amount pinned
 * right so a column of figures scans vertically. The optional columns appear
 * only when the panel is wide enough, so a narrow list stays quiet.
 */
export function ActivityRow({
  item,
  selected = false,
  checked = false,
  selecting = false,
  fresh = false,
  showDate = false,
  claimList = false,
  tabIndex = -1,
  onOpen,
  onToggleCheck,
  action,
}: Props) {
  const isTransfer = item.record === 'transfer';
  const toReview = item.review_status === 'to_review';

  return (
    <li
      role="option"
      aria-selected={selected}
      data-id={item.id}
      tabIndex={tabIndex}
      onClick={() => onOpen(item)}
      className={`group relative flex items-center gap-3 h-[46px] px-4 outline-none
        transition-colors cursor-default
        ${selected ? 'bg-accent-soft' : checked ? 'bg-surface-hover' : 'hover:bg-surface-hover'}
        focus-visible:shadow-[inset_2px_0_0_var(--accent)]
        ${fresh ? 'animate-row-in' : ''}`}
    >
      <span className="relative grid place-items-center size-5 shrink-0">
        <Glyph kind={item.kind} hidden={checked || (selecting && Boolean(onToggleCheck))} />
        {onToggleCheck && (
          <button
            type="button"
            role="checkbox"
            aria-checked={checked}
            aria-label={`Seleccionar ${activityLabel(item)}`}
            tabIndex={-1}
            onClick={(event) => {
              event.stopPropagation();
              onToggleCheck(item);
            }}
            className={`absolute inset-0 grid place-items-center rounded-[5px] border transition-opacity
              ${
                checked
                  ? 'bg-accent border-accent text-accent-contrast opacity-100'
                  : `border-line-strong bg-field ${selecting ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'}`
              }`}
          >
            {checked && <Check size={12} strokeWidth={3} />}
          </button>
        )}
      </span>

      <div className="flex items-center gap-2 min-w-0 flex-1">
        <p className="text-body font-medium truncate" data-selectable>
          {activityLabel(item)}
        </p>
        {toReview && (
          <span
            title="Por revisar"
            role="img"
            aria-label="Por revisar"
            className="shrink-0 size-1.5 rounded-full bg-caution"
          />
        )}
        {!claimList && (item.to_claim === 1 || item.claim_id) && (
          <span
            title={item.claim_id ? claimedLabel(item) : 'Por rendir'}
            role="img"
            aria-label={item.claim_id ? claimedLabel(item) : 'Por rendir'}
            className={`shrink-0 ${item.claim_id ? 'text-text-subtle' : 'text-accent'}`}
          >
            <ReceiptText size={13} />
          </span>
        )}
      </div>

      {!isTransfer && (
        <CategoryLabel
          name={item.category_name}
          color={item.category_color}
          className="hidden @lg:inline-flex w-36 shrink-0 text-label"
        />
      )}
      {isTransfer && <span className="hidden @lg:block w-36 shrink-0" />}

      <span
        className={`hidden items-center gap-1 w-40 shrink-0 text-label text-text-subtle
          ${claimList ? '' : '@2xl:flex'}`}
      >
        <span className="truncate">{item.account_name}</span>
        {item.to_account_name && (
          <>
            <ArrowRight size={10} className="shrink-0" />
            <span className="truncate">{item.to_account_name}</span>
          </>
        )}
      </span>

      {showDate && (
        <span className="hidden @md:block w-14 shrink-0 text-label text-text-subtle text-right">
          {shortDate(item.date)}
        </span>
      )}

      <Money
        amount={item.kind === 'expense' ? -item.amount : item.amount}
        tone={isTransfer ? 'neutral' : 'auto'}
        signed={!isTransfer}
        className="w-28 shrink-0 text-right text-body font-medium"
      />
      {action}
    </li>
  );
}

function Glyph({ kind, hidden }: { kind: Activity['kind']; hidden: boolean }) {
  const styles = {
    income: 'bg-positive/12 text-positive',
    expense: 'bg-negative/12 text-negative',
    transfer: 'bg-surface-hover text-text-subtle',
  }[kind];
  const icon = {
    income: <Plus size={11} />,
    expense: <Minus size={11} />,
    transfer: <ArrowRight size={11} />,
  }[kind];
  return (
    <span
      className={`grid place-items-center size-5 rounded-full ${styles} ${hidden ? 'invisible' : ''}`}
    >
      {icon}
    </span>
  );
}
