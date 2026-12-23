import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { it, expect, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import type { OfficeService } from "../api/services/officeService";
import { InboxPage } from "./InboxPage";

it("审批后保留筛选与游标，焦点移至下一张单", async () => {
  HTMLDialogElement.prototype.showModal ??= function () { this.open = true; };
  HTMLDialogElement.prototype.close ??= function () { this.open = false; };
  const row = (id: number) => ({ source_id: id, source_type: "approval", title: "请假 " + id,
    href: "/office?requestId=" + id, allowed_actions: ["view"] });
  let done = false;
  const service = {
    inbox: vi.fn(async (_source, cursor) => ({
      total: done ? 2 : 3, next_cursor: cursor ? null : "p2",
      items: cursor ? (done ? [row(3)] : [row(2), row(3)]) : [row(1)],
    })),
    detail: vi.fn().mockResolvedValue({ id: 2, kind: "leave", steps: [], allowed_actions: ["approve"] }),
    decide: vi.fn(async () => { done = true; }),
  } as unknown as OfficeService;
  render(<InboxPage service={service}/>);
  fireEvent.change(screen.getByLabelText("筛选来源"), { target: { value: "approval" } });
  fireEvent.click(await screen.findByText("下一页"));
  fireEvent.click(await screen.findByText("请假 2"));
  fireEvent.click(await screen.findByRole("button", { name: "通过" }));
  await waitFor(() => expect(screen.getByText("请假 3")).toHaveFocus());
  expect(screen.getByLabelText("筛选来源")).toHaveValue("approval");
  expect(service.inbox).toHaveBeenLastCalledWith("approval", "p2", 30);
});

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

it("只读工作项能查看，刷新失败保留记录并提示", async () => {
  const inbox = vi.fn().mockResolvedValueOnce({total:1, items:[{
    source_type:"work_item",source_id:9,href:"/work-items?id=9",allowed_actions:["view"],title:"检查文件",
  }]}).mockRejectedValue({status:503});
  render(<InboxPage service={{inbox} as unknown as OfficeService}/>);
  expect(await screen.findByText("检查文件")).toHaveAttribute("href","/work-items?id=9");
  fireEvent.focus(window);
  expect(await screen.findByRole("alert")).toHaveTextContent("更新失败");
  expect(screen.getByText("检查文件")).toBeInTheDocument();
});

it("尾页变空时回到仍有记录的上一页", async () => {
  const inbox = vi.fn(async (_source, cursor) => ({total:1, next_cursor:cursor ? null : "p2",
    items:cursor ? [] : [{source_type:"reminder",source_id:1,href:"/reminders?id=1",allowed_actions:["view"],title:"待回访"}]}));
  render(<InboxPage service={{inbox} as unknown as OfficeService}/>);
  fireEvent.click(await screen.findByText("下一页"));
  await waitFor(() => expect(inbox).toHaveBeenCalledTimes(3));
  expect(await screen.findByText("待回访")).toBeInTheDocument();
  expect(screen.queryByText("暂无待办")).toBeNull();
});
