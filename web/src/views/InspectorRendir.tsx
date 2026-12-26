import { ReceiptText } from 'lucide-react';
import { Checkbox } from '../components/Field';
import { claimedLabel } from '../lib/format';
import type { Activity } from '../lib/types';

/** Whether someone has to pay this movement back: a switch, or the claim that already took it. */
export function InspectorRendir({
  item,
  onChange,
}: {
  item: Activity;
  onChange: (toClaim: boolean) => void;
}) {
  if (item.claim_id) {
    return (
      <p className="flex items-center gap-1.5 text-xs text-text-muted">
        <ReceiptText size={13} className="shrink-0" /> {claimedLabel(item)}
      </p>
    );
  }
  return (
    <Checkbox
      id="insp-rendir"
      label="Por rendir"
      hint="Queda en Rendiciones para pedir que te lo devuelvan."
      checked={item.to_claim === 1}
      onChange={onChange}
    />
  );
}
