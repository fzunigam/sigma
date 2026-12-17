import { Select } from './Field';
import type { Category, MovementKind } from '../lib/types';

interface Props {
  id: string;
  value: string | null;
  onChange: (id: string | null) => void;
  categories: Category[];
  /** Offer first the categories that fit this kind of movement. */
  kind?: MovementKind;
  /** The category the row already has, even if it has since been archived. */
  current?: { id: string | null; name: string | null };
  disabled?: boolean;
  className?: string;
  'aria-label'?: string;
}

/**
 * Categories are optional, so "Sin categoría" is always the first choice.
 * Expense and income categories are kept apart, but nothing forbids filing an
 * income under an expense category: the picker only orders, it never blocks.
 */
export function CategorySelect({
  id,
  value,
  onChange,
  categories,
  kind,
  current,
  disabled,
  className,
  ...rest
}: Props) {
  const fits = (category: Category) =>
    !kind || category.kind === 'both' || category.kind === kind;
  const matching = categories.filter(fits);
  const others = categories.filter((category) => !fits(category));
  const archived =
    current?.id && current.name && !categories.some((category) => category.id === current.id)
      ? current
      : null;

  return (
    <Select
      id={id}
      value={value ?? ''}
      disabled={disabled}
      className={className}
      aria-label={rest['aria-label']}
      onChange={(event) => onChange(event.target.value || null)}
    >
      <option value="">Sin categoría</option>
      {matching.map((category) => (
        <option key={category.id} value={category.id}>
          {category.name}
        </option>
      ))}
      {others.length > 0 && (
        <optgroup label={kind === 'income' ? 'De gastos' : 'De ingresos'}>
          {others.map((category) => (
            <option key={category.id} value={category.id}>
              {category.name}
            </option>
          ))}
        </optgroup>
      )}
      {archived && (
        <option value={archived.id!}>{archived.name} (archivada)</option>
      )}
    </Select>
  );
}
