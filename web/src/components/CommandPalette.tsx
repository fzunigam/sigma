import { useEffect, useState } from 'react';
import { Command } from 'cmdk';
import {
  ArrowLeftRight,
  BarChart3,
  Folder,
  HandCoins,
  LayoutGrid,
  Moon,
  Keyboard,
  Plus,
  ReceiptText,
  Repeat,
  Scale,
  Search,
  Settings,
  Sparkles,
  Sun,
  Tag,
  Upload,
  Wallet,
} from 'lucide-react';
import { CategoryDot } from './CategoryDot';
import type { View } from './Sidebar';
import type { Account, Category } from '../lib/types';

export interface PaletteActions {
  go: (view: View) => void;
  filterAccount: (id: string) => void;
  filterCategory: (id: string) => void;
  search: (text: string) => void;
  newMovement: (kind: 'expense' | 'income' | 'transfer') => void;
  manageCategories: () => void;
  toggleTheme: () => void;
  showShortcuts: () => void;
}

interface Props {
  accounts: Account[];
  categories: Category[];
  theme: 'dark' | 'light';
  actions: PaletteActions;
  onClose: () => void;
}

/** Lowercase and drop accents, so "categoria" finds "Categoría". */
function fold(text: string): string {
  return text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
}

function filter(value: string, search: string, keywords?: string[]): number {
  const haystack = fold(`${value} ${(keywords ?? []).join(' ')}`);
  const needle = fold(search).trim();
  if (!needle) return 1;
  return needle.split(/\s+/).every((word) => haystack.includes(word)) ? 1 : 0;
}

