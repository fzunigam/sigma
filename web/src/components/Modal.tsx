import { useEffect, useLayoutEffect, useRef, type ReactNode } from 'react';
import { X } from 'lucide-react';

// Where the last click landed, so a dialog can grow out of the control that opened it.
let lastPointer: { x: number; y: number } | null = null;
document.addEventListener(
  'pointerdown',
  (event) => {
    lastPointer = { x: event.clientX, y: event.clientY };
  },
  true,
);

const WIDTHS = { sm: 'max-w-sm', md: 'max-w-lg', lg: 'max-w-2xl' } as const;

interface Props {
  title: string;
  hint?: string;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
  width?: 'sm' | 'md' | 'lg';
}

export function Modal({ title, hint, onClose, children, footer, width = 'sm' }: Props) {
  const panel = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const element = panel.current;
    if (!element || !lastPointer) return;
    const box = element.getBoundingClientRect();
    element.style.transformOrigin = `${lastPointer.x - box.left}px ${lastPointer.y - box.top}px`;
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKeyDown);
    // Move focus into the dialog so Tab stays inside it and Escape works at once.
    // The first field, not the close button that precedes it in the markup.
    const first =
      panel.current?.querySelector<HTMLElement>('[data-autofocus], input, select, textarea') ??
      panel.current?.querySelector<HTMLElement>('button');
    first?.focus();
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-6
        bg-black/50 backdrop-blur-[3px] animate-fade"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={`w-full ${WIDTHS[width]} bg-surface
          border border-line-strong rounded-[var(--radius-card)]
          shadow-[var(--shadow-float)] animate-pop`}
      >
        <header className="flex items-start justify-between gap-4 p-6 pb-0">
          <div>
            <h2 className="text-sm font-semibold tracking-tight">{title}</h2>
            {hint && <p className="text-xs text-text-subtle mt-1">{hint}</p>}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Cerrar"
            className="text-text-subtle hover:text-text transition-colors -mt-1 -mr-1 p-1"
          >
            <X size={15} />
          </button>
        </header>

        <div className="p-6">{children}</div>

        {footer && (
          <footer className="flex justify-end gap-2 px-6 py-4 border-t border-line">
            {footer}
          </footer>
        )}
      </div>
    </div>
  );
}
