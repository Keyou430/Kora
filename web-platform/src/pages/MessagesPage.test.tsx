import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { it, expect, vi } from "vitest";
import type { OfficeService } from "../api/services/officeService";
import type { OfficeNotificationsService } from "../api/services/officeNotificationsService";
import { MessagesPage } from "./MessagesPage";

it("marks messages read without making any decision", async () => {
  const service = {
    messages: vi
      .fn()
      .mockResolvedValue({
        items: [{ id: 1, summary: "收到申请", request_id: 2 }],
        unread: 1,
        total: 1,
      }),
    read: vi.fn(),
    decide: vi.fn(),
  } as unknown as OfficeService;
  render(<MessagesPage service={service} />);
  fireEvent.click(await screen.findByText("标为已读"));
  await waitFor(() => expect(service.read).toHaveBeenCalledTimes(1));
  expect(service.decide).not.toHaveBeenCalled();
});

it("lets an organization admin create and send a saved notice template", async () => {
  const service = {
    messages: vi.fn().mockResolvedValue({ items: [], unread: 0, total: 0 }),
  } as unknown as OfficeService;
  const notifications = {
    templates: vi.fn().mockResolvedValue({ items: [] }),
    failedJobs: vi.fn().mockResolvedValue({ items: [] }),
    sent: vi.fn().mockResolvedValue({ items: [] }),
    createTemplate: vi.fn().mockResolvedValue({ id: 9, name: "值班" }),
    sendTemplate: vi.fn().mockResolvedValue({ id: 9, sent: 1 }),
  } as unknown as OfficeNotificationsService;
  render(<MessagesPage service={service} notifications={notifications} admin />);
  fireEvent.click(await screen.findByText("管理员通知模板"));
  fireEvent.change(screen.getByLabelText("模板名称"), { target: { value: "值班" } });
  fireEvent.change(screen.getByLabelText("标题"), { target: { value: "请处理" } });
  fireEvent.change(screen.getByLabelText("内容"), { target: { value: "请及时查看单据" } });
  fireEvent.click(screen.getByText("保存模板"));
  await waitFor(() => expect(notifications.createTemplate).toHaveBeenCalledWith({
    name: "值班", title: "请处理", body: "请及时查看单据",
  }));
});

it("rejects partial member ID lists and accepts Chinese comma separators", async () => {
  const service = {
    messages: vi.fn().mockResolvedValue({ items: [], unread: 0, total: 0 }),
  } as unknown as OfficeService;
  const notifications = {
    templates: vi.fn().mockResolvedValue({ items: [{ id: 9, name: "值班", title: "提醒", body: "查看" }] }),
    failedJobs: vi.fn().mockResolvedValue({ items: [] }),
    sent: vi.fn().mockResolvedValue({ items: [] }),
    sendTemplate: vi.fn().mockResolvedValue({ id: 9, sent: 2 }),
  } as unknown as OfficeNotificationsService;
  render(<MessagesPage service={service} notifications={notifications} admin />);
  fireEvent.click(await screen.findByText("管理员通知模板"));
  fireEvent.change(screen.getByLabelText("选择模板"), { target: { value: "9" } });
  fireEvent.change(screen.getByLabelText("单据数字 ID（不是 HX 编号）"), { target: { value: "44" } });
  const members = screen.getByLabelText("收件成员 ID（逗号分隔）");
  fireEvent.change(members, { target: { value: "12，abc" } });
  fireEvent.click(screen.getByText("发送站内通知"));
  await screen.findByText("成员 ID 列表含无效项，请修正后重试");
  expect(notifications.sendTemplate).not.toHaveBeenCalled();
  fireEvent.change(members, { target: { value: "12，13" } });
  fireEvent.click(screen.getByText("发送站内通知"));
  await waitFor(() => expect(notifications.sendTemplate).toHaveBeenCalledWith(9, 44, [12, 13]));
});
