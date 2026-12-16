import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import { FinanceLedger } from "./FinanceLedger";
import type { OfficeService } from "../api/services/officeService";

afterEach(cleanup);
it("renders integer-cent detail, approval trace, and pages via the finance service", async () => {
  const financeLedger = vi.fn().mockResolvedValue({
    items: [{ request_id: 7, number: "BX-7", applicant_name: "小王", category: "差旅",
      amount_cents: 1201, purpose: "拜访", status: "approved", created_at: "2026-12-16",
      submitted_at: "2026-12-16", completed_at: "2026-12-16",
      approval_steps: [{ id: 15, step_order: 1, reviewer_name: "主管", status: "approved",
        comment: "已核对", decided_at: "2026-12-16" }] }],
    total: 1, offset: 0, limit: 30, period: "cumulative",
    summary: { budget_cents: null, reserved_cents: 0, spent_cents: 1201,
      available_cents: null, reconciled: null, reserved_variance_cents: null,
      spent_variance_cents: null },
  });
  render(<FinanceLedger service={{ financeLedger } as unknown as OfficeService} />);
  expect(await screen.findByText(/差旅/)).toBeInTheDocument();
  expect(screen.getByText("¥12.01")).toBeInTheDocument();
  expect(screen.getByText(/主管/)).toHaveTextContent("已通过");
  expect(screen.queryByText("查看审批详情")).not.toBeInTheDocument();
  expect(financeLedger).toHaveBeenCalledWith(0, 30);
});
