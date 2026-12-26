/** Money someone owes the person. Only a reminder: linked to no account or movement. */
export interface Debt {
  id: string;
  person: string;
  amount: number;
  note: string;
  date: string;
  /** The day it was settled, or `null` while it is still owed. */
  paid_at: string | null;
  created_at: string;
}

export interface DebtInput {
  person: string;
  amount: number;
  note: string;
  date: string;
}
