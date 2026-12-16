import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { describe, expect, it, vi } from "vitest";
import type { AppRuntime } from "../app/appRuntime";
import { FlowDesigner } from "./FlowDesigner";

function setup() {
  const request = vi.fn(async (path: string, options?: { method?: string; body?: unknown }) => {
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
  it("provides fifteen schema-compatible business presets", async () => {
    const { request } = setup();
    const selector = await screen.findByLabelText("业务类型");
    expect(within(selector).getAllByRole("option")).toHaveLength(15);

    const cases = [
      ["leave", ["approve"]],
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

    for (const [kind, actions] of cases) {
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
      const requiredTail =
        kind === "supervision" ? ["handover", "accept"]
        : ["onboard", "regularize", "transfer", "offboard"].includes(kind) ? ["register"]
        : kind === "repair"
          ? ["repair", "accept", "rate"]
          : kind === "asset"
            ? ["issue", "sign", "return", "inspect"]
            : kind === "project"
              ? ["handover", "confirm", "accept"]
              : [];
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
