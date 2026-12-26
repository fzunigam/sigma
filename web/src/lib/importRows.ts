import type { ImportPreview, ImportPreviewRow, ImportRowAction, ImportRowEdit } from './types';

/**
 * Account a statement row is transferred from or to, if any. Card payments not
 * yet in Sigma follow the account picked for all of them, unless a rule named another.
 */
export function transferAccountOf(
  row: ImportPreviewRow,
  preview: ImportPreview,
  payerId: string,
): string | null {
  const fromRule =
    row.transfer_account_id !== null && row.transfer_account_id !== preview.payment_account_id;
  if (row.status !== 'card_payment' || fromRule) return row.transfer_account_id;
  return payerId || null;
}

/** What will be done with a row: the person's choice, or else the proposal. */
export function actionOf(
  row: ImportPreviewRow,
  chosen: ImportRowAction | undefined,
  transferAccountId: string | null,
): ImportRowAction {
  if (chosen) return chosen;
  if (row.status === 'card_payment') return transferAccountId ? 'import' : 'skip';
  return row.action;
}

export interface ResolvedRow {
  action: ImportRowAction;
  transferAccountId: string | null;
  /** The custom name as shown in its field: typed, or else the rule's, or empty. */
  name: string;
  /** Only something new can be named here; what is linked or skipped keeps what it has. */
  editable: boolean;
  /** Only movements are claimed: a transfer between own accounts is nobody's debt. */
  claimable: boolean;
  toClaim: boolean;
}

/** A row with the person's edits on top of the proposal. */
export function resolveRow(
  row: ImportPreviewRow,
  edit: ImportRowEdit | undefined,
  preview: ImportPreview,
  payerId: string,
): ResolvedRow {
  const transferAccountId = transferAccountOf(row, preview, payerId);
  const action = actionOf(row, edit?.action, transferAccountId);
  const editable = action === 'import';
  const claimable = editable && !transferAccountId;
  return {
    action,
    transferAccountId,
    name: edit?.name ?? row.custom_description ?? '',
    editable,
    claimable,
    toClaim: claimable && edit?.toClaim === true,
  };
}

/** The rows as the server expects them. Without a custom name, the statement's text stays. */
export function commitRows(
  preview: ImportPreview,
  edits: Record<number, ImportRowEdit>,
  payerId: string,
) {
  return preview.rows.map((row) => {
    const resolved = resolveRow(row, edits[row.index], preview, payerId);
    return {
      date: row.date,
      kind: row.kind,
      amount: row.amount,
      raw_description: row.raw_description,
      description: resolved.name.trim() || row.raw_description,
      action: resolved.action,
      category_id: row.category_id,
      transfer_account_id: resolved.transferAccountId,
      auto_confirm: row.auto_confirm,
      to_claim: resolved.toClaim,
      manual_movement_id: row.manual_match?.id ?? null,
      counterpart_type: row.transfer_match?.type ?? null,
      counterpart_id: row.transfer_match?.id ?? null,
    };
  });
}
