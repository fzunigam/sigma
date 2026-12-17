import { Check, ChevronRight } from 'lucide-react';
import { Card, SectionHeader } from '../components/Card';
import { ActivityList } from '../components/ActivityList';
import { shortcut } from '../lib/platform';
import { shortDate, todayIso } from '../lib/format';
import type { Account, Activity, Summary } from '../lib/types';

/** Whole days between two `YYYY-MM-DD` dates, counted on the calendar so the hour does not matter. */
function daysBetween(from: string, to: string): number {
  const day = (iso: string) => {
    const [year, month, date] = iso.split('-').map(Number);
    return Date.UTC(year, month - 1, date);
  };
  return Math.round((day(to) - day(from)) / 86_400_000);
}

/** "Conciliada hace 3 días" this month, "Sin conciliar este mes" otherwise. */
export function reconciliationStatus(lastDate: string | undefined): {
  text: string;
  done: boolean;
} {
  const today = todayIso();
  if (!lastDate || lastDate.slice(0, 7) !== today.slice(0, 7)) {
    return { text: 'Sin conciliar este mes', done: false };
  }
  const days = Math.max(daysBetween(lastDate, today), 0);
  if (days === 0) return { text: 'Conciliada hoy', done: true };
  return { text: `Conciliada hace ${days} ${days === 1 ? 'día' : 'días'}`, done: true };
}

interface Props {
  summary: Summary;
  onReview: () => void;
  onReconcile: (accountId: string) => void;
}

/** What needs doing: the rows waiting for a look and the accounts to close this month. */
export function Bandeja({ summary, onReview, onReconcile }: Props) {
  const { to_review: waiting, accounts, last_reconciled: closed } = summary;

  return (
    <Card padded={false}>
      <SectionHeader title="Pendiente" className="p-5 pb-3" />

      <button
        type="button"
        onClick={onReview}
        disabled={waiting === 0}
        className="flex items-center gap-3 w-full px-5 h-12 text-left text-body
          hover:bg-surface-hover disabled:hover:bg-transparent transition-colors"
      >
        {waiting > 0 ? (
          <span className="size-1.5 rounded-full bg-caution shrink-0" aria-hidden />
        ) : (
          <Check size={13} className="text-text-subtle shrink-0" />
        )}
        <span className="flex-1 font-medium">
          {waiting === 0
            ? 'Todo al día'
            : `${waiting} ${waiting === 1 ? 'movimiento' : 'movimientos'} por revisar`}
        </span>
        {waiting > 0 && <ChevronRight size={14} className="text-text-subtle" />}
      </button>

      {accounts.length > 0 && (
        <div className="border-t border-line mt-1 pt-3 pb-2">
          <p className="eyebrow px-5 pb-1">Conciliación</p>
          <ul>
            {accounts.map((account) => (
              <AccountStatus
                key={account.id}
                account={account}
                lastDate={closed[account.id]}
                onOpen={() => onReconcile(account.id)}
              />
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}

function AccountStatus({
  account,
  lastDate,
  onOpen,
}: {
  account: Account;
  lastDate: string | undefined;
  onOpen: () => void;
}) {
  const status = reconciliationStatus(lastDate);
  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        title={lastDate ? `Última conciliación: ${shortDate(lastDate)}` : 'Nunca conciliada'}
        className="flex items-center gap-3 w-full px-5 h-12 text-left
          hover:bg-surface-hover transition-colors"
      >
        <span className="min-w-0 flex-1">
          <span className="block text-body font-medium truncate">{account.name}</span>
          <span className={`block text-label ${status.done ? 'text-text-subtle' : 'text-caution'}`}>
            {status.text}
          </span>
        </span>
        <ChevronRight size={14} className="text-text-subtle shrink-0" />
      </button>
    </li>
  );
}

export function UltimosMovimientos({
  items,
  onEdit,
  onGoToMovements,
}: {
  items: Activity[];
  onEdit: (item: Activity) => void;
  onGoToMovements: () => void;
}) {
  return (
    <Card padded={false}>
      <SectionHeader
        title="Últimos movimientos"
        className="p-5 pb-3"
        action={
          <button
            type="button"
            onClick={onGoToMovements}
            className="text-xs text-accent hover:underline"
          >
            Ver todos
          </button>
        }
      />
      <ActivityList
        items={items.slice(0, 6)}
        onEdit={onEdit}
        emptyTitle="Todavía no hay movimientos"
        emptyHint={`Registra el primero con + Nuevo (${shortcut('N')}).`}
      />
    </Card>
  );
}
