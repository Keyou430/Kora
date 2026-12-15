import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import "@testing-library/jest-dom/vitest";
import { describe, expect, it, vi } from "vitest";
import type { SystemsAccessService } from "../api/services/systemsAccessService";
import { SystemsAccessPage } from "./SystemsAccessPage";

function createService(
  overrides: Partial<SystemsAccessService> = {},
): SystemsAccessService {
  return {
    listSystems: vi.fn(async () => ({
      items: [
        {
          code: "docs",
          name: "知识中心",
          category: "协作",
          path: "/systems?code=docs",
          enabled: true,
          description: "组织知识",
        },
      ],
    })),
    manageSystems: vi.fn(async () => ({
      items: [
        {
          code: "docs",
          name: "知识中心",
          category: "协作",
          path: "/systems?code=docs",
          enabled: false,
          description: "组织知识",
        },
      ],
    })),
    openSystem: vi.fn(async () => ({
      code: "docs",
      name: "知识中心",
      category: "协作",
      path: "/systems?code=docs",
      enabled: true,
      description: "组织知识",
    })),
    getSystemWorkspace: vi.fn(async () => ({
      work_items: [
        { id: 1, title: "采购方案", status: "进行中", description: "方案评审" },
      ],
      projects: [{ id: 2, name: "数字化升级", description: "" }],
      knowledge: [{ id: 3, title: "员工手册", type: "制度" }],
      actions: [
        { label: "发起申请", path: "/office?new=leave" },
        { label: "外部页面", path: "https://example.invalid" },
        { label: "协议跳转", path: "//example.invalid" },
      ],
    })),
    updateSystem: vi.fn(async (code, enabled) => ({
      code,
      name: "知识中心",
      category: "协作",
      path: "/systems?code=docs",
      enabled,
      description: "组织知识",
    })),
    getAccessMatrix: vi.fn(async () => ({
      roles: [
        {
          name: "manager",
          permissions: ["org:read"],
          scope: "DEPARTMENT" as const,
          editable: true,
          revision: 2,
        },
        {
          name: "admin",
          permissions: ["org:read"],
          scope: "ORGANIZATION" as const,
          editable: true,
          revision: 1,
        },
      ],
      permissions: [
        { code: "org:read", description: "查看组织", assignable: true },
        {
          code: "system:root",
          description: "平台固定权限",
          assignable: false,
        },
      ],
    })),
    updateRole: vi.fn(async (name, update) => ({
      name,
      ...update,
      editable: true,
    })),
    ...overrides,
  };
}

describe("SystemsAccessPage", () => {
  it("loads organization systems and reports an empty list", async () => {
    const service = createService({
      listSystems: vi.fn(async () => ({ items: [] })),
    });
    render(
      <SystemsAccessPage
        service={service}
        organizationId={2}
        role="user"
        section="systems"
      />,
    );

    expect(
      await screen.findByText("当前组织暂无可用系统入口。"),
    ).toBeInTheDocument();
    expect(service.listSystems).toHaveBeenCalledOnce();
  });

  it("loads all systems for administrators including disabled items", async () => {
    const service = createService();
    render(
      <SystemsAccessPage
        service={service}
        organizationId={2}
        role="admin"
        section="systems"
      />,
    );

    expect(await screen.findByText("已停用")).toBeInTheDocument();
    expect(service.manageSystems).toHaveBeenCalledOnce();
  });

  it("opens and filters the internal read-only workspace", async () => {
    const service = createService();
    render(
      <SystemsAccessPage
        service={service}
        organizationId={2}
        role="org_admin"
        section="systems"
      />,
    );

    await userEvent.click(await screen.findByRole("button", { name: "打开工作台" }));
    expect(await screen.findByText("采购方案")).toBeInTheDocument();
    expect(screen.getByText("数字化升级")).toBeInTheDocument();
    expect(screen.getByText("员工手册")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "发起申请" })).toHaveAttribute(
      "href",
      "/office?new=leave",
    );
    expect(screen.queryByRole("link", { name: "外部页面" })).toBeNull();
    expect(screen.queryByRole("link", { name: "协议跳转" })).toBeNull();
    expect(service.openSystem).toHaveBeenCalledWith("docs");
    expect(service.getSystemWorkspace).toHaveBeenCalledWith("docs");
    expect(screen.getByText(/不连接外部 CRM、ERP/)).toBeInTheDocument();

    await userEvent.type(screen.getByRole("searchbox"), "采购");
    expect(screen.queryByText("数字化升级")).not.toBeInTheDocument();
    expect(screen.getAllByText("没有匹配的内容")).toHaveLength(2);
  });

  it("restores a workspace from the /systems?code= route", async () => {
    const service = createService();
    window.history.replaceState({}, "", "/systems?code=docs");
    render(
      <SystemsAccessPage
        service={service}
        organizationId={2}
        role="org_admin"
        section="systems"
      />,
    );

    expect(await screen.findByText("采购方案")).toBeInTheDocument();
    expect(service.openSystem).toHaveBeenCalledWith("docs");
    window.history.replaceState({}, "", "/");
  });

  it("lets only admin edit manager and keeps fixed permissions locked", async () => {
    const service = createService();
    render(
      <SystemsAccessPage
        service={service}
        organizationId={2}
        role="admin"
        section="access"
      />,
    );

    await screen.findByRole("heading", { name: "manager" });
    const checkbox = screen.getAllByRole("checkbox", { name: /org:read/ })[0];
    expect(
      screen.getAllByRole("checkbox", { name: /system:root/ })[0],
    ).toBeDisabled();
    await userEvent.click(checkbox);
    await userEvent.click(
      screen.getByRole("button", { name: "保存角色权限" }),
    );
    await waitFor(() =>
      expect(service.updateRole).toHaveBeenCalledWith("manager", {
        permissions: [],
        scope: "DEPARTMENT",
        revision: 2,
      }),
    );
    expect(
      screen.getByRole("combobox", { name: "选择角色" }),
    ).toBeInTheDocument();
  });

  it("fails closed without organization context", async () => {
    const service = createService();
    render(
      <SystemsAccessPage
        service={service}
        organizationId={null}
        role="user"
        section="access"
      />,
    );

    expect(
      await screen.findByText("请先选择组织后再管理系统与权限。"),
    ).toBeInTheDocument();
    expect(service.getAccessMatrix).not.toHaveBeenCalled();
  });

  it("reloads the access matrix after a revision conflict", async () => {
    const conflict = Object.assign(new Error("conflict"), { status: 409 });
    const service = createService({
      updateRole: vi.fn(async () => {
        throw conflict;
      }),
    });
    render(
      <SystemsAccessPage
        service={service}
        organizationId={2}
        role="admin"
        section="access"
      />,
    );

    await screen.findByRole("heading", { name: "manager" });
    await userEvent.click(
      screen.getAllByRole("button", { name: "保存角色权限" })[0],
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "已重新加载最新版本",
    );
    expect(service.getAccessMatrix).toHaveBeenCalledTimes(2);
  });
});
