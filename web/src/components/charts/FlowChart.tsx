import { useState } from 'react';
import { Money } from '../Money';
import { monthLabel, monthShort } from '../../lib/format';
import type { MonthFlow } from '../../lib/types';
import { niceScale, topRounded, useWidth } from './scale';

const INCOME = 'var(--accent)';
const EXPENSE = 'var(--cat-slate)';
const NET = 'var(--text)';

const MARGIN = { left: 48, right: 8, top: 10, bottom: 26 };

interface Props {
  months: MonthFlow[];
  height?: number;
  /** Also draw the monthly net as a line over the bars. */
  showNet?: boolean;
}

/**
 * Income and spending side by side for each month, and the net as a line.
 * Hand-drawn SVG: it reads the theme straight from the CSS variables, so a
 * theme switch repaints it with no work, and the whole thing weighs nothing.
 * Amounts on the axis and in the tooltip go through `Money` like everywhere.
 */
export function FlowChart({ months, height = 220, showNet = true }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);

  const values = months.flatMap((m) => [m.income, m.expense, ...(showNet ? [m.net] : [])]);
  const scale = niceScale(Math.min(...values, 0), Math.max(...values, 0));
  const plotW = Math.max(width - MARGIN.left - MARGIN.right, 0);
  const plotH = height - MARGIN.top - MARGIN.bottom;
  const y = (value: number) =>
    MARGIN.top + plotH - ((value - scale.min) / (scale.max - scale.min)) * plotH;
  const group = months.length ? plotW / months.length : 0;
  const barW = Math.min(20, Math.max(group * 0.26, 4));
  const centre = (index: number) => MARGIN.left + group * index + group / 2;
  const baseline = y(0);

  const active = hover === null ? null : months[hover];

  return (
    <div
      ref={ref}
      className="relative select-none"
      style={{ height }}
      onMouseLeave={() => setHover(null)}
    >
      {width > 0 && (
        <svg
          width={width}
          height={height}
          role="img"
          aria-label={`Ingresos y gastos de ${months.length} ${months.length === 1 ? 'mes' : 'meses'}`}
          onMouseMove={(event) => {
            const box = event.currentTarget.getBoundingClientRect();
            const index = Math.floor((event.clientX - box.left - MARGIN.left) / group);
            setHover(index >= 0 && index < months.length ? index : null);
          }}
        >
          {scale.ticks.map((tick) => (
            <line
              key={tick}
              x1={MARGIN.left}
              x2={width - MARGIN.right}
              y1={y(tick)}
              y2={y(tick)}
              stroke={tick === 0 ? 'var(--line-strong)' : 'var(--line)'}
            />
          ))}

          {hover !== null && (
            <rect
              x={MARGIN.left + group * hover}
              y={MARGIN.top}
              width={group}
              height={plotH}
              rx={6}
              fill="var(--surface-hover)"
              opacity={0.7}
            />
          )}

          {months.map((month, index) => {
            const x = centre(index);
            return (
              <g key={month.month}>
                <path
                  d={topRounded(x - barW - 1.5, y(month.income), barW, baseline - y(month.income), 3)}
                  fill={INCOME}
                />
                <path
                  d={topRounded(x + 1.5, y(month.expense), barW, baseline - y(month.expense), 3)}
                  fill={EXPENSE}
                />
                <text
                  x={x}
                  y={height - 8}
                  textAnchor="middle"
                  fontSize={11}
                  fill="var(--text-subtle)"
                >
                  {monthShort(month.month)}
                </text>
              </g>
            );
          })}

          {showNet && months.length > 0 && (
            <>
              <polyline
                points={months.map((m, i) => `${centre(i)},${y(m.net)}`).join(' ')}
                fill="none"
                stroke={NET}
                strokeWidth={1.5}
                strokeLinejoin="round"
                strokeLinecap="round"
              />
              {months.map((m, i) => (
                <circle
                  key={m.month}
                  cx={centre(i)}
                  cy={y(m.net)}
                  r={hover === i ? 4 : 3}
                  fill="var(--surface)"
                  stroke={NET}
                  strokeWidth={1.5}
                />
              ))}
            </>
          )}
        </svg>
      )}

      {scale.ticks.map((tick) => (
        <span
          key={tick}
          className="absolute left-0 w-11 -translate-y-1/2 text-right text-label
            text-text-subtle pointer-events-none"
          style={{ top: y(tick) }}
        >
          <Money amount={tick} compact className="text-text-subtle" />
        </span>
      ))}

      {active && hover !== null && (
        <Tooltip left={centre(hover)} width={width} title={monthLabel(active.month)}>
          <Row color={INCOME} label="Ingresos" amount={active.income} />
          <Row color={EXPENSE} label="Gastos" amount={active.expense} />
          {showNet && <Row color={NET} label="Neto" amount={active.net} tone="auto" signed />}
        </Tooltip>
      )}

      <table className="sr-only">
        <caption>Ingresos, gastos y neto por mes</caption>
        <tbody>
          {months.map((m) => (
            <tr key={m.month}>
              <th>{monthLabel(m.month)}</th>
              <td>
                <Money amount={m.income} />
              </td>
              <td>
                <Money amount={m.expense} />
              </td>
              <td>
                <Money amount={m.net} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Tooltip({
  left,
  width,
  title,
  children,
}: {
  left: number;
  width: number;
  title: string;
  children: React.ReactNode;
}) {
  // Keep it inside the chart: flip to the other side of the pointer near the right edge.
  const flip = left > width * 0.6;
  return (
    <div
      className="pointer-events-none absolute top-1 z-10 min-w-40 rounded-[10px] border
        border-line-strong bg-surface-raised px-3 py-2 shadow-[var(--shadow-float)]"
      style={{ left: flip ? left - 16 : left + 16, transform: flip ? 'translateX(-100%)' : undefined }}
    >
      <p className="text-label font-medium capitalize mb-1">{title}</p>
      <div className="space-y-0.5">{children}</div>
    </div>
  );
}

export function Row({
  color,
  label,
  amount,
  tone,
  signed,
}: {
  color: string;
  label: string;
  amount: number;
  tone?: 'auto';
  signed?: boolean;
}) {
  return (
    <div className="flex items-center gap-2 text-label">
      <span className="size-2 rounded-full shrink-0" style={{ background: color }} />
      <span className="text-text-muted flex-1">{label}</span>
      <Money amount={amount} tone={tone} signed={signed} className="font-medium" />
    </div>
  );
}
