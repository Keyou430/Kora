import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { describe, expect, it, vi } from "vitest";
import type { AppRuntime } from "../app/appRuntime";
import { FlowDesigner } from "./FlowDesigner";

function setup() {
  const request = vi.fn(async (path: string, options?: { method?: string; body?: unknown }): Promise<unknown> => {
    if (path === "/api/office/settings/flows/preview") return { nodes: [] };
    if (path.startsWith("/api/office/settings/flows?"))
      return { revision: 0, draft: null, history: [] };
    if (options?.method === "POST") return { revision: 1, state: "published", nodes: [] };
    return {};
  });
  const runtime = { auth: { client: { request } } } as unknown as AppRuntime;
  render(
    <FlowDesigner
      runtime={runtime}
      units={[{ id: 2, name: "产品部" }]}
      positions={[{ id: 3, name: "负责人" }]}
      people={[{ id: 11, name: "成员甲" }]}
    />,
  );
  return { request };
}

describe("FlowDesigner", () => {
  it("lists all twenty-one business presets", async () => {
    setup();
    const selector = await screen.findByLabelText("业务类型");
    expect(within(selector).getAllByRole("option")).toHaveLength(21);
  });

  const cases = [
    ["leave", ["approve"]],
    ["data_export", ["approve"]],
    ["vacancy", ["approve"]],
    ["candidate", ["approve", "approve"]],
    ["training", ["approve", "checkin", "assess"]],
    ["care", ["approve", "feedback"]],
    ["purchase", ["approve", "quote", "order", "receive"]],
    ["supervision", ["approve", "handover", "accept"]],
    ["onboard", ["approve", "register"]],
    ["regularize", ["approve", "register"]],
    ["transfer", ["approve", "register"]],
    ["offboard", ["approve", "register"]],
    ["general", ["approve"]],
    ["expense", ["approve", "approve"]],
    ["certificate", ["approve"]],
    ["seal", ["approve", "approve", "approve"]],
    ["asset", ["approve", "issue", "sign", "return", "inspect"]],
    ["repair", ["approve", "repair", "accept", "rate"]],
    ["attendance", ["approve"]],
    ["project", ["handover", "confirm", "accept"]],
    ["report", ["approve", "approve"]],
  ] as const;

  it.each(cases)("previews the required steps for %s", async (kind, actions) => {
    const { request } = setup();
    const selector = await screen.findByLabelText("业务类型");
    fireEvent.change(selector, { target: { value: kind } });
    await waitFor(() =>
      expect(
        request.mock.calls.some(([path]) =>
          path.startsWith(`/api/office/settings/flows?kind=${kind}&`),
        ),
      ).toBe(true),
    );
    fireEvent.click(screen.getByRole("button", { name: "试算路径" }));
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        "/api/office/settings/flows/preview",
        expect.objectContaining({
          method: "POST",
          body: expect.objectContaining({ kind, applicant_id: 11 }),
        }),
      ),
    );
    const body = request.mock.calls
      .filter(([path]) => path === "/api/office/settings/flows/preview")
      .at(-1)?.[1]?.body as {
      nodes: {
        key: string;
        action: string;
        name: string;
        min_cents: number | null;
        max_cents: number | null;
        unit_id: number | null;
      }[];
    };
    expect(body.nodes.map((node) => node.action)).toEqual(actions);
    expect(body.nodes.every((node) => node.name.trim().length > 0)).toBe(true);
    expect(new Set(body.nodes.map((node) => node.key)).size).toBe(body.nodes.length);
    const requiredTail = actions.filter((action) => action !== "approve");
    const pathActions = body.nodes.map((node) => node.action).filter((action) => action !== "cc");
    expect(pathActions.slice(pathActions.length - requiredTail.length)).toEqual(requiredTail);
    if (kind === "project") {
      expect(pathActions).toEqual(requiredTail);
    } else {
      expect(pathActions.slice(0, pathActions.length - requiredTail.length)).toEqual(
        Array(pathActions.length - requiredTail.length).fill("approve"),
      );
      expect(
        body.nodes.some(
          (node) =>
            node.action === "approve" && !node.min_cents && !node.max_cents && !node.unit_id,
        ),
      ).toBe(true);
    }
  });

  it("sends the selected applicant and amount in cents to the preview endpoint", async () => {
    const { request } = setup();
    await screen.findByLabelText("试算申请人");
    fireEvent.change(screen.getByLabelText("试算金额（分）"), { target: { value: "30000" } });
    fireEvent.click(screen.getByRole("button", { name: "试算路径" }));
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        "/api/office/settings/flows/preview",
        expect.objectContaining({
          method: "POST",
          body: expect.objectContaining({
            kind: "leave",
            unit_id: 0,
            applicant_id: 11,
            amount_cents: 30000,
          }),
        }),
      ),
    );
  });

  it("compares a historical template and copies it without editing the published version", async () => {
    const { request } = setup();
    const version = { id: 7, revision: 3, state: "published", reason: "初版",
      nodes: [{ key: "review", name: "经理复核", action: "approve", source: "manager", mode: "all", members: [], hours: 24 }] };
    request.mockResolvedValue({ revision: 3, draft: null, history: [version] });
    await screen.findByText("版本 3");
    fireEvent.change(screen.getByLabelText("节点 1 名称"), { target: { value: "区域复核" } });
    expect(screen.getByText(/调整 区域复核/)).toBeInTheDocument();
    fireEvent.click(screen.getByText("查看版本"));
    expect(screen.getByLabelText("节点 1 名称")).toBeDisabled();
    expect(screen.getByText("发布模板")).toBeDisabled();
    fireEvent.click(screen.getByText("复制为草稿"));
    expect(screen.getByLabelText("节点 1 名称")).toHaveValue("经理复核");
    expect(screen.getByLabelText("节点 1 名称")).toBeEnabled();
    expect(screen.getByLabelText("变更原因")).toHaveValue("从版本 3 复制");
    expect(request.mock.calls.every(([, options]) => !options?.method)).toBe(true);
  });

  it("keeps edited nodes when the server reports a revision conflict", async () => {
    const conflict = Object.assign(new Error("conflict"), { status: 409 });
    const { request } = setup();
    request.mockImplementation(async (path, options) => {
      if (path.startsWith("/api/office/settings/flows?"))
        return { revision: 2, draft: null, history: [] };
      if (options?.method === "POST") throw conflict;
      return {};
    });
    await screen.findByLabelText("节点 1 名称");
    fireEvent.change(screen.getByLabelText("节点 1 名称"), { target: { value: "本地编辑" } });
    fireEvent.click(screen.getByRole("button", { name: "保存草稿" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("版本已变化");
    expect(screen.getByLabelText("节点 1 名称")).toHaveValue("本地编辑");
  });
});
