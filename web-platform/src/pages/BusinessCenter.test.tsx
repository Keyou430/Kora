import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { afterEach, expect, it, vi } from "vitest";
import type { OfficeService, Workflow } from "../api/services/officeService";
import { BusinessPage } from "./BusinessPage";
import { OfficeAssistant } from "./OfficeAssistant";
import { OperationsMetrics } from "./OperationsMetrics";
import { TaskControls } from "./FlowProgress";

afterEach(() => {
  cleanup();
  history.replaceState(null, "", "/");
});

it("queries center by number and never links an unauthorized summary", async () => {
  history.replaceState(null, "", "/services?tab=center");
  const center = vi.fn().mockResolvedValue({ total: 1, items: [
    { id: 3, number: "HX123", kind: "purchase", can_view: false, stage: "executing" },
  ] });
  render(<BusinessPage service={{ center } as unknown as OfficeService} />);
  expect(await screen.findByText("HX123")).toBeInTheDocument();
  expect(screen.queryByText("查看详情")).toBeNull();
  fireEvent.change(screen.getByLabelText("业务编号"), { target: { value: "HX123" } });
  fireEvent.click(screen.getByRole("button", { name: "查询" }));
  await waitFor(() => expect(center).toHaveBeenLastCalledWith(expect.objectContaining({ number: "HX123" })));
});

it("converts a quoted unit price to integer cents before submission", async () => {
  const flow = { cursor: 0, nodes: [{ action: "quote", mode: "all" }],
    tasks: [{ state: "pending", mine: true }] } as Workflow;
  const execute = vi.fn().mockResolvedValue({});
  render(<TaskControls flow={flow} execute={execute} reload={vi.fn()} />);
  const submit = screen.getByRole("button", { name: "记录询价" });
  expect(submit).toBeDisabled();
  fireEvent.change(screen.getByLabelText("询价单价（元）"), { target: { value: "25.05" } });
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "供货商甲" } });
  fireEvent.click(submit);
  await waitFor(() => expect(execute).toHaveBeenCalledWith("complete", "供货商甲", undefined, { price_cents: 2505 }));
});

it("requires explicit confirmation and drops a stale preview on edit", async () => {
  const propose = vi.fn().mockResolvedValue({ intent: "apply", preview_id: "a",
    nodes: ["主管"], form: { kind: "general", reason: "办公用品", fields: { category: "文具" } } });
  const confirmProposal = vi.fn().mockResolvedValue({ id: 7, number: "HX7" });
  render(<OfficeAssistant service={{ propose, confirmProposal } as unknown as OfficeService} />);
  const input = screen.getByLabelText("办理指令");
  fireEvent.change(input, { target: { value: "申请通用事项 文具 办公用品" } });
  fireEvent.click(screen.getByText("查询或预览"));
  expect(await screen.findByText("确认提交申请")).toBeInTheDocument();
  expect(confirmProposal).not.toHaveBeenCalled();
  fireEvent.change(input, { target: { value: "申请通用事项 文具 重新申请" } });
  expect(screen.queryByText("确认提交申请")).toBeNull();
  fireEvent.click(screen.getByText("查询或预览"));
  fireEvent.click(await screen.findByText("确认提交申请"));
  expect(await screen.findByText("HX7")).toHaveAttribute("href", "/office?requestId=7");
  expect(confirmProposal).toHaveBeenCalledWith("a");
});

it("shows department scope without exposing organization budgets", async () => {
  const metrics = vi.fn().mockResolvedValue({ scope: "DEPARTMENT", budget: null, total: 1, active: 1,
    completed: 0, overdue: 0, average_hours: null, departments: [{ name: "研发部", total: 1, active: 1 }],
    kinds: [{ kind: "training", completed: 0, total: 1 }] });
  render(<OperationsMetrics service={{ metrics } as unknown as OfficeService} />);
  expect(await screen.findByText(/运营分析 · 本部门/)).toBeInTheDocument();
  expect(screen.getByText("培训报名")).toBeInTheDocument();
  expect(screen.queryByText("预算执行")).toBeNull();
});

it("accepts a score of zero and blocks out-of-range assessments", async () => {
  const flow = { cursor: 0, nodes: [{ action: "assess", mode: "all" }],
    tasks: [{ state: "pending", mine: true }] } as Workflow;
  const execute = vi.fn().mockResolvedValue({});
  render(<TaskControls flow={flow} execute={execute} reload={vi.fn()} />);
  const submit = screen.getByRole("button", { name: "提交考核" });
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "需要补考" } });
  const score = screen.getByRole("spinbutton");
  fireEvent.change(score, { target: { value: "101" } });
  expect(submit).toBeDisabled();
  fireEvent.change(score, { target: { value: "0" } });
  fireEvent.click(submit);
  await waitFor(() => expect(execute).toHaveBeenCalledWith("complete", "需要补考", undefined, { score: 0 }));
});
