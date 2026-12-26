import type { CategoryColor } from '../lib/types';

export const CATEGORY_COLORS: CategoryColor[] = [
  'slate',
  'blue',
  'sky',
  'teal',
  'indigo',
  'violet',
  'fuchsia',
  'pink',
  'orange',
  'yellow',
  'brown',
  'stone',
];

export const COLOR_NAMES: Record<CategoryColor, string> = {
  slate: 'Grafito',
  blue: 'Azul',
  sky: 'Celeste',
  teal: 'Turquesa',
  indigo: 'Índigo',
  violet: 'Violeta',
  fuchsia: 'Magenta',
  pink: 'Rosado',
  orange: 'Naranjo',
  yellow: 'Amarillo',
  brown: 'Café',
  stone: 'Arena',
};

/** The category's tone as a CSS value, or the muted text colour when it has none. */
export function categoryColor(color: CategoryColor | null | undefined): string {
  return color ? `var(--cat-${color})` : 'var(--text-subtle)';
}

export function CategoryDot({
  color,
  size = 8,
}: {
  color: CategoryColor | null | undefined;
  size?: number;
}) {
  return (
    <span
      aria-hidden
      className="inline-block shrink-0 rounded-full"
      style={{ width: size, height: size, background: categoryColor(color) }}
    />
  );
}

/** A coloured dot and the name beside it; "Sin categoría" is quiet, never a warning. */
export function CategoryLabel({
  name,
  color,
  className = '',
}: {
  name: string | null | undefined;
  color: CategoryColor | null | undefined;
  className?: string;
}) {
  return (
    <span className={`inline-flex items-center gap-1.5 min-w-0 ${className}`}>
      <CategoryDot color={name ? color : null} />
      <span className={`truncate ${name ? 'text-text-muted' : 'text-text-subtle'}`}>
        {name ?? 'Sin categoría'}
      </span>
    </span>
  );
}
