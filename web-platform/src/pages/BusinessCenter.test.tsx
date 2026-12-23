import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { afterEach, expect, it, vi } from "vitest";
import type { OfficeService, Workflow } from "../api/services/officeService";
import { StockLedger } from "./StockLedger";
import { displayField } from "./businessTypes";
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
  expect(screen.getByRole("table", { name: "业务单据" })).toBeVisible();
  expect(screen.getByRole("columnheader", { name: "提交时间" })).toBeVisible();
  expect(screen.queryByText("关联单据")).toBeNull();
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

it("continues a partial instruction with the server context", async () => {
  const propose = vi.fn()
    .mockResolvedValueOnce({ intent: "clarify", field: "费用科目", summary: "报销", context_id: "dialog" })
    .mockResolvedValueOnce({ intent: "clarify", field: "金额", summary: "报销 交通", context_id: "next" });
  render(<OfficeAssistant service={{ propose } as unknown as OfficeService} />);
  fireEvent.click(screen.getByText("申请报销"));
  fireEvent.click(screen.getByText("查询或预览"));
  await screen.findByText(/请补充费用科目/);
  fireEvent.change(screen.getByLabelText("办理指令"), { target: { value: "交通" } });
  fireEvent.click(screen.getByText("补充信息"));
  await screen.findByText(/请补充金额/);
  expect(propose).toHaveBeenLastCalledWith("交通", "dialog");
  fireEvent.click(screen.getByText("重新开始"));
  expect(screen.queryByText("补充信息")).toBeNull();
});

it("uses the center filters to aggregate visible requests", async () => {
  history.replaceState(null, "", "/services?tab=center&linked=22");
  const report = vi.fn().mockResolvedValue({ items: [{ key: "training", count: 5 }] });
  const center = vi.fn().mockResolvedValue({ total: 0, items: [] });
  render(<BusinessPage service={{ center, report } as unknown as OfficeService} />);
  fireEvent.click(screen.getByText("自定义报表"));
  expect(await screen.findByText("5 单")).toBeInTheDocument();
  expect(report).toHaveBeenCalledWith(expect.objectContaining({ linked_to: 22, group: "kind" }));
});

it("limits delegation to the configured task and captures the reason", async () => {
  history.replaceState(null, "", "/services?tab=monitor");
  const task = { id: 6, name: "审批", number: "HX8", kind: "leave", can_delegate: true, deputy_id: 4 };
  const monitor = vi.fn().mockResolvedValue({ items: [task], total: 1 });
  const delegate = vi.fn().mockResolvedValue({});
  render(<BusinessPage admin service={{ monitor, delegate } as unknown as OfficeService} />);
  fireEvent.click(await screen.findByText(/委托给模板代理人/));
  expect(screen.getByText("确认委托")).toBeDisabled();
  fireEvent.change(screen.getByLabelText("委托原因"), { target: { value: "出差" } });
  fireEvent.click(screen.getByText("确认委托"));
  await waitFor(() => expect(delegate).toHaveBeenCalledWith(task, "出差"));
});

it("requires retyping the confirmed expense amount", async () => {
  const propose = vi.fn().mockResolvedValue({ intent: "apply", nodes: ["审批"], preview_id: "safe",
    form: { kind: "expense", reason: "出差", fields: { amount_cents: 1230 } } });
  const confirmProposal = vi.fn().mockResolvedValue({ id: 3, number: "HX3" });
  render(<OfficeAssistant service={{ propose, confirmProposal } as unknown as OfficeService} />);
  fireEvent.click(screen.getByText("申请报销"));
  fireEvent.click(screen.getByText("查询或预览"));
  const button = await screen.findByText("确认提交申请");
  expect(button).toBeDisabled();
  fireEvent.change(screen.getByLabelText("再次输入金额（元）"), { target: { value: "12.30" } });
  fireEvent.click(button);
  await waitFor(() => expect(confirmProposal).toHaveBeenCalledWith("safe", 1230));
});

