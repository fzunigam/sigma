import { useEffect, useState, type FormEvent } from 'react';
import { Sparkles } from 'lucide-react';
import { Button } from '../components/Button';
import { CategorySelect } from '../components/CategorySelect';
import { Checkbox, Field, Input, Select } from '../components/Field';
import { Modal } from '../components/Modal';
import { Money } from '../components/Money';
import { api, ApiError } from '../lib/api';
import { shortDate } from '../lib/format';
import type {
  Account,
  Category,
  MovementKind,
  Rule,
  RuleInput,
  RuleMatchField,
  RuleMatchType,
  RuleTestResult,
} from '../lib/types';

interface Props {
  rule?: Rule | null;
  accounts: Account[];
  categories: Category[];
  onClose: () => void;
  onSaved: (message: string) => void;
}

export function ReglaModal({ rule, accounts, categories, onClose, onSaved }: Props) {
  const editing = Boolean(rule);
  const [name, setName] = useState(rule?.name ?? '');
  const [matchField, setMatchField] = useState<RuleMatchField>(
    rule?.match_field ?? 'raw_description',
  );
  const [matchType, setMatchType] = useState<RuleMatchType>(rule?.match_type ?? 'contains');
  const [matchValue, setMatchValue] = useState(rule?.match_value ?? '');
  const [accountId, setAccountId] = useState(rule?.account_id ?? '');
  const [kindFilter, setKindFilter] = useState<'' | MovementKind>(rule?.kind_filter ?? '');
  const [setDescription, setSetDescription] = useState(rule?.set_description ?? '');
  const [setCategoryId, setSetCategoryId] = useState<string | null>(rule?.set_category_id ?? null);
  const [setTransferAccountId, setSetTransferAccountId] = useState(
    rule?.set_transfer_account_id ?? '',
  );
  const [autoConfirm, setAutoConfirm] = useState(rule?.auto_confirm ?? false);
  const [applyNow, setApplyNow] = useState(false);

  const [preview, setPreview] = useState<RuleTestResult | null>(null);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  // Live preview of matching existing movements as the user edits conditions.
  useEffect(() => {
    const trimmed = matchValue.trim();
    if (!trimmed) {
      setPreview(null);
      return;
    }
    const timer = window.setTimeout(() => {
      api
        .testRule({
          match_field: matchField,
          match_type: matchType,
          match_value: trimmed,
          account_id: accountId || null,
          kind_filter: kindFilter || null,
        })
        .then((res) => {
          setPreview(res);
          setError('');
        })
        .catch((caught) => {
          setPreview(null);
          if (caught instanceof ApiError) setError(caught.message);
        });
    }, 220);
    return () => window.clearTimeout(timer);
  }, [matchField, matchType, matchValue, accountId, kindFilter]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError('');
    if (!name.trim()) return setError('Escribe un nombre para la regla.');
    if (!matchValue.trim()) return setError('Escribe el texto a buscar.');

    const payload: RuleInput = {
      name: name.trim(),
      match_field: matchField,
      match_type: matchType,
      match_value: matchValue.trim(),
      account_id: accountId || null,
      kind_filter: kindFilter || null,
      set_description: setDescription.trim() || null,
      set_category_id: setTransferAccountId ? null : setCategoryId,
      set_transfer_account_id: setTransferAccountId || null,
      auto_confirm: autoConfirm,
    };

    setSaving(true);
    try {
      const saved = rule
        ? await api.updateRule(rule.id, payload)
        : await api.createRule(payload);
      if (applyNow) {
        const res = await api.applyRule(saved.id);
        const total = res.updated + res.converted_to_transfers;
        onSaved(
          editing
            ? `Regla guardada y aplicada a ${total} movimientos.`
            : `Regla creada y aplicada a ${total} movimientos.`,
        );
      } else {
        onSaved(editing ? 'Regla actualizada.' : 'Regla creada.');
      }
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'No se pudo guardar la regla.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      title={editing ? 'Editar regla' : 'Nueva regla'}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Cancelar</Button>
          <Button variant="primary" loading={saving} onClick={submit}>
            {editing ? 'Guardar cambios' : 'Crear regla'}
          </Button>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4">
        <Field label="Nombre" htmlFor="rule-name">
          <Input
            id="rule-name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Ej: Copec, Pago tarjeta, Supermercado"
          />
        </Field>

        <div className="grid grid-cols-2 gap-3">
          <Field label="Condición" htmlFor="rule-type">
            <Select
              id="rule-type"
              value={matchType}
              onChange={(e) => setMatchType(e.target.value as RuleMatchType)}
            >
              <option value="contains">Contiene</option>
              <option value="starts_with">Empieza con</option>
              <option value="exact">Es exactamente</option>
              <option value="regex">Expresión regular</option>
            </Select>
          </Field>
          <Field label="Campo" htmlFor="rule-field">
            <Select
              id="rule-field"
              value={matchField}
              onChange={(e) => setMatchField(e.target.value as RuleMatchField)}
            >
              <option value="raw_description">Texto original del banco</option>
              <option value="description">Descripción actual</option>
            </Select>
          </Field>
        </div>

        <Field label="Texto a buscar" htmlFor="rule-value">
          <Input
            id="rule-value"
            value={matchValue}
            onChange={(e) => setMatchValue(e.target.value)}
            placeholder="Ej: COMPRA QR COPEC"
          />
        </Field>

        <div className="grid grid-cols-2 gap-3">
          <Field label="Solo en cuenta" htmlFor="rule-acc" hint="Opcional.">
            <Select id="rule-acc" value={accountId} onChange={(e) => setAccountId(e.target.value)}>
              <option value="">Cualquier cuenta</option>
              {accounts.map((acc) => (
                <option key={acc.id} value={acc.id}>
                  {acc.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Solo tipo" htmlFor="rule-kind" hint="Opcional.">
            <Select
              id="rule-kind"
              value={kindFilter}
              onChange={(e) => setKindFilter(e.target.value as '' | MovementKind)}
            >
              <option value="">Gastos e ingresos</option>
              <option value="expense">Solo gastos</option>
              <option value="income">Solo ingresos</option>
            </Select>
          </Field>
        </div>

        <div className="pt-2 border-t border-line space-y-3">
          <p className="eyebrow">Acciones al coincidir</p>

          <Field label="Renombrar descripción" htmlFor="rule-desc" hint="Opcional.">
            <Input
              id="rule-desc"
              value={setDescription}
              onChange={(e) => setSetDescription(e.target.value)}
              placeholder="Ej: Copec"
            />
          </Field>

          {!setTransferAccountId && (
            <Field label="Asignar categoría" htmlFor="rule-cat">
              <CategorySelect
                id="rule-cat"
                value={setCategoryId}
                onChange={setSetCategoryId}
                categories={categories}
                kind={kindFilter || 'expense'}
              />
            </Field>
          )}

          <Field
            label="Convertir en traspaso hacia"
            htmlFor="rule-trf"
            hint="Úsalo para pagos de tarjeta o transferencias entre tus cuentas."
          >
            <Select
              id="rule-trf"
              value={setTransferAccountId}
              onChange={(e) => setSetTransferAccountId(e.target.value)}
            >
              <option value="">No convertir en traspaso</option>
              {accounts
                .filter((acc) => acc.id !== accountId)
                .map((acc) => (
                  <option key={acc.id} value={acc.id}>
                    {acc.name}
                  </option>
                ))}
            </Select>
          </Field>

          <Checkbox
            id="rule-autoconfirm"
            checked={autoConfirm}
            onChange={setAutoConfirm}
            label="Confirmar automáticamente al importar (salta «Por revisar»)"
          />
        </div>

        {preview && (
          <div className="rounded-[var(--radius-control)] bg-field border border-field-line p-3 space-y-2">
            <div className="flex items-center justify-between text-label">
              <span className="inline-flex items-center gap-1.5 font-medium text-text">
                <Sparkles size={12} className="text-accent" />
                Coincide con {preview.count}{' '}
                {preview.count === 1 ? 'movimiento existente' : 'movimientos existentes'}
              </span>
            </div>
            {preview.sample.slice(0, 3).map((item) => (
              <div key={item.id} className="flex items-center justify-between gap-2 text-label text-text-muted">
                <span className="truncate">
                  {shortDate(item.date)} · {item.raw_description || item.description}
                </span>
                <Money
                  amount={item.kind === 'expense' ? -item.amount : item.amount}
                  tone="auto"
                  signed
                  className="shrink-0"
                />
              </div>
            ))}
            {preview.count > 0 && (
              <div className="pt-1 border-t border-line">
                <Checkbox
                  id="rule-apply-now"
                  checked={applyNow}
                  onChange={setApplyNow}
                  label={`Aplicar también a los ${preview.count} movimientos existentes`}
                />
              </div>
            )}
          </div>
        )}

        {error && <p className="text-xs text-negative">{error}</p>}
      </form>
    </Modal>
  );
}
