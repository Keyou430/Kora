import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { afterEach, expect, it, vi } from "vitest";
import type { OfficeService, Workflow } from "../api/services/officeService";
import { BusinessForm } from "./BusinessPage";
import { CaseRegister } from "./CaseRegister";
import { TaskControls } from "./FlowProgress";

afterEach(cleanup);

it("filters the register, flags overdue cases and hides unauthorized detail links", async () => {
  const row = { id: 1, number: "DB-1", title: "部门检查", stage: "active", kind: "supervision",
    deadline: "2000-01-01", current: "验收", can_view: false };
  const registerPage = vi.fn().mockResolvedValueOnce({ total: 1, items: [row] })
    .mockResolvedValue({ total: 1, items: [{ ...row, stage: "archived", current: null, can_view: true }] });
  render(<CaseRegister group="supervision" service={{ registerPage } as unknown as OfficeService} />);
  expect(await screen.findByText("已逾期")).toBeInTheDocument();
  expect(screen.queryByRole("link")).toBeNull();
  fireEvent.change(screen.getByLabelText("办理进度"), { target: { value: "archived" } });
  expect(await screen.findByRole("link")).toHaveAttribute("href", "/office?requestId=1");
  expect(registerPage).toHaveBeenLastCalledWith("supervision", "archived", 0);
  expect(screen.queryByText("已逾期")).toBeNull();
});

it("submits only the selected numeric position and reason in a transfer request", async () => {
  const personnelPositions = vi.fn().mockResolvedValue({ items: [{ id: 12, label: "研发部 · 工程师" }] });
  const createBusiness = vi.fn().mockRejectedValue(new Error("offline"));
  const service = { personnelPositions, createBusiness } as unknown as OfficeService;
  render(<BusinessForm kind="transfer" service={service} />);
  fireEvent.change(await screen.findByRole("combobox"), { target: { value: "12" } });
  fireEvent.change(screen.getByLabelText("申请事由"), { target: { value: "内部调岗" } });
  fireEvent.click(screen.getByRole("button", { name: "保存草稿" }));
  await waitFor(() => expect(createBusiness).toHaveBeenCalledWith(
    "transfer", "内部调岗", { position_id: 12 }, undefined,
  ));
});

it("requires feedback before completing a supervision task", () => {
  const flow = { cursor: 0, nodes: [{ action: "handover", mode: "all" }],
    tasks: [{ state: "pending", mine: true }] } as Workflow;
  const execute = vi.fn().mockResolvedValue({});
  render(<TaskControls flow={flow} supervision execute={execute} reload={vi.fn()} />);
  const submit = screen.getByRole("button", { name: "提交督办反馈" });
  expect(submit).toBeDisabled();
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "已完成检查" } });
  expect(submit).toBeEnabled();
});