it("requests a detail export using the active filter and an explicit purpose", async () => {
  history.replaceState(null, "", "/services?tab=center");
  const requestExport = vi.fn().mockResolvedValue({ id: 88 });
  const center = vi.fn().mockResolvedValue({ items: [], total: 0 });
  render(<BusinessPage service={{ center, requestExport } as unknown as OfficeService} />);
  fireEvent.click(screen.getByText("申请明细导出"));
  fireEvent.change(screen.getByLabelText("导出用途"), { target: { value: "业务归档" } });
  fireEvent.click(screen.getByText("提交导出审批"));
  expect(await screen.findByText("查看导出申请")).toHaveAttribute("href", "/office?requestId=88");
  expect(requestExport).toHaveBeenCalledWith(expect.objectContaining({ kind: "" }), "业务归档");
});

it("prepares the selected training plan without submitting from the briefing", async () => {
  const propose = vi.fn().mockResolvedValue({ intent: "briefing", inbox: { total: 0, items: [] },
    stages: [], plans: [{ id: 9, title: "通识课", date: "2027-01-01", available: 2 }] });
  render(<OfficeAssistant service={{ propose } as unknown as OfficeService} />);
  fireEvent.click(screen.getByText("我的办公简报"));
  fireEvent.click(screen.getByText("查询或预览"));
  fireEvent.click(await screen.findByRole("button", { name: "报名通识课" }));
  expect(screen.getByRole("textbox")).toHaveValue("报名培训 9 参加业务学习");
  expect(propose).toHaveBeenCalledTimes(1);
});

it("keeps stock history open, rejects same-location transfers and refreshes the ledger", async () => {
  const supply = {
    suppliers: vi.fn().mockResolvedValue({ items: [{ id: 5, name: "文具公司" }] }),
    locations: vi.fn().mockResolvedValue({ items: [{ id: 1, code: "A", name: "中心仓" }, { id: 2, code: "B", name: "部门仓" }] }),
    transfers: vi.fn().mockResolvedValueOnce({ items: [] }).mockResolvedValue({ items: [
      { id: 1, request_id: 33, item: "打印纸", quantity: 2, unit: "箱", source_location_id: 1, target_location_id: 2, reason: "分部使用" },
    ] }),
    batchLocations: vi.fn().mockResolvedValue({ initialized: false, unassigned_available: 8, items: [] }),
    transfer: vi.fn().mockResolvedValue({ id: 1 }),
  };
  const service = { supply, stock: vi.fn().mockResolvedValue({ items: [
    { request_id: 33, item: "打印纸", unit: "箱", available: 8, order: "PO-33", returned: 0, threshold: 0 },
  ] }), stockHistory: vi.fn().mockResolvedValue({ items: [] }) };
  render(<StockLedger service={service as unknown as OfficeService} />);
  fireEvent.click(await screen.findByText("供应商与库位管理"));
  fireEvent.click(screen.getByText("操作与流水"));
  await screen.findByText(/批次总可用 8/);
  const source = screen.getByLabelText("调出库位");
  const target = screen.getByLabelText("调入库位");
  fireEvent.change(source, { target: { value: "1" } });
  fireEvent.change(target, { target: { value: "1" } });
  const submit = screen.getByText("确认调拨");
  expect(submit).toBeDisabled();
  fireEvent.change(target, { target: { value: "2" } });
  fireEvent.change(screen.getByLabelText("调拨数量"), { target: { value: "2" } });
  fireEvent.change(screen.getByLabelText("调拨说明"), { target: { value: "分部使用" } });
  await waitFor(() => expect(submit).toBeEnabled());
  fireEvent.click(submit);
  expect(await screen.findByText(/打印纸 · 2 箱/)).toBeVisible();
  expect(supply.transfer).toHaveBeenCalledWith({ request_id: 33, source_location_id: 1, target_location_id: 2, quantity: 2, reason: "分部使用" });
  expect(service.stock).toHaveBeenCalledTimes(1);
});

it("renders the export scope in Chinese and preserves the supplied business number", () => {
  expect(displayField("scope", "kind=leave、number=HX-100、stage=completed、linked_to=7"))
    .toBe("请假申请、编号 HX-100、已办结、关联单据 #7");
  expect(displayField("scope", "全部可见单据")).toBe("全部可见单据");
});
