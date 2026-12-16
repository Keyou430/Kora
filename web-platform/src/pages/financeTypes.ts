export type FinanceLedgerResult = {
  items: {
    can_view: boolean; request_id: number; number: string; applicant_name: string; category: string;
    amount_cents: number; purpose?: string; status: string;
    created_at: string; submitted_at: string | null; completed_at: string | null;
    approval_steps: { id: number; step_order: number; reviewer_name: string; status: string;
      comment: string | null; decided_at: string | null }[];
  }[];
  total: number; offset: number; limit: number; period: "cumulative";
  summary: { budget_cents: number | null; reserved_cents: number; spent_cents: number;
    available_cents: number | null; reconciled: boolean | null;
    reserved_variance_cents: number | null; spent_variance_cents: number | null };
};
