import { useEffect, useLayoutEffect, useRef, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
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

  // The latest `onClose`, so a parent that passes a new function on every render
  // does not make the dialog grab the focus again.
  const close = useRef(onClose);
  close.current = onClose;

  useEffect(() => {
    const element = panel.current;
    if (!element) return;
    const opener = document.activeElement as HTMLElement | null;

    const onKeyDown = (event: KeyboardEvent) => {
      // With one dialog on top of another, only the top one answers.
      const open = document.querySelectorAll('[role="dialog"]');
      if (open[open.length - 1] !== element) return;

      if (event.key === 'Escape') {
        event.stopPropagation();
        close.current();
      } else if (event.key === 'Tab') {
        trapTab(event, element);
      }
    };
    document.addEventListener('keydown', onKeyDown);

    // Move focus into the dialog: the first field, not the close button that
    // precedes it in the markup.
    const first =
      element.querySelector<HTMLElement>('[data-autofocus], input, select, textarea') ??
      element.querySelector<HTMLElement>('button');
    first?.focus();

    return () => {
      document.removeEventListener('keydown', onKeyDown);
      // Back to where the person was, so the keyboard does not start over.
      if (opener && document.contains(opener)) opener.focus();
    };
  }, []);

  // Rendered on <body>: an ancestor with a transform (the views' entrance
  // animation) would otherwise trap `fixed` inside the card that opened it.
  return createPortal(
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
      </div>,
    document.body,
  );
}

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/** Keeps Tab and Shift+Tab cycling inside the dialog instead of reaching the page behind. */
function trapTab(event: KeyboardEvent, container: HTMLElement): void {
  const items = [...container.querySelectorAll<HTMLElement>(FOCUSABLE)].filter(
    (item) => item.offsetParent !== null,
  );
  if (items.length === 0) return;
  const first = items[0];
  const last = items[items.length - 1];
  const active = document.activeElement;
  if (event.shiftKey && (active === first || !container.contains(active))) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && (active === last || !container.contains(active))) {
    event.preventDefault();
    first.focus();
  }
}
