/** Movements closed together to ask for the money back. A snapshot: later edits do not change it. */
export interface Claim {
  id: string;
  name: string;
  /** Spending minus income: what to ask for. Negative when an advance was larger than the spending. */
  total: number;
  movement_count: number;
  date: string;
  created_at: string;
}
