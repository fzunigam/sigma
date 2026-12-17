import { useState } from 'react';
import { Money } from '../Money';
import { monthLabel, monthShort, percent } from '../../lib/format';
import { Row, Tooltip } from './FlowChart';
import { niceScale, useWidth } from './scale';

export interface LineSeries {
  id: string;
  label: string;
  /** A CSS colour: always a token (`var(--accent)`), never a literal. */
  color: string;
  /** One value per month; `null` leaves a gap, as a month with no income has no rate. */
  values: (number | null)[];
  /** Fill softly down to the baseline; for the series the eye should follow. */
  area?: boolean;
}

interface Props {
  /** `YYYY-MM`, one per point. */
  months: string[];
  series: LineSeries[];
  /** Amounts are pesos and go through `Money`; percentages are printed as such. */
  unit: 'money' | 'percent';
  height?: number;
}

const MARGIN = { left: 48, right: 12, top: 10, bottom: 26 };

/** One or more series over months, with a gridline scale and a hover read-out. */
export function LineChart({ months, series, unit, height = 200 }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);

  const values = series.flatMap((item) => item.values.filter((v): v is number => v !== null));
  const scale = niceScale(Math.min(...values, 0), Math.max(...values, 0), 4, unit === 'percent' ? 100 : 100_000);
  const plotW = Math.max(width - MARGIN.left - MARGIN.right, 0);
  const plotH = height - MARGIN.top - MARGIN.bottom;
  const step = months.length > 1 ? plotW / (months.length - 1) : 0;
  const x = (index: number) => MARGIN.left + (months.length > 1 ? step * index : plotW / 2);
  const y = (value: number) =>
    MARGIN.top + plotH - ((value - scale.min) / (scale.max - scale.min)) * plotH;

  // Labels would collide on a long history; show roughly one in `every`.
  const every = Math.max(1, Math.ceil(months.length / Math.max(Math.floor(plotW / 54), 1)));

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
          aria-label={series.map((item) => item.label).join(', ')}
          onMouseMove={(event) => {
            if (months.length === 0) return;
            const box = event.currentTarget.getBoundingClientRect();
            const raw = months.length > 1 ? (event.clientX - box.left - MARGIN.left) / step : 0;
            setHover(Math.min(Math.max(Math.round(raw), 0), months.length - 1));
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
            <line
              x1={x(hover)}
              x2={x(hover)}
              y1={MARGIN.top}
              y2={MARGIN.top + plotH}
              stroke="var(--line-strong)"
            />
          )}

          {series.map((item) => {
            const runs = segments(item.values);
            return (
              <g key={item.id}>
                {item.area &&
                  runs.map(([from, to]) => (
                    <path
                      key={`area-${from}`}
                      d={`${path(item.values, from, to, x, y)} L${x(to)},${y(Math.max(scale.min, 0))} L${x(from)},${y(Math.max(scale.min, 0))} Z`}
                      fill={item.color}
                      opacity={0.1}
                    />
                  ))}
                {runs.map(([from, to]) => (
                  <path
                    key={`line-${from}`}
                    d={path(item.values, from, to, x, y)}
                    fill="none"
                    stroke={item.color}
                    strokeWidth={1.75}
                    strokeLinejoin="round"
                    strokeLinecap="round"
                  />
                ))}
                {item.values.map((value, index) =>
                  value === null || (hover !== index && months.length > 12) ? null : (
                    <circle
                      key={index}
                      cx={x(index)}
                      cy={y(value)}
                      r={hover === index ? 4 : 2.5}
                      fill={hover === index ? item.color : 'var(--surface)'}
                      stroke={item.color}
                      strokeWidth={1.5}
                    />
                  ),
                )}
              </g>
            );
          })}

          {months.map((month, index) =>
            index % every === 0 ? (
              <text
                key={month}
                x={x(index)}
                y={height - 8}
                textAnchor="middle"
                fontSize={11}
                fill="var(--text-subtle)"
              >
                {monthShort(month)}
              </text>
            ) : null,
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
          {unit === 'money' ? (
            <Money amount={tick} compact className="text-text-subtle" />
          ) : (
            <span className="tnum">{tick}%</span>
          )}
        </span>
      ))}

      {hover !== null && (
        <Tooltip left={x(hover)} width={width} title={monthLabel(months[hover])}>
          {series.map((item) => {
            const value = item.values[hover];
            return unit === 'money' && value !== null ? (
              <Row key={item.id} color={item.color} label={item.label} amount={value} />
            ) : (
              <div key={item.id} className="flex items-center gap-2 text-label">
                <span className="size-2 rounded-full shrink-0" style={{ background: item.color }} />
                <span className="text-text-muted flex-1">{item.label}</span>
                <span className="tnum font-medium">
                  {value === null ? 'Sin ingresos' : percent(value)}
                </span>
              </div>
            );
          })}
        </Tooltip>
      )}
    </div>
  );
}

/** The runs of consecutive points that have a value, as `[from, to]` index pairs. */
function segments(values: (number | null)[]): [number, number][] {
  const runs: [number, number][] = [];
  let start: number | null = null;
  values.forEach((value, index) => {
    if (value !== null && start === null) start = index;
    if ((value === null || index === values.length - 1) && start !== null) {
      runs.push([start, value === null ? index - 1 : index]);
      start = null;
    }
  });
  return runs;
}

function path(
  values: (number | null)[],
  from: number,
  to: number,
  x: (index: number) => number,
  y: (value: number) => number,
): string {
  let d = '';
  for (let index = from; index <= to; index += 1) {
    d += `${index === from ? 'M' : 'L'}${x(index)},${y(values[index] as number)} `;
  }
  return d.trim();
}
