import type { ReactNode } from 'react';
import { Money } from '../Money';

export interface RankRow {
  id: string;
  label: ReactNode;
  amount: number;
  /** A CSS colour: a token, never a literal. */
  color: string;
  /** Quiet text after the amount, e.g. the share. */
  hint?: ReactNode;
}

interface Props {
  rows: RankRow[];
  /** What a full-width bar stands for. Defaults to the largest row. */
  max?: number;
  onSelect?: (id: string) => void;
  /** What a click does, for screen readers and the tooltip: "Ver movimientos de Salud". */
  actionLabel?: (row: RankRow) => string;
}

/** Horizontal bars in proportion to each other, one per row, largest first. */
export function RankBars({ rows, max, onSelect, actionLabel }: Props) {
  const scale = max ?? Math.max(...rows.map((row) => row.amount), 1);

  return (
    <ul className="space-y-1">
      {rows.map((row) => {
        const body = (
          <>
            <div className="flex items-baseline gap-3">
              <span className="flex-1 min-w-0 truncate text-body">{row.label}</span>
              {row.hint && <span className="text-label text-text-subtle tnum">{row.hint}</span>}
              <Money amount={row.amount} className="w-24 text-right text-body font-medium" />
            </div>
            <div className="mt-1.5 h-1.5 rounded-full bg-surface-hover overflow-hidden">
              <div
                className="h-full rounded-full transition-[width] duration-300"
                style={{ width: `${Math.max((row.amount / scale) * 100, 1.5)}%`, background: row.color }}
              />
            </div>
          </>
        );
        return (
          <li key={row.id}>
            {onSelect ? (
              <button
                type="button"
                onClick={() => onSelect(row.id)}
                title={actionLabel?.(row)}
                className="block w-full text-left rounded-[8px] -mx-2 px-2 py-1.5
                  hover:bg-surface-hover transition-colors"
              >
                {body}
              </button>
            ) : (
              <div className="py-1.5">{body}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
