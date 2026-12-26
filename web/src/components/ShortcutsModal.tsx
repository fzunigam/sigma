import { Modal } from './Modal';
import { modKey, shortcut } from '../lib/platform';

const GROUPS: { title: string; items: { keys: string[]; label: string }[] }[] = [
  {
    title: 'Moverte por Sigma',
    items: [
      { keys: [modKey, '1'], label: 'Resumen' },
      { keys: [modKey, '2'], label: 'Movimientos' },
      { keys: [modKey, '3'], label: 'Cuentas' },
      { keys: [modKey, '4'], label: 'Reportes' },
      { keys: [modKey, '5'], label: 'Importar' },
      { keys: [modKey, '6'], label: 'Reglas' },
      { keys: [modKey, '7'], label: 'Recurrentes' },
      { keys: [modKey, '8'], label: 'Rendiciones' },
      { keys: [modKey, '9'], label: 'Me deben' },
      { keys: [modKey, ','], label: 'Ajustes' },
    ],
  },
  {
    title: 'Registrar y buscar',
    items: [
      { keys: [modKey, 'N'], label: 'Nuevo movimiento' },
      { keys: [modKey, 'I'], label: 'Importar una cartola' },
      { keys: [modKey, 'K'], label: 'Buscar o ir a cualquier parte' },
      { keys: [modKey, 'F'], label: 'Buscar en los movimientos' },
    ],
  },
  {
    title: 'Revisar movimientos',
    items: [
      { keys: ['J'], label: 'Siguiente (también ↓)' },
      { keys: ['K'], label: 'Anterior (también ↑)' },
      { keys: ['Espacio'], label: 'Marcar para elegir varios' },
      { keys: ['↵'], label: 'Confirmar y pasar al siguiente' },
      { keys: ['Esc'], label: 'Soltar la selección o cerrar' },
    ],
  },
  {
    title: 'Ayuda',
    items: [{ keys: ['?'], label: `Mostrar esta lista (o ${shortcut('/')})` }],
  },
];

/** Every shortcut in one place; the same ones the menu bar lists. */
export function ShortcutsModal({ onClose }: { onClose: () => void }) {
  return (
    <Modal title="Atajos de teclado" hint="Todo se puede hacer sin soltar el teclado." width="md" onClose={onClose}>
      <div className="grid gap-x-8 gap-y-5 sm:grid-cols-2">
        {GROUPS.map((group) => (
          <section key={group.title} aria-label={group.title}>
            <h3 className="eyebrow pb-2">{group.title}</h3>
            <ul className="space-y-1.5">
              {group.items.map((item) => (
                <li key={item.label} className="flex items-center justify-between gap-3 text-body">
                  <span className="text-text-muted">{item.label}</span>
                  <span className="flex gap-1 shrink-0">
                    {item.keys.map((key) => (
                      <kbd key={key} className="keycap">
                        {key}
                      </kbd>
                    ))}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </Modal>
  );
}
