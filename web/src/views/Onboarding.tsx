import { useState } from 'react';
import { Check, CreditCard, Landmark } from 'lucide-react';
import { Button } from '../components/Button';
import { Card, Page, PageHeader } from '../components/Card';
import { api, ApiError } from '../lib/api';
import type { Account } from '../lib/types';

interface Props {
  /** Called once the chosen accounts exist, to carry on with the first statement. */
  onCreated: () => void;
  /** An account that is none of the three: the full form. */
  onOther: () => void;
}

interface Preset {
  institution: string;
  name: string;
  kind: Account['kind'];
  hint: string;
}

// The `institution` is what lets a statement find its account by itself.
const PRESETS: Preset[] = [
  {
    institution: 'santander_cta_cte',
    name: 'Santander Cuenta Corriente',
    kind: 'debit',
    hint: 'Cartola en .xlsx',
  },
  {
    institution: 'santander_tc',
    name: 'Santander Tarjeta de Crédito',
    kind: 'credit',
    hint: 'Estado de cuenta en .pdf',
  },
  {
    institution: 'bancoestado_cuentarut',
    name: 'BancoEstado CuentaRUT',
    kind: 'debit',
    hint: 'Cartola en .xlsx',
  },
];

const STEPS = ['Elige tus cuentas', 'Importa una cartola', 'Revisa y confirma'];

/**
 * The first minute with an empty file: say which accounts you have, and Sigma
 * creates them already tied to their bank, so the first statement you drop in
 * knows where it belongs.
 */
export function Onboarding({ onCreated, onOther }: Props) {
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  function toggle(institution: string) {
    setChosen((current) => {
      const next = new Set(current);
      if (!next.delete(institution)) next.add(institution);
      return next;
    });
  }

  async function create() {
    setSaving(true);
    setError('');
    try {
      for (const preset of PRESETS.filter((one) => chosen.has(one.institution))) {
        await api.createAccount({
          id: preset.institution,
          name: preset.name,
          kind: preset.kind,
          institution: preset.institution,
        });
      }
      onCreated();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'No se pudieron crear las cuentas.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <Page>
      <PageHeader title="Bienvenido a Sigma" hint="Tu archivo está vacío. Empecemos en un minuto." />

      <ol className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-text-subtle">
        {STEPS.map((step, index) => (
          <li key={step} className={index === 0 ? 'text-text font-medium' : ''}>
            <span className="tnum">{index + 1}.</span> {step}
          </li>
        ))}
      </ol>

      <Card>
        <h2 className="text-body font-semibold tracking-tight">¿Qué cuentas tienes?</h2>
        <p className="text-xs text-text-subtle mt-0.5">
          Marca las que uses. Después puedes agregar o cambiar las que quieras.
        </p>

        <div role="group" aria-label="Cuentas" className="grid gap-3 mt-4 @2xl:grid-cols-3 sm:grid-cols-3">
          {PRESETS.map((preset) => {
            const on = chosen.has(preset.institution);
            const Icon = preset.kind === 'credit' ? CreditCard : Landmark;
            return (
              <button
                key={preset.institution}
                type="button"
                role="checkbox"
                aria-checked={on}
                onClick={() => toggle(preset.institution)}
                className={`flex items-start gap-3 text-left p-4 rounded-[var(--radius-card)] border
                  transition-colors ${
                    on
                      ? 'border-accent/60 bg-accent-soft'
                      : 'border-line bg-surface hover:border-line-strong hover:bg-surface-hover'
                  }`}
              >
                <span
                  className={`grid place-items-center size-8 rounded-[9px] shrink-0 ${
                    on ? 'bg-accent/15 text-accent' : 'bg-surface-hover text-text-muted'
                  }`}
                >
                  {on ? <Check size={15} /> : <Icon size={15} />}
                </span>
                <span className="min-w-0">
                  <span className="block text-body font-medium">{preset.name}</span>
                  <span className="block text-label text-text-subtle mt-0.5">{preset.hint}</span>
                </span>
              </button>
            );
          })}
        </div>

        {error && (
          <p role="alert" className="mt-4 text-xs text-negative">
            {error}
          </p>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 mt-5 pt-4 border-t border-line">
          <Button variant="ghost" onClick={onOther}>
            Tengo otra cuenta
          </Button>
          <Button
            variant="primary"
            disabled={chosen.size === 0}
            loading={saving}
            onClick={() => void create()}
          >
            {chosen.size === 0
              ? 'Elige al menos una cuenta'
              : `Crear ${chosen.size === 1 ? 'la cuenta' : `las ${chosen.size} cuentas`} e importar`}
          </Button>
        </div>
      </Card>
    </Page>
  );
}
