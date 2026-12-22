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
    getConnector: vi.fn(async () => ({ version: 1, count: 6 })),
    syncConnector: vi.fn(async () => ({ version: 2, count: 1, replayed: false })),
    getSystemWorkspace: vi.fn(async () => ({
      records: [{ external_id: "R-5", title: "客户续签", status: "待确认" }],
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
        { code: "projects:read", description: "查看项目", assignable: true },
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
  it("shows the authorized total, links only readable requests and clears them on organization change", async () => {
    const row = { id: 7, number: "HX-7", stage: "draft", kind: "leave", submitted_at: null,
      can_view: true, related_id: null };
    const data = { work_items: [], projects: [], knowledge: [] };
    const service = createService({
      getSystemWorkspace: vi.fn().mockResolvedValueOnce({
        ...data, office_requests: { total: 9, items: [row, { ...row, id: 8, number: "HX-8", can_view: false }] },
      }).mockResolvedValue({ ...data, office_requests: { total: 0, items: [] } }),
    });
    window.history.replaceState({}, "", "/systems?code=docs");
    const page = (org: number) => <SystemsAccessPage service={service} organizationId={org} role="user" section="systems" />;
    const { rerender } = render(page(1));
    expect(await screen.findByText("HX-7")).toBeInTheDocument();
    expect(screen.getByText("HX-8")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /业务单据.*9/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "查看详情" })).toHaveAttribute("href", "/office?requestId=7");
    rerender(page(2));
    expect(screen.queryByText("HX-7")).toBeNull();
    expect(await screen.findByText("当前条件下没有可见单据。")).toBeInTheDocument();
    window.history.replaceState({}, "", "/systems");
  });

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
    expect(screen.getByText("客户续签")).toBeInTheDocument();
    expect(screen.queryByText("管理同步")).not.toBeInTheDocument();

    await userEvent.type(screen.getByRole("searchbox"), "采购");
    expect(screen.queryByText("数字化升级")).not.toBeInTheDocument();
    expect(screen.getAllByText("没有匹配的内容")).toHaveLength(3);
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
    expect(service.getSystemWorkspace).toHaveBeenCalledWith("docs");
    window.history.replaceState({}, "", "/");
  });

  it("lets admin add a permission to manager and keeps fixed permissions locked", async () => {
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
    const checkbox = screen.getAllByRole("checkbox", {
      name: /projects:read/,
    })[0];
    expect(
      screen.getAllByRole("checkbox", { name: /system:root/ })[0],
    ).toBeDisabled();
    await userEvent.click(checkbox);
    await userEvent.click(
      screen.getByRole("button", { name: "保存角色权限" }),
    );
    await waitFor(() =>
      expect(service.updateRole).toHaveBeenCalledWith("manager", {
        permissions: ["org:read", "projects:read"],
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

  it("allows org_admin to inspect roles without edit controls", async () => {
    const service = createService();
    render(
      <SystemsAccessPage
        service={service}
        organizationId={2}
        role="org_admin"
        section="access"
      />,
    );

    await screen.findByRole("heading", { name: "manager" });
    expect(
      screen.getAllByRole("checkbox", { name: /projects:read/ })[0],
    ).toBeDisabled();
    expect(
      screen.queryByRole("button", { name: "保存角色权限" }),
    ).not.toBeInTheDocument();
  });

  it("hides access matrix from a user and does not request it", async () => {
    const service = createService();
    render(
      <SystemsAccessPage
        service={service}
        organizationId={2}
        role="user"
        section="access"
      />,
    );

    expect(
      await screen.findByText("只有组织管理员可以查看角色权限。"),
    ).toBeInTheDocument();
    expect(service.getAccessMatrix).not.toHaveBeenCalled();
  });

  it("switches selected roles and filters permission descriptions", async () => {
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
    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "选择角色" }),
      "admin",
    );
    expect(await screen.findByRole("heading", { name: "admin" })).toBeInTheDocument();

    await userEvent.type(screen.getByRole("searchbox"), "固定权限");
    expect(screen.getByRole("checkbox", { name: /system:root/ })).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: /projects:read/ })).toBeNull();
  });

  it("keeps disabled systems unavailable for opening", async () => {
    const service = createService({
      listSystems: vi.fn(async () => ({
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
    });
    render(
      <SystemsAccessPage
        service={service}
        organizationId={2}
        role="user"
        section="systems"
      />,
    );

    expect(await screen.findByText("已停用")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "打开工作台" })).toBeDisabled();
  });

  it("toggles system availability and updates the displayed state", async () => {
    const service = createService({
      manageSystems: vi.fn(async () => ({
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
    });
    render(
      <SystemsAccessPage
        service={service}
        organizationId={2}
        role="org_admin"
        permissions={["systems:manage"]}
        section="systems"
      />,
    );

    await userEvent.click(await screen.findByRole("button", { name: "停用" }));
    expect(service.updateSystem).toHaveBeenCalledWith("docs", false);
    expect(await screen.findByText("已停用")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "启用" })).toBeInTheDocument();
  });

  it("shows authorization errors when opening a system fails", async () => {
    const forbidden = Object.assign(new Error("forbidden"), { status: 403 });
    const service = createService({
      openSystem: vi.fn(async () => {
        throw forbidden;
      }),
    });
    render(
      <SystemsAccessPage
        service={service}
        organizationId={2}
        role="user"
        section="systems"
      />,
    );

    await userEvent.click(await screen.findByRole("button", { name: "打开工作台" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "没有该系统的访问权限",
    );
    expect(service.getSystemWorkspace).not.toHaveBeenCalled();
  });

  it("reports workspace load failures after open authorization succeeds", async () => {
    const failure = Object.assign(new Error("offline"), { status: 500 });
    const service = createService({
      getSystemWorkspace: vi.fn(async () => {
        throw failure;
      }),
    });
    render(
      <SystemsAccessPage
        service={service}
        organizationId={2}
        role="user"
        section="systems"
      />,
    );

    await userEvent.click(await screen.findByRole("button", { name: "打开工作台" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "打开系统失败，请稍后重试",
    );
    expect(service.openSystem).toHaveBeenCalledWith("docs");
  });

  it("shows a save error for non-conflict failures", async () => {
    const failure = Object.assign(new Error("offline"), { status: 500 });
    const service = createService({
      updateRole: vi.fn(async () => {
        throw failure;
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
      screen.getByRole("button", { name: "保存角色权限" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "保存失败，请稍后重试",
    );
    expect(service.getAccessMatrix).toHaveBeenCalledOnce();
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

it("打开子系统新增历史记录，返回列表后清除工作区", async () => {
  window.history.replaceState({}, "", "/systems");
  const service = createService();
  render(<SystemsAccessPage service={service} organizationId={7} role="user" section="systems" />);
  const length = window.history.length;
  await userEvent.click(await screen.findByRole("button", {name:"打开工作台"}));
  await screen.findByText("采购方案");
  expect(window.history.length).toBe(length + 1);
  window.history.back();
  await waitFor(() => expect(screen.queryByText("采购方案")).toBeNull());
  expect(window.location.search).toBe("");
});
