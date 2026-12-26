import type { ImportPreview, ImportPreviewRow, ImportRowAction } from './types';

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
