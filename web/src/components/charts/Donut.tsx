import type { ReactNode } from 'react';

export interface Slice {
  id: string;
  label: string;
  value: number;
  /** A CSS colour: a token, never a literal. */
  color: string;
}

interface Props {
  slices: Slice[];
  size?: number;
  thickness?: number;
  active?: string | null;
  onActive?: (id: string | null) => void;
  /** Drawn in the hole, e.g. the total. */
  children?: ReactNode;
}

/**
 * A ring split into proportional arcs. Each arc is a dashed circle, which is
 * the least code that gives round, evenly gapped segments; the `active` one
 * grows a little so it can follow the row the pointer is over in the table.
 */
export function Donut({ slices, size = 176, thickness = 20, active, onActive, children }: Props) {
  const total = slices.reduce((sum, slice) => sum + slice.value, 0);
  const radius = (size - thickness - 6) / 2;
  const circumference = 2 * Math.PI * radius;
  const gap = slices.length > 1 ? 2.5 : 0;

  let offset = 0;
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} role="img" aria-label="Reparto por categoría">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="var(--surface-hover)"
          strokeWidth={thickness}
        />
        {total > 0 &&
          slices.map((slice) => {
            const length = (slice.value / total) * circumference;
            const start = offset;
            offset += length;
            const dim = active != null && active !== slice.id;
            return (
              <circle
                key={slice.id}
                cx={size / 2}
                cy={size / 2}
                r={radius}
                fill="none"
                stroke={slice.color}
                strokeWidth={active === slice.id ? thickness + 4 : thickness}
                strokeDasharray={`${Math.max(length - gap, 0.5)} ${circumference}`}
                strokeDashoffset={-start}
                transform={`rotate(-90 ${size / 2} ${size / 2})`}
                opacity={dim ? 0.35 : 1}
                style={{ transition: 'opacity 150ms, stroke-width 150ms' }}
                onMouseEnter={() => onActive?.(slice.id)}
                onMouseLeave={() => onActive?.(null)}
              >
                <title>{slice.label}</title>
              </circle>
            );
          })}
      </svg>
      <div className="absolute inset-0 grid place-items-center pointer-events-none text-center">
        {children}
      </div>
    </div>
  );
}
