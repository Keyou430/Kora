import { cleanup, render, screen, fireEvent, waitFor } from "@testing-library/react";
import { it, expect, vi, afterEach } from "vitest";
import "@testing-library/jest-dom/vitest";
import { OfficePage } from "./OfficePage";
import type { OfficeService } from "../api/services/officeService";

afterEach(() => {
  cleanup();
  history.replaceState({}, "", "/");
});
it("requires explicit preview and never offers routing controls", async () => {
  history.replaceState({}, "", "/office?new=leave");
  const submit = vi.fn(),
    route = vi.fn(async () => ({
      route_token: "signed",
      nodes: [{ name: "直属主管核准", mode: "all", action: "approve" }],
    }));
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  render(
    <OfficePage
      service={
        { create: async () => ({ id: 1, version: 1 }), route, submit } as unknown as OfficeService
      }
    />,
  );
  for (const label of ["开始日期", "结束日期"])
    fireEvent.change(screen.getByLabelText(label), { target: { value: "2026-12-15" } });
  fireEvent.change(screen.getByLabelText("申请事由"), { target: { value: "探亲" } });
  fireEvent.click(screen.getByText("提交申请"));
  await waitFor(() =>
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining("直属主管核准")),
  );
  expect(submit).not.toHaveBeenCalled();
  expect(screen.queryByLabelText("办理人")).toBeNull();
  confirm.mockRestore();
});
it("offers a claim only to the assigned group", async () => {
  const execute = vi.fn();
  const row = {
    id: 4,
    kind: "repair",
    version: 6,
    status: "approved",
    steps: [],
    fields: {},
    allowed_actions: ["view"],
    node_task_id: 77,
    workflow: {
      cursor: 0,
      revision: 2,
      status: "active",
      nodes: [{ name: "维修接单", mode: "any", action: "repair" }],
      tasks: [
        {
          id: 77,
          name: "维修接单",
          position: 0,
          action: "repair",
          state: "pending",
          mine: true,
          member_id: 6,
        },
      ],
    },
  };
  render(
    <OfficePage
      requestId={4}
      service={{ detail: async () => row, execute } as unknown as OfficeService}
    />,
  );
  fireEvent.click(await screen.findByText("领取任务"));
  expect(execute).toHaveBeenCalledWith(row, "claim", "", undefined, undefined);
});
