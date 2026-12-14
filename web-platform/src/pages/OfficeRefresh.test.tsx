import { render, screen, fireEvent, waitFor, cleanup } from "@testing-library/react";
import { it, expect, vi, afterEach } from "vitest";
import "@testing-library/jest-dom/vitest";
import { OfficePage } from "./OfficePage";
import { MessagesPage } from "./MessagesPage";
import type { OfficeService } from "../api/services/officeService";
afterEach(() => {
  cleanup();
  history.replaceState({}, "", "/");
});
it("refreshes on focus without discarding typed feedback", async () => {
  const detail = vi
    .fn()
    .mockResolvedValue({ id: 4, status: "processing", steps: [], allowed_actions: ["approve"] });
  render(<OfficePage service={{ detail } as unknown as OfficeService} requestId={4} />);
  fireEvent.change(await screen.findByLabelText("审批意见"), { target: { value: "仍在填写" } });
  fireEvent.focus(window);
  await waitFor(() => expect(detail).toHaveBeenCalledTimes(2));
  expect(screen.getByLabelText("审批意见")).toHaveValue("仍在填写");
});
it("keeps the saved draft editable when manager configuration is missing", async () => {
  history.replaceState({}, "", "/office?new=leave");
  const error = Object.assign(new Error("主管缺失"), {
    status: 409,
    code: "approval_configuration",
  });
  const create = vi.fn().mockResolvedValue({ id: 8, version: 1 });
  const submit = vi.fn().mockRejectedValue(error);
  render(<OfficePage service={{ create, submit } as unknown as OfficeService} />);
  for (const label of ["开始日期", "结束日期"])
    fireEvent.change(screen.getByLabelText(label), { target: { value: "2026-12-15" } });
  fireEvent.change(screen.getByLabelText("申请事由"), { target: { value: "家事" } });
  fireEvent.click(screen.getByText("提交申请"));
  await screen.findByRole("alert");
  expect(screen.getByText("保存草稿")).toBeEnabled();
  expect(screen.getByText("提交申请")).toBeEnabled();
});
it("does not link obsolete assignments", async () => {
  const messages = async () => ({
    total: 1,
    unread: 0,
    items: [{ id: 5, summary: "已改派", actionable: false, request_id: 8, read_at: "2026-12-14" }],
  });
  render(<MessagesPage service={{ messages } as unknown as OfficeService} />);
  await screen.findByText(/已改派/);
  expect(screen.queryByRole("link")).toBeNull();
});
