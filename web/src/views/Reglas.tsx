import { useState } from 'react';
import {
  ArrowDown,
  ArrowRight,
  ArrowUp,
  Check,
  Pencil,
  Play,
  Plus,
  Trash2,
} from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { Button } from '../components/Button';
import { Card, Page, PageHeader } from '../components/Card';
import { CategoryDot } from '../components/CategoryDot';
import { EmptyState } from '../components/EmptyState';
import { ReglaModal } from './ReglaModal';
import { api, ApiError } from '../lib/api';
import { invalidateMoney, invalidateRules, useRules } from '../lib/queries';
import type { Account, Category, Rule, RuleMatchType } from '../lib/types';
import type { Notify } from './CuentaModales';

interface Props {
  accounts: Account[];
  categories: Category[];
  notify: Notify;
}

const MATCH_LABEL: Record<RuleMatchType, string> = {
  contains: 'contiene',
  starts_with: 'empieza con',
  exact: 'es',
  regex: 'regex',
};

export function Reglas({ accounts, categories, notify }: Props) {
  const client = useQueryClient();
  const rulesQuery = useRules(true);
  const rules = rulesQuery.data ?? [];

  const [editing, setEditing] = useState<Rule | null | 'new'>(null);
  const [applyingId, setApplyingId] = useState<string | null>(null);

  async function toggleEnabled(rule: Rule) {
    try {
      await api.updateRule(rule.id, { enabled: !rule.enabled });
      invalidateRules(client);
    } catch (caught) {
      notify.error(caught instanceof ApiError ? caught.message : 'No se pudo actualizar la regla.');
    }
  }

  async function move(index: number, delta: -1 | 1) {
    const target = index + delta;
    if (target < 0 || target >= rules.length) return;
    const current = rules[index];
    const other = rules[target];
    // Assign deterministic ascending priorities based on swapped order.
    const nextOrder = [...rules];
    [nextOrder[index], nextOrder[target]] = [other, current];
    try {
      await Promise.all(
        nextOrder.map((r, idx) => api.updateRule(r.id, { priority: (idx + 1) * 10 })),
      );
      invalidateRules(client);
    } catch (caught) {
      notify.error(caught instanceof ApiError ? caught.message : 'No se pudo cambiar el orden.');
    }
  }

  async function applyRetro(rule: Rule) {
    setApplyingId(rule.id);
    try {
      const res = await api.applyRule(rule.id);
      invalidateMoney(client);
      const total = res.updated + res.converted_to_transfers;
      if (total === 0) notify.success('No hubo movimientos existentes que actualizar.');
      else notify.success(`Regla aplicada a ${total} movimientos.`);
    } catch (caught) {
      notify.error(caught instanceof ApiError ? caught.message : 'No se pudo aplicar la regla.');
    } finally {
      setApplyingId(null);
    }
  }

  async function remove(rule: Rule) {
    try {
      await api.deleteRule(rule.id);
      invalidateRules(client);
      notify.success('Regla eliminada.');
    } catch (caught) {
      notify.error(caught instanceof ApiError ? caught.message : 'No se pudo eliminar la regla.');
    }
  }

  return (
    <Page>
      <PageHeader
        title="Reglas automáticas"
        hint="Se evalúan en orden de arriba hacia abajo al importar cartolas. La primera coincidencia gana."
        action={
          <Button variant="primary" icon={<Plus size={14} />} onClick={() => setEditing('new')}>
            Nueva regla
          </Button>
        }
      />

      {rules.length === 0 ? (
        <Card>
          <EmptyState
            title="Aún no tienes reglas"
            hint="Crea una regla para limpiar nombres de comercios, asignar categorías o detectar pagos de tarjeta automáticamente."
            action={
              <Button variant="primary" icon={<Plus size={14} />} onClick={() => setEditing('new')}>
                Crear primera regla
              </Button>
            }
          />
        </Card>
      ) : (
        <Card padded={false} className="divide-y divide-line overflow-hidden">
          {rules.map((rule, index) => (
            <div
              key={rule.id}
              className={`flex items-center gap-3 px-4 py-3 transition-opacity ${
                rule.enabled ? '' : 'opacity-50'
              }`}
            >
              <div className="flex flex-col gap-0.5 shrink-0">
                <button
                  type="button"
                  disabled={index === 0}
                  aria-label="Subir prioridad"
                  onClick={() => void move(index, -1)}
                  className="p-0.5 text-text-subtle hover:text-text disabled:opacity-25"
                >
                  <ArrowUp size={12} />
                </button>
                <button
                  type="button"
                  disabled={index === rules.length - 1}
                  aria-label="Bajar prioridad"
                  onClick={() => void move(index, 1)}
                  className="p-0.5 text-text-subtle hover:text-text disabled:opacity-25"
                >
                  <ArrowDown size={12} />
                </button>
              </div>

              <button
                type="button"
                role="switch"
                aria-checked={rule.enabled}
                aria-label={rule.enabled ? `Desactivar ${rule.name}` : `Activar ${rule.name}`}
                onClick={() => void toggleEnabled(rule)}
                className={`w-8 h-4.5 rounded-full transition-colors relative shrink-0 ${
                  rule.enabled ? 'bg-accent' : 'bg-line-strong'
                }`}
              >
                <span
                  className={`block size-3.5 rounded-full bg-white transition-transform absolute top-0.5 ${
                    rule.enabled ? 'translate-x-4' : 'translate-x-0.5'
                  }`}
                />
              </button>

              <div className="flex-1 min-w-0 space-y-0.5">
                <div className="flex items-center gap-2">
                  <p className="text-body font-medium text-text truncate">{rule.name}</p>
                  {rule.auto_confirm && (
                    <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-surface-hover text-label text-text-muted">
                      <Check size={10} /> Auto-confirmar
                    </span>
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-label text-text-subtle">
                  <span>
                    Si {MATCH_LABEL[rule.match_type]}{' '}
                    <code className="px-1 py-0.5 rounded bg-field text-text">
                      {rule.match_value}
                    </code>
                  </span>
                  {rule.account_name && <span>en {rule.account_name}</span>}
                  <span>→</span>
                  {rule.set_description && (
                    <span className="text-text-muted">«{rule.set_description}»</span>
                  )}
                  {rule.category_name && rule.category_color && (
                    <span className="inline-flex items-center gap-1 text-text-muted">
                      <CategoryDot color={rule.category_color} size={7} /> {rule.category_name}
                    </span>
                  )}
                  {rule.transfer_account_name && (
                    <span className="inline-flex items-center gap-1 text-text-muted">
                      <ArrowRight size={11} /> Traspaso a {rule.transfer_account_name}
                    </span>
                  )}
                </div>
              </div>

              <div className="flex items-center gap-1 shrink-0">
                <Button
                  size="sm"
                  variant="ghost"
                  icon={<Play size={12} />}
                  loading={applyingId === rule.id}
                  onClick={() => void applyRetro(rule)}
                  title="Aplicar a movimientos existentes"
                >
                  Aplicar
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  icon={<Pencil size={12} />}
                  aria-label={`Editar ${rule.name}`}
                  onClick={() => setEditing(rule)}
                />
                <Button
                  size="sm"
                  variant="ghost"
                  icon={<Trash2 size={12} />}
                  aria-label={`Eliminar ${rule.name}`}
                  onClick={() => void remove(rule)}
                />
              </div>
            </div>
          ))}
        </Card>
      )}

      {editing !== null && (
        <ReglaModal
          rule={editing === 'new' ? null : editing}
          accounts={accounts}
          categories={categories}
          onClose={() => setEditing(null)}
          onSaved={(message) => {
            setEditing(null);
            invalidateRules(client);
            invalidateMoney(client);
            notify.success(message);
          }}
        />
      )}
    </Page>
  );
}
