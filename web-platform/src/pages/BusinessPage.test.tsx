import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import { BusinessForm } from "./BusinessPage";
import { cents } from "./businessTypes";
import type { OfficeService } from "../api/services/officeService";

afterEach(cleanup);
it("rejects sub-cent amounts, exponents and zero and never rounds money", () => {
  expect(cents("100.01")).toBe(10001);
  expect(cents("0.29")).toBe(29);
  for (const amount of ["0", "0.005", "-1", "1e2", "", "21474836.48"])
    expect(cents(amount)).toBeNull();
});
it("persists a non-leave request and retries on the same saved draft", async () => {
  const createBusiness = vi.fn().mockResolvedValue({ id: 2, version: 1 });
  const editBusiness = vi.fn().mockResolvedValue({ id: 2, version: 2 });
  const submit = vi
    .fn()
    .mockRejectedValue(
      Object.assign(new Error("配置问题"), { status: 409, code: "approval_configuration" }),
    );
  const service = { createBusiness, editBusiness, submit } as unknown as OfficeService;
  render(<BusinessForm kind="certificate" service={service} />);
  fireEvent.change(screen.getByLabelText("证明名称"), { target: { value: "在职证明" } });
  fireEvent.change(screen.getByLabelText("申请事由"), { target: { value: "办证" } });
  fireEvent.click(screen.getByText("提交申请"));
  await screen.findByRole("alert");
  fireEvent.click(screen.getByText("提交申请"));
  await waitFor(() => expect(submit).toHaveBeenCalledTimes(2));
  expect(createBusiness).toHaveBeenCalledOnce();
  expect(editBusiness).toHaveBeenCalledOnce();
});

it("提交结果未知时先核实原单，原版草稿使用同一提交参数", async () => {
  const row = {id:12, version:1, status:"draft"};
  const service = {
    createBusiness:vi.fn().mockResolvedValue(row), editBusiness:vi.fn(),
    detail:vi.fn().mockResolvedValue(row),
    submit:vi.fn().mockRejectedValue(new Error("连接中断")),
  } as unknown as OfficeService;
  render(<BusinessForm kind="certificate" service={service}/>);
  fireEvent.change(screen.getByLabelText("证明名称"),{target:{value:"在职证明"}});
  fireEvent.change(screen.getByLabelText("申请事由"),{target:{value:"办证"}});
  fireEvent.click(screen.getByText("提交申请"));
  await screen.findByRole("alert");
  fireEvent.click(screen.getByText("提交申请"));
  await waitFor(() => expect(service.submit).toHaveBeenCalledTimes(2));
  expect(service.detail).toHaveBeenCalledWith(12);
  expect(service.editBusiness).not.toHaveBeenCalled();
  expect(service.createBusiness).toHaveBeenCalledOnce();
});
