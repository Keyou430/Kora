import { fireEvent, render, screen } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { expect, it, vi } from "vitest";
import type { OfficeService } from "../api/services/officeService";
import { BusinessForm } from "./BusinessPage";

it("采购数量只接受 1 至 1000000 的整数", () => {
  render(<BusinessForm service={{} as OfficeService} kind="purchase" />);
  const field = screen.getByLabelText("采购数量") as HTMLInputElement;
  for (const value of ["0", "1.5", "1000001", "1", "1000000"]) {
    fireEvent.change(field, { target: { value } });
    expect(field.checkValidity()).toBe(["1","1000000"].includes(value));
  }
});

it("缺少预算时不能保存或提交空科目", async () => {
  const service = { ledger: vi.fn().mockResolvedValue({items: []}) } as unknown as OfficeService;
  render(<BusinessForm service={service} kind="expense" />);
  expect(await screen.findByText(/没有可选的费用科目/)).toBeVisible();
  for (const name of ["保存草稿", "提交申请"]) expect(screen.getByRole("button", {name})).toBeDisabled();
});
