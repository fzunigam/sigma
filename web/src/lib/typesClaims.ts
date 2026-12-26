/** Movements closed together to ask for the money back. A snapshot: later edits do not change it. */
export interface Claim {
  id: string;
  name: string;
  /** Spending minus income: what to ask for. Negative when an advance was larger than the spending. */
  total: number;
  /** 0 for the ones that predate Sigma 1.0, which only recorded a total. */
  movement_count: number;
  date: string;
  created_at: string;
}
