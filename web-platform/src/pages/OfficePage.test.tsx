import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { it, expect, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import type { OfficeService } from "../api/services/officeService";
import { templates } from "./businessTypes";
import { TemplateList } from "./ApplicationPicker";
import { OfficePage, RequestDetail } from "./OfficePage";

it("撤权后即使旧详情仍允许审批，也不能再次提交", async () => {
  const service = {
    detail: vi.fn().mockResolvedValue({ id: 5, kind: "leave", steps: [], allowed_actions: ["approve"] }),
    decide: vi.fn().mockRejectedValue({ status: 403 }),
  } as unknown as OfficeService;
  render(<RequestDetail service={service} requestId={5}/>);
  fireEvent.click(await screen.findByRole("button", { name: "通过" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("没有操作权限");
  expect(screen.queryByRole("button", { name: "通过" })).toBeNull();
});

it("prevents double decisions and preserves notes after a conflict", async () => {
  const detail = {
    id: 5,
    number: "HX5",
    status: "processing",
    version: 2,
    current_step_id: 4,
    steps: [],
    allowed_actions: ["approve", "reject"],
  };
  const decide = vi.fn().mockRejectedValue({ status: 409 });
  const service = { detail: vi.fn().mockResolvedValue(detail), decide } as unknown as OfficeService;
  render(<OfficePage service={service} requestId={5} />);
  const note = await screen.findByLabelText("审批意见");
  fireEvent.change(note, { target: { value: "保留这条意见" } });
  const button = screen.getByRole("button", { name: "通过" });
  fireEvent.click(button);
  fireEvent.click(button);
  expect(await screen.findByRole("alert")).toHaveTextContent("状态已变更");
  expect(decide).toHaveBeenCalledTimes(1);
  expect(screen.getByLabelText("审批意见")).toHaveValue("保留这条意见");
});

it("keeps every application route accessible by category or name", () => {
  render(<TemplateList/>);
  for (const [kind, name] of Object.entries(templates)) {
    expect(screen.getByRole("link", { name })).toHaveAttribute("href", "/office?new=" + kind);
  }
  const input = screen.getByRole("searchbox", { name: "搜索申请类型" });
  fireEvent.change(input, { target: { value: "  财务采购 " } });
  expect(screen.getAllByRole("link")).toHaveLength(2);
  fireEvent.change(input, { target: { value: "报销" } });
  expect(screen.getByRole("link")).toHaveAttribute("href", "/office?new=expense");
  fireEvent.change(input, { target: { value: "不存在的模板" } });
  expect(screen.queryByRole("link")).toBeNull();
  expect(screen.getByRole("status")).toHaveTextContent("没有匹配的申请");
});

it("reports a rejected request to the queue only after the server accepts the decision", async () => {
  const detail = {
    id: 37, kind: "leave", status: "processing", current_step_id: 2,
    steps: [], allowed_actions: ["approve", "reject", "back"],
  };
  const decide = vi.fn().mockResolvedValue({ ...detail, status: "rejected" });
  const onDecided = vi.fn();
  const service = { detail: vi.fn().mockResolvedValue(detail), decide } as unknown as OfficeService;
  render(<RequestDetail service={service} requestId={37} onDecided={onDecided}/>);
  const reject = await screen.findByRole("button", { name: "驳回" });
  expect(reject).toBeDisabled();
  expect(onDecided).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText("审批意见"), { target: { value: "请补充交接日期" } });
  fireEvent.click(reject);
  await waitFor(() => expect(onDecided).toHaveBeenCalledWith("已驳回"));
  expect(decide).toHaveBeenCalledWith(detail, "reject", "请补充交接日期");
});