/** ⌘K: jump to a view, filter by account or category, or start a new movement. */
export function CommandPalette({ accounts, categories, theme, actions, onClose }: Props) {
  const [query, setQuery] = useState('');
  const run = (action: () => void) => () => {
    onClose();
    action();
  };

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        onClose();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      // Back to where the person was typing or selecting.
      if (opener && opener !== document.body && document.contains(opener)) opener.focus();
    };
  }, [onClose]);

  const item = `flex items-center gap-2.5 h-9 px-3 mx-2 rounded-[8px] text-body text-text-muted
    cursor-default data-[selected=true]:bg-surface-hover data-[selected=true]:text-text`;
  const heading = `[&_[cmdk-group-heading]]:eyebrow [&_[cmdk-group-heading]]:px-5
    [&_[cmdk-group-heading]]:pt-3 [&_[cmdk-group-heading]]:pb-1`;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-[14vh] px-6
        bg-black/50 backdrop-blur-[3px] animate-fade"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <Command
        role="dialog"
        aria-modal="true"
        aria-label="Buscar o ir a"
        filter={filter}
        loop
        className="w-full max-w-xl bg-surface-raised border border-line-strong
          rounded-[var(--radius-panel)] shadow-[var(--shadow-float)] animate-pop overflow-hidden"
      >
        <div className="flex items-center gap-2.5 px-5 h-12 border-b border-line">
          <Search size={15} className="text-text-subtle shrink-0" />
          <Command.Input
            autoFocus
            style={{ outline: 'none' }}
            placeholder="Buscar movimientos, cuentas, categorías o acciones…"
            onValueChange={setQuery}
            className="flex-1 bg-transparent outline-none text-sm text-text
              placeholder:text-text-subtle"
          />
          <span className="keycap">esc</span>
        </div>

        <Command.List className="max-h-[52vh] overflow-y-auto py-2">
          <Command.Empty className="px-5 py-8 text-center text-xs text-text-subtle">
            Nada coincide.
          </Command.Empty>

          <Command.Group heading="Ir a" className={heading}>
            <Command.Item className={item} value="Resumen" onSelect={run(() => actions.go('resumen'))}>
              <LayoutGrid size={14} /> Resumen
            </Command.Item>
            <Command.Item className={item} value="Movimientos" onSelect={run(() => actions.go('movimientos'))}>
              <ArrowLeftRight size={14} /> Movimientos
            </Command.Item>
            <Command.Item className={item} value="Cuentas" onSelect={run(() => actions.go('cuentas'))}>
              <Wallet size={14} /> Cuentas
            </Command.Item>
            <Command.Item className={item} value="Reportes" keywords={['gráficos', 'categorías', 'comercios', 'exportar', 'csv', 'ahorro']} onSelect={run(() => actions.go('reportes'))}>
              <BarChart3 size={14} /> Reportes
            </Command.Item>
            <Command.Item className={item} value="Rendiciones" keywords={['rendir', 'devolución', 'reembolso', 'por rendir']} onSelect={run(() => actions.go('rendiciones'))}>
              <ReceiptText size={14} /> Rendiciones
            </Command.Item>
            <Command.Item className={item} value="Me deben" keywords={['deudas', 'préstamos', 'prestar', 'cobrar', 'personas']} onSelect={run(() => actions.go('deudas'))}>
              <HandCoins size={14} /> Me deben
            </Command.Item>
            <Command.Item className={item} value="Conciliar cuenta" keywords={['cuadrar', 'saldo', 'banco', 'cierre']} onSelect={run(() => actions.go('cuentas'))}>
              <Scale size={14} /> Conciliar una cuenta
            </Command.Item>
            <Command.Item className={item} value="Importar cartolas" keywords={['xlsx', 'pdf', 'csv', 'banco']} onSelect={run(() => actions.go('importar'))}>
              <Upload size={14} /> Importar
            </Command.Item>
            <Command.Item className={item} value="Reglas automáticas" keywords={['automatizar', 'categorizar']} onSelect={run(() => actions.go('reglas'))}>
              <Sparkles size={14} /> Reglas
            </Command.Item>
            <Command.Item className={item} value="Gastos recurrentes" keywords={['suscripciones', 'cobros', 'mensual', 'fijos']} onSelect={run(() => actions.go('recurrentes'))}>
              <Repeat size={14} /> Recurrentes
            </Command.Item>
            <Command.Item className={item} value="Ajustes" onSelect={run(() => actions.go('ajustes'))}>
              <Settings size={14} /> Ajustes
            </Command.Item>
          </Command.Group>

          <Command.Group heading="Nuevo" className={heading}>
            <Command.Item className={item} value="Nuevo gasto" keywords={['registrar', 'agregar']} onSelect={run(() => actions.newMovement('expense'))}>
              <Plus size={14} /> Nuevo gasto
            </Command.Item>
            <Command.Item className={item} value="Nuevo ingreso" keywords={['registrar', 'agregar']} onSelect={run(() => actions.newMovement('income'))}>
              <Plus size={14} /> Nuevo ingreso
            </Command.Item>
            <Command.Item className={item} value="Nuevo traspaso" keywords={['transferencia', 'pago tarjeta']} onSelect={run(() => actions.newMovement('transfer'))}>
              <Plus size={14} /> Nuevo traspaso
            </Command.Item>
          </Command.Group>

          {accounts.length > 0 && (
            <Command.Group heading="Ver movimientos de una cuenta" className={heading}>
              {accounts.map((account) => (
                <Command.Item
                  key={account.id}
                  className={item}
                  value={`Cuenta ${account.name}`}
                  onSelect={run(() => actions.filterAccount(account.id))}
                >
                  <Wallet size={14} /> {account.name}
                </Command.Item>
              ))}
            </Command.Group>
          )}

          {categories.length > 0 && (
            <Command.Group heading="Ver movimientos de una categoría" className={heading}>
              {categories.map((category) => (
                <Command.Item
                  key={category.id}
                  className={item}
                  value={`Categoría ${category.name}`}
                  onSelect={run(() => actions.filterCategory(category.id))}
                >
                  <span className="grid place-items-center size-3.5">
                    <CategoryDot color={category.color} size={9} />
                  </span>
                  {category.name}
                </Command.Item>
              ))}
            </Command.Group>
          )}

          <Command.Group heading="Otras acciones" className={heading}>
            <Command.Item className={item} value="Gestionar categorías" keywords={['crear', 'editar', 'archivar']} onSelect={run(actions.manageCategories)}>
              <Tag size={14} /> Gestionar categorías
            </Command.Item>
            <Command.Item className={item} value="Atajos de teclado" keywords={['teclas', 'ayuda', 'combinaciones']} onSelect={run(actions.showShortcuts)}>
              <Keyboard size={14} /> Atajos de teclado
            </Command.Item>
            <Command.Item className={item} value={theme === 'dark' ? 'Usar tema claro' : 'Usar tema oscuro'} keywords={['apariencia', 'modo']} onSelect={run(actions.toggleTheme)}>
              {theme === 'dark' ? <Sun size={14} /> : <Moon size={14} />}
              {theme === 'dark' ? 'Usar tema claro' : 'Usar tema oscuro'}
            </Command.Item>
          </Command.Group>

          {query.trim() && (
            <Command.Group heading="Buscar" className={heading}>
              <Command.Item
                forceMount
                className={item}
                value="__buscar__"
                onSelect={run(() => actions.search(query.trim()))}
              >
                <Folder size={14} /> Buscar “{query.trim()}” en los movimientos
              </Command.Item>
            </Command.Group>
          )}
        </Command.List>
      </Command>
    </div>
  );
}
