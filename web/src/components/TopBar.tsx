import { Plus, Search } from 'lucide-react';
import { Button } from './Button';
import { modKey, shortcut } from '../lib/platform';

interface Props {
  onOpenPalette: () => void;
  onNew: () => void;
}

/** Search-and-jump on the left, "+ Nuevo" on the right: the two things you reach for. */
export function TopBar({ onOpenPalette, onNew }: Props) {
  return (
    <header className="h-14 shrink-0 flex items-center gap-3 px-8">
      <button
        type="button"
        onClick={onOpenPalette}
        data-command-target="palette"
        className="flex-1 max-w-md h-8 flex items-center gap-2 px-3 text-left
          rounded-[var(--radius-control)] bg-field border border-field-line
          text-body text-text-subtle hover:border-line-strong transition-colors"
      >
        <Search size={14} />
        <span className="flex-1">Buscar o ir a…</span>
        <span className="flex gap-1" aria-hidden>
          <span className="keycap">{modKey}</span>
          <span className="keycap">K</span>
        </span>
      </button>

      <div className="flex-1" />

      <Button variant="primary" size="sm" icon={<Plus size={13} />} onClick={onNew}>
        Nuevo
        <span className="ml-1 opacity-70 font-normal" aria-hidden>
          {shortcut('N')}
        </span>
      </Button>
    </header>
  );
}
