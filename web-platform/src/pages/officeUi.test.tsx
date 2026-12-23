import { fireEvent, render, screen } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { expect, it, vi } from "vitest";
import { Feedback, OfficeDialog, Pager } from "./officeUi";

it("只为可重试的错误提供操作，加载状态可感知", () => {
  const reload = vi.fn();
  const { rerender } = render(<Feedback error="" reload={reload}/>);
  expect(screen.getByRole("status")).toHaveTextContent("正在加载");
  rerender(<Feedback error="当前身份没有操作权限" reload={reload}/>);
  expect(screen.queryByRole("button")).toBeNull();
  rerender(<Feedback error="网络中断" reload={reload}/>);
  fireEvent.click(screen.getByRole("button", { name: "重试" }));
  expect(reload).toHaveBeenCalledOnce();
});

it("分页显示实际区间，末页禁用下一页，单页隐藏", () => {
  const change = vi.fn();
  const { rerender } = render(<Pager offset={30} total={31} change={change}/>);
  expect(screen.getByRole("status")).toHaveTextContent("31–31 / 31");
  expect(screen.getByText("下一页")).toBeDisabled();
  fireEvent.click(screen.getByText("上一页"));
  expect(change).toHaveBeenCalledWith(0);
  rerender(<Pager offset={0} total={30} change={change}/>);
  expect(screen.queryByText("下一页")).toBeNull();
});

it("组合输入时 Esc 不退出，关闭后焦点返回原入口", () => {
  HTMLDialogElement.prototype.showModal ??= function () { this.open = true; };
  HTMLDialogElement.prototype.close ??= function () { this.open = false; };
  const dismiss = vi.fn();
  const trigger = <button>打开申请</button>;
  const { rerender } = render(<>{trigger}</>);
  screen.getByText("打开申请").focus();
  rerender(<>{trigger}<OfficeDialog title="申请" onDismiss={dismiss}><input type="search"/></OfficeDialog></>);
  const input = screen.getByRole("searchbox");
  expect(input).toHaveFocus();
  fireEvent.keyDown(input, { key: "Escape", isComposing: true });
  expect(dismiss).not.toHaveBeenCalled();
  fireEvent.keyDown(input, { key: "Escape" });
  expect(dismiss).toHaveBeenCalledOnce();
  rerender(<>{trigger}</>);
  expect(screen.getByText("打开申请")).toHaveFocus();
});
