import { useState, type FormEvent } from 'react';
import { Archive, Plus, RotateCcw } from 'lucide-react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Card, SectionHeader } from '../components/Card';
import { Button } from '../components/Button';
import { CATEGORY_COLORS, CategoryDot, COLOR_NAMES } from '../components/CategoryDot';
import { EmptyState } from '../components/EmptyState';
import { Field, Input, Segmented } from '../components/Field';
import { Modal } from '../components/Modal';
import { api, ApiError } from '../lib/api';
import { invalidateCategories, keys } from '../lib/queries';
import type { Category, CategoryColor, CategoryKind } from '../lib/types';

type Notify = { success: (text: string) => void; error: (text: string) => void };

const KIND_LABEL: Record<CategoryKind, string> = {
  expense: 'Gastos',
  income: 'Ingresos',
  both: 'Ambos',
};

/**
 * Categories are optional and flat: a name, a tone and whether they file
 * expenses, income or both. Archiving keeps them on the movements that already
 * use them, so a past month never changes its look.
 */
export function CategoriasCard({ notify }: { notify: Notify }) {
  const client = useQueryClient();
  const [editing, setEditing] = useState<Category | 'new' | null>(null);
  const [showArchived, setShowArchived] = useState(false);

  const all = useQuery({ queryKey: [...keys.categories, 'all'], queryFn: () => api.categories(true) });
  const active = (all.data ?? []).filter((category) => !category.deleted_at);
  const archived = (all.data ?? []).filter((category) => category.deleted_at);

  async function restore(category: Category) {
    try {
      await api.restoreCategory(category.id);
      invalidateCategories(client);
      notify.success('Categoría restaurada.');
    } catch (caught) {
      notify.error(caught instanceof ApiError ? caught.message : 'No se pudo restaurar.');
    }
  }

  return (
    <Card padded={false}>
      <div data-command-target="categories" tabIndex={-1} className="outline-none">
        <SectionHeader
          title="Categorías"
          hint="Opcionales: sirven para ver en qué se va la plata."
          className="p-6 pb-4"
          action={
            <Button size="sm" icon={<Plus size={12} />} onClick={() => setEditing('new')}>
              Nueva categoría
            </Button>
          }
        />
      </div>

      {active.length === 0 ? (
        <EmptyState compact title="Todavía no tienes categorías" hint="Crea la primera con el botón de arriba." />
      ) : (
        <ul className="divide-y divide-line border-t border-line">
          {active.map((category) => (
            <li key={category.id}>
              <button
                type="button"
                onClick={() => setEditing(category)}
                className="flex items-center gap-3 w-full h-[46px] px-6 text-left
                  hover:bg-surface-hover transition-colors"
              >
                <CategoryDot color={category.color} size={10} />
                <span className="flex-1 text-body font-medium truncate">{category.name}</span>
                <span className="text-label text-text-subtle">{KIND_LABEL[category.kind]}</span>
                <span className="w-24 text-right text-label text-text-subtle tnum">
                  {category.usage} {category.usage === 1 ? 'movimiento' : 'movimientos'}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}

      {archived.length > 0 && (
        <div className="border-t border-line px-6 py-3">
          <button
            type="button"
            onClick={() => setShowArchived((open) => !open)}
            className="text-xs text-text-subtle hover:text-text transition-colors"
          >
            {showArchived ? 'Ocultar' : 'Ver'} archivadas ({archived.length})
          </button>
          {showArchived && (
            <ul className="mt-2 space-y-1">
              {archived.map((category) => (
                <li key={category.id} className="flex items-center gap-3 h-8">
                  <CategoryDot color={category.color} />
                  <span className="flex-1 text-xs text-text-muted truncate">{category.name}</span>
                  <button
                    type="button"
                    onClick={() => restore(category)}
                    className="inline-flex items-center gap-1 text-xs text-text-subtle
                      hover:text-accent transition-colors"
                  >
                    <RotateCcw size={11} /> Restaurar
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {editing && (
        <CategoriaModal
          category={editing === 'new' ? null : editing}
          onClose={() => setEditing(null)}
          onDone={(message) => {
            setEditing(null);
            invalidateCategories(client);
            notify.success(message);
          }}
        />
      )}
    </Card>
  );
}

function CategoriaModal({
  category,
  onClose,
  onDone,
}: {
  category: Category | null;
  onClose: () => void;
  onDone: (message: string) => void;
}) {
  const [name, setName] = useState(category?.name ?? '');
  const [kind, setKind] = useState<CategoryKind>(category?.kind ?? 'expense');
  const [color, setColor] = useState<CategoryColor>(category?.color ?? 'slate');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError('');
    if (!name.trim()) return setError('Escribe un nombre.');
    setSaving(true);
    try {
      if (category) {
        await api.updateCategory(category.id, { name: name.trim(), kind, color });
        onDone('Categoría actualizada.');
      } else {
        await api.createCategory({ name: name.trim(), kind, color });
        onDone('Categoría creada.');
      }
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'No se pudo guardar.');
      setSaving(false);
    }
  }

  async function archive() {
    if (!category) return;
    try {
      await api.archiveCategory(category.id);
      onDone('Categoría archivada.');
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'No se pudo archivar.');
    }
  }

  return (
    <Modal
      title={category ? 'Editar categoría' : 'Nueva categoría'}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Cancelar</Button>
          <Button variant="primary" loading={saving} onClick={submit}>
            {category ? 'Guardar' : 'Crear'}
          </Button>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4">
        <Field label="Nombre" htmlFor="categoria-nombre">
          <Input
            id="categoria-nombre"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Supermercado"
            maxLength={40}
          />
        </Field>

        <Field label="Para" htmlFor="categoria-tipo">
          <Segmented
            ariaLabel="Para qué movimientos"
            value={kind}
            onChange={setKind}
            options={(Object.keys(KIND_LABEL) as CategoryKind[]).map((value) => ({
              value,
              label: KIND_LABEL[value],
            }))}
          />
        </Field>

        <Field label="Color" htmlFor="categoria-color">
          <div role="radiogroup" aria-label="Color" className="grid grid-cols-6 gap-2 w-fit">
            {CATEGORY_COLORS.map((value) => (
              <button
                key={value}
                type="button"
                role="radio"
                aria-checked={color === value}
                aria-label={COLOR_NAMES[value]}
                title={COLOR_NAMES[value]}
                onClick={() => setColor(value)}
                className={`grid place-items-center size-8 rounded-full border transition-all
                  ${color === value ? 'border-text scale-105' : 'border-line hover:border-line-strong'}`}
              >
                <CategoryDot color={value} size={16} />
              </button>
            ))}
          </div>
        </Field>

        {error && <p className="text-xs text-negative">{error}</p>}
        {category && (
          <div className="pt-3 border-t border-line">
            <button
              type="button"
              onClick={archive}
              className="inline-flex items-center gap-1.5 text-xs text-text-subtle
                hover:text-text transition-colors"
            >
              <Archive size={12} /> Archivar esta categoría
            </button>
            <p className="text-label text-text-subtle mt-1">
              Los {category.usage} movimientos que la usan la conservan.
            </p>
          </div>
        )}
        <button type="submit" className="sr-only" tabIndex={-1}>
          Guardar
        </button>
      </form>
    </Modal>
  );
}
