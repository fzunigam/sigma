import { Modal } from './Modal';

const GROUPS: { title: string; items: { keys: string[]; label: string }[] }[] = [
  {
    title: 'Moverte por Sigma',
    items: [
      { keys: ['⌘', '1'], label: 'Resumen' },
      { keys: ['⌘', '2'], label: 'Movimientos' },
      { keys: ['⌘', '3'], label: 'Cuentas' },
      { keys: ['⌘', '4'], label: 'Reportes' },
      { keys: ['⌘', '5'], label: 'Importar' },
      { keys: ['⌘', '6'], label: 'Reglas' },
      { keys: ['⌘', '7'], label: 'Recurrentes' },
      { keys: ['⌘', ','], label: 'Ajustes' },
    ],
  },
  {
    title: 'Registrar y buscar',
    items: [
      { keys: ['⌘', 'N'], label: 'Nuevo movimiento' },
      { keys: ['⌘', 'I'], label: 'Importar una cartola' },
      { keys: ['⌘', 'K'], label: 'Buscar o ir a cualquier parte' },
      { keys: ['⌘', 'F'], label: 'Buscar en los movimientos' },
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
    items: [{ keys: ['?'], label: 'Mostrar esta lista (o ⌘ /)' }],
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
