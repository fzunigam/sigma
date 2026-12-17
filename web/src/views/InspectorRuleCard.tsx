import { useEffect, useState } from 'react';
import { Sparkles, X } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { Button } from '../components/Button';
import { Checkbox } from '../components/Field';
import { api, ApiError } from '../lib/api';
import { invalidateMoney, invalidateRules, useRules } from '../lib/queries';
import type { Activity } from '../lib/types';

interface Props {
  item: Activity;
  categoryId: string | null;
  categoryName: string | null;
  description: string;
}

/**
 * Extract a clean merchant keyword from a bank statement line (e.g.
 * "COMPRA QR COPEC ESTACION CENTRAL" -> "COPEC").
 */
function extractPattern(raw: string): string {
  const cleaned = raw
    .replace(/^(COMPRA\s+(?:QR|REDCOMPRA|NACIONAL|INTERNACIONAL)?\s*)/i, '')
    .trim();
  const words = cleaned.split(/\s+/).filter((w) => w.length >= 2 && !/^\d+$/.test(w));
  return words.slice(0, 2).join(' ') || raw.trim();
}

/**
 * Smart suggestion card shown inside the Movement Inspector once a movement has
 * a category, offering to create an automatic rule and apply it retroactively.
 */
export function InspectorRuleCard({ item, categoryId, categoryName, description }: Props) {
  const client = useQueryClient();
  const rules = useRules(true).data ?? [];
  const [dismissedId, setDismissedId] = useState<string | null>(null);
  const [matchCount, setMatchCount] = useState<number>(0);
  const [applyRetro, setApplyRetro] = useState(true);
  const [saving, setSaving] = useState(false);
  const [doneMessage, setDoneMessage] = useState('');
  const [error, setError] = useState('');

  const sourceText = item.raw_description || item.description;
  const pattern = extractPattern(sourceText);

  useEffect(() => {
    setDoneMessage('');
    setError('');
    setApplyRetro(true);
  }, [item.id, categoryId]);

  const alreadyCovered = rules.some(
    (r) =>
      r.enabled &&
      r.match_value &&
      sourceText.toLowerCase().includes(r.match_value.toLowerCase()),
  );

  useEffect(() => {
    if (item.record !== 'movement' || !categoryId || !pattern || alreadyCovered) {
      setMatchCount(0);
      return;
    }
    let active = true;
    api
      .testRule({ match_field: 'raw_description', match_type: 'contains', match_value: pattern })
      .then((res) => {
        if (active) setMatchCount(res.count);
      })
      .catch(() => {
        if (active) setMatchCount(0);
      });
    return () => {
      active = false;
    };
  }, [item.id, item.record, categoryId, pattern, alreadyCovered]);

  if (
    item.record !== 'movement' ||
    !categoryId ||
    !categoryName ||
    !pattern ||
    alreadyCovered ||
    dismissedId === item.id
  ) {
    return null;
  }

  async function createRule() {
    setSaving(true);
    setError('');
    try {
      const rule = await api.createRule({
        name: description || pattern,
        match_field: 'raw_description',
        match_type: 'contains',
        match_value: pattern,
        set_description: description && description !== item.raw_description ? description : null,
        set_category_id: categoryId,
        auto_confirm: false,
      });
      if (applyRetro && matchCount > 0) {
        const applied = await api.applyRule(rule.id);
        setDoneMessage(`Regla creada y aplicada a ${applied.updated} movimientos.`);
      } else {
        setDoneMessage('Regla creada para futuros movimientos.');
      }
      invalidateRules(client);
      invalidateMoney(client);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'No se pudo crear la regla.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="rounded-[var(--radius-control)] border border-line-strong bg-field p-3 space-y-2.5">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-start gap-2 min-w-0">
          <Sparkles size={14} className="text-accent shrink-0 mt-0.5" />
          <p className="text-xs text-text leading-snug">
            ¿Categorizar futuros movimientos de <strong className="font-medium">«{pattern}»</strong>{' '}
            como <strong className="font-medium">{categoryName}</strong>?
          </p>
        </div>
        <button
          type="button"
          aria-label="Descartar sugerencia"
          onClick={() => setDismissedId(item.id)}
          className="text-text-subtle hover:text-text shrink-0"
        >
          <X size={13} />
        </button>
      </div>

      {doneMessage ? (
        <p className="text-label text-accent">{doneMessage}</p>
      ) : (
        <>
          {matchCount > 1 && (
            <Checkbox
              id={`insp-rule-retro-${item.id}`}
              checked={applyRetro}
              onChange={setApplyRetro}
              label={`Aplicar también a los ${matchCount} movimientos existentes que coinciden`}
            />
          )}
          {error && <p className="text-label text-negative">{error}</p>}
          <Button size="sm" variant="primary" loading={saving} onClick={() => void createRule()}>
            Crear regla
          </Button>
        </>
      )}
    </div>
  );
}
