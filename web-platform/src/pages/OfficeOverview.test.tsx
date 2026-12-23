import { render, screen } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { expect, it, vi } from "vitest";
import type { OfficeService } from "../api/services/officeService";
import { InsightsPage } from "./OfficeOverview";

it.each([[0, "0.0 小时"], [null, "暂无数据"]] as const)("办结时长 %s 不混淆零值和空值", async (hours, expected) => {
  const service = {
    insights: vi.fn().mockResolvedValue({ scope: "self", total: 0, statuses: {}, kinds: {} }),
    metrics: vi.fn().mockResolvedValue({
      scope: "SELF", active: 0, overdue: 0, completed: 0, average_hours: hours,
      total: 0, departments: [], kinds: [], budget: null,
    }),
  } as unknown as OfficeService;
  render(<InsightsPage service={service}/>);
  expect(await screen.findByText(expected)).toBeVisible();
  expect(screen.getByText(/本人已提交单据/)).toBeVisible();
  expect(screen.getByText("暂无申请")).toBeVisible();
  expect(screen.queryByRole("meter")).toBeNull();
  expect(screen.queryByText("部门在办数 / 提交数")).toBeNull();
});
