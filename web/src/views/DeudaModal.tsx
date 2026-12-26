import { useState } from 'react';
import { Button } from '../components/Button';
import { Modal } from '../components/Modal';
import { ApiError } from '../lib/api';
import type { Debt, DebtInput } from '../lib/types';
import { DebtFields, useDebtForm } from './DeudaForm';

/** Correct a debt, or delete one that should not be there. */
export function DeudaModal({
  debt,
  onClose,
  onSave,
  onDelete,
}: {
  debt: Debt;
  onClose: () => void;
  onSave: (input: DebtInput) => Promise<void>;
  onDelete: () => Promise<void>;
}) {
  const form = useDebtForm(onSave, debt);
  const [confirming, setConfirming] = useState(false);

  async function remove() {
    try {
      await onDelete();
    } catch (caught) {
      form.setError(caught instanceof ApiError ? caught.message : 'No se pudo eliminar.');
    }
  }

  return (
    <Modal
      title="Editar deuda"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Cancelar</Button>
          <Button type="submit" form="editar-deuda" variant="primary" loading={form.saving}>
            Guardar
          </Button>
        </>
      }
    >
      <form id="editar-deuda" onSubmit={form.submit} className="space-y-4">
        <DebtFields id="editar-deuda" form={form} />
        <div className="pt-3 border-t border-line">
          {confirming ? (
            <div className="flex items-center justify-between gap-3">
              <p className="text-xs text-text-muted">¿Eliminarla del registro?</p>
              <div className="flex gap-2 shrink-0">
                <Button size="sm" onClick={() => setConfirming(false)}>
                  No
                </Button>
                <Button size="sm" variant="danger" onClick={remove}>
                  Eliminar
                </Button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => setConfirming(true)}
              className="text-xs text-text-subtle hover:text-text transition-colors"
            >
              Eliminar esta deuda
            </button>
          )}
        </div>
      </form>
    </Modal>
  );
}
