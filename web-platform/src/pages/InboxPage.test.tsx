import { fireEvent, render, screen } from "@testing-library/react";
import { it, expect, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import type { OfficeService } from "../api/services/officeService";
import { InboxPage } from "./InboxPage";

it("links approvals to decisions without generic completion", async () => {
  const service = {
    inbox: vi
      .fn()
      .mockResolvedValue({
        total: 1,
        items: [
          {
            source_type: "approval",
            source_id: 7,
            title: "李明的申请",
            href: "/office?requestId=37",
            allowed_actions: ["view"],
          },
        ],
      }),
  } as unknown as OfficeService;
  render(<InboxPage service={service} />);
  expect(await screen.findByText("李明的申请")).toHaveAttribute("href", "/office?requestId=37");
  expect(screen.queryByRole("checkbox")).toBeNull();
  expect(screen.queryByText("完成")).toBeNull();
});

it("keeps modified clicks and non-approval destinations out of the drawer", async () => {
  const row = { source_id: 1, allowed_actions: ["view"], href: "/office?requestId=37" };
  const detail = vi.fn();
  const service = {
    inbox: vi.fn().mockResolvedValue({ total: 3, items: [
      { ...row, source_type: "approval", title: "通用申请" },
      { ...row, source_type: "flow", title: "办理任务" },
      { ...row, source_id: 2, source_type: "approval", title: "其他地址", href: "/office?requestId=37&view=full" },
    ] }),
    detail,
  } as unknown as OfficeService;
  render(<InboxPage service={service} />);
  const approval = await screen.findByText("通用申请");
  // 在 React 处理后记录事件是否已被拦截，最后阻止测试环境实际导航。
  const intercepted: boolean[] = [];
  function observe(event: MouseEvent) {
    intercepted.push(event.defaultPrevented);
    event.preventDefault();
  }
  document.addEventListener("click", observe);
  try {
    fireEvent.click(approval, { ctrlKey: true });
    fireEvent.click(approval, { metaKey: true });
    fireEvent.click(screen.getByText("办理任务"));
    fireEvent.click(screen.getByText("其他地址"));
  } finally {
    document.removeEventListener("click", observe);
  }
  expect(intercepted).toEqual([false, false, false, false]);
  expect(detail).not.toHaveBeenCalled();
  expect(screen.queryByRole("dialog")).toBeNull();
});
