import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import "@testing-library/jest-dom/vitest";
import { describe, expect, it, vi } from "vitest";
import type { OrganizationService } from "../api/services/organizationService";
import { OrganizationPage } from "./OrganizationPage";
import type { AppRuntime } from "../app/appRuntime";
import type { OfficeService } from "../api/services/officeService";

it("reassigns only from exception metadata", async () => {
  const office = {
    exceptions: vi.fn().mockResolvedValue({
      items: [
        {
          id: 1,
          version: 3,
          number: "HX-1",
          step_id: 4,
          step_order: 2,
          reviewer_name: "原主管",
          reason: "不应展示",
          candidates: [{ id: 7, name: "新主管" }],
        },
      ],
      total: 1,
    }),
    reassign: vi.fn(),
  } as unknown as OfficeService;
  render(
    <OrganizationPage
      service={createService()}
      organizationId={1}
      cache={createCache()}
      office={office}
    />,
  );
  await screen.findByText(/HX-1/);
  expect(screen.queryByText("不应展示")).toBeNull();
  const person = userEvent.setup();
  await person.selectOptions(screen.getByLabelText("新负责人"), "7");
  await person.type(screen.getByLabelText("改派原因"), "人员调岗");
  await person.click(screen.getByText("确认改派"));
  expect(office.reassign).toHaveBeenCalledOnce();
});

function createCache() {
  return {
    get: vi.fn(),
    invalidateOrganization: vi.fn(),
    set: vi.fn(),
  };
}

function createStructure(revision = 4) {
  return {
    organization_id: 7,
    revision,
    units: [
      {
        id: 1,
        parent_id: null,
        name: "衡序设计",
        code: "root",
        sort_order: 0,
        is_active: true,
      },
      {
        id: 2,
        parent_id: 1,
        name: "产品部",
        code: "product",
        sort_order: 1,
        is_active: true,
      },
    ],
    positions: [
      {
        id: 8,
        unit_id: 2,
        title: "产品经理",
        level: "P6",
        sort_order: 1,
        is_active: true,
      },
    ],
    placements: [
      {
        membership_id: 11,
        unit_id: 2,
        position_id: 8,
        manager_membership_id: null,
      },
    ],
    people: [
      {
        membership_id: 11,
        user_id: 5,
        username: "Keyou430",
        email: "keyou@example.com",
        role: "manager",
        member_type: "internal",
      },
    ],
  };
}

function createService(overrides: Partial<OrganizationService> = {}): OrganizationService {
  return {
    createPosition: vi.fn(),
    createUnit: vi.fn(),
    deletePosition: vi.fn(async () => undefined),
    deleteUnit: vi.fn(async () => undefined),
    getStructure: vi.fn(async () => createStructure()),
    updatePlacement: vi.fn(),
    updatePlacementsBatch: vi.fn(),
    updatePosition: vi.fn(),
    updateUnit: vi.fn(),
    updateMember: vi.fn(),
    listRoles: vi.fn(async () => [{ name: "user", permissions: ["org:read"] }]),
    ...overrides,
  } as OrganizationService;
}

describe("OrganizationPage", () => {
  it("loads organization structure into an organization-scoped cache", async () => {
    const cache = createCache();
    const service = createService();

    render(<OrganizationPage cache={cache} organizationId={7} service={service} canManage />);

    expect(screen.getByText("正在加载组织架构")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "组织架构" })).toBeInTheDocument();
    expect(await screen.findByText("结构版本 4")).toBeInTheDocument();
    expect(
      within(screen.getByLabelText("组织单元")).getByText("产品部", { selector: "strong" }),
    ).toBeInTheDocument();
    expect(
      within(screen.getByLabelText("组织职位")).getByText("产品经理", { selector: "strong" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Keyou430", { selector: "strong" })).toBeInTheDocument();
    expect(cache.get).toHaveBeenCalledWith(7, ["organization", "structure"]);
    expect(cache.set).toHaveBeenCalledWith(
      7,
      ["organization", "structure"],
      expect.objectContaining({ revision: 4 }),
    );
  });

  it("fails closed without an organization context", async () => {
    const service = createService();

    render(<OrganizationPage cache={createCache()} organizationId={null} service={service} />);

    expect(await screen.findByText("没有组织架构访问权限")).toBeInTheDocument();
    expect(service.getStructure).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "刷新组织架构" })).toBeDisabled();
  });

  it("creates a department with the visible parent and current revision", async () => {
    const service = createService();
    const user = userEvent.setup();
    render(
      <OrganizationPage cache={createCache()} organizationId={7} service={service} canManage />,
    );
    await user.type(await screen.findByLabelText("部门名称"), "研发部");
    await user.type(screen.getByLabelText("部门编码"), "rd");
    await user.click(screen.getByRole("button", { name: "新建部门" }));
    expect(service.createUnit).toHaveBeenCalledWith({
      name: "研发部",
      code: "rd",
      parent_id: 1,
      expected_revision: 4,
    });
  });

  it("deletes a position with the expected revision and invalidates only the current organization", async () => {
    const cache = createCache();
    const service = createService();
    const user = userEvent.setup();

    render(<OrganizationPage cache={cache} organizationId={7} service={service} canManage />);

    const positions = await screen.findByLabelText("组织职位");
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    await user.click(within(positions).getByRole("button", { name: "删除 产品经理 职位" }));
    confirm.mockRestore();

    await waitFor(() =>
      expect(service.deletePosition).toHaveBeenCalledWith(8, {
        expected_revision: 4,
      }),
    );
    expect(cache.invalidateOrganization).toHaveBeenCalledWith(7);
  });

  it("defaults to read-only and hides position deletion without org admin permission", async () => {
    render(<OrganizationPage cache={createCache()} organizationId={7} service={createService()} />);
    const positions = await screen.findByLabelText("组织职位");
    expect(within(positions).queryByRole("button", { name: "删除 产品经理 职位" })).toBeNull();
  });

  it("uses the refreshed structure revision after each consecutive placement save", async () => {
    let revision = 4;
    const service = createService({
      getStructure: vi.fn(async () => createStructure(revision)),
      updatePlacement: vi.fn(async () => {
        revision += 1;
        return createStructure(revision);
      }),
    });
    const user = userEvent.setup();
    render(
      <OrganizationPage cache={createCache()} organizationId={7} service={service} canManage />,
    );
    const members = await screen.findByLabelText("组织成员");
    const save = within(members).getByRole("button", { name: "保存归属" });
    await user.click(save);
    await screen.findByText("结构版本 5");
    await user.click(within(members).getByRole("button", { name: "保存归属" }));
    await screen.findByText("结构版本 6");
    expect(service.updatePlacement).toHaveBeenNthCalledWith(
      1,
      11,
      expect.objectContaining({ expected_revision: 4 }),
    );
    expect(service.updatePlacement).toHaveBeenNthCalledWith(
      2,
      11,
      expect.objectContaining({ expected_revision: 5 }),
    );
  });

  it("keeps the current structure visible on revision conflict", async () => {
    const conflict = Object.assign(new Error("Conflict"), { status: 409 });
    const service = createService({
      deletePosition: vi.fn(async () => {
        throw conflict;
      }),
    });
    const user = userEvent.setup();

    render(
      <OrganizationPage cache={createCache()} organizationId={7} service={service} canManage />,
    );

    const positions = await screen.findByLabelText("组织职位");
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    await user.click(within(positions).getByRole("button", { name: "删除 产品经理 职位" }));
    confirm.mockRestore();

    expect(await screen.findByText("组织架构版本已变化，请刷新后再试")).toBeInTheDocument();
    expect(
      within(screen.getByLabelText("组织职位")).getByText("产品经理", { selector: "strong" }),
    ).toBeInTheDocument();
  });
});

it("入职时仅允许选择有可用职位的部门", async () => {
  const runtime = {
    services: { audit: { listAuditEvents: vi.fn().mockResolvedValue({ items: [] }) } },
    auth: { store: {getState:()=>({user:{id:2}})}, client: { request: vi.fn().mockResolvedValue({ approval_levels: 1 }) } },
  } as unknown as AppRuntime;
  render(<OrganizationPage service={createService()} cache={createCache()}
    organizationId={7} canManage platformAdmin runtime={runtime} />);
  const form = within(await screen.findByRole("region", { name: "新员工入职" }));
  const submit = form.getByRole("button", { name: "创建并加入组织" });
  const user = userEvent.setup();
  await user.selectOptions(form.getByLabelText("部门"), "1");
  expect(submit).toBeDisabled();
  await user.selectOptions(form.getByLabelText("部门"), "2");
  expect(form.getByLabelText("职位")).toHaveValue("8");
  expect(submit).toBeEnabled();
});

it("不将不可见的主管误报为未指定，空筛选可恢复", async () => {
  const data = createStructure();
  const service = createService({ getStructure: vi.fn().mockResolvedValue({
    ...data, placements: data.placements.map(p => ({...p, manager_membership_id: 99})),
  }) });
  render(<OrganizationPage service={service} organizationId={7} cache={createCache()} />);
  expect(await screen.findByText(/已配置，姓名不可见/)).toBeVisible();
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("姓名或邮箱"), "no-match");
  expect(screen.getByText("没有匹配的成员")).toBeVisible();
  await user.click(screen.getByRole("button", {name: "清除筛选"}));
  expect(screen.getByText(/已配置，姓名不可见/)).toBeVisible();
});

it("只给超级管理员显示重置入口，使用账号 ID 而非成员编号", async () => {
  // jsdom 未实现原生对话框，测试只补齐可见性语义；浏览器验收使用原生实现。
  const dialogPrototype = HTMLDialogElement.prototype;
  dialogPrototype.showModal ??= function () { this.open = true; };
  dialogPrototype.close ??= function () { this.open = false; };
  const resetPassword = vi.fn().mockResolvedValue(undefined);
  const runtime = {
    services: {users: {resetPassword}, audit: {listAuditEvents: vi.fn().mockResolvedValue({items: []})}},
    auth: {store: {getState: () => ({user: {id: 2}})}, client: {request: vi.fn().mockResolvedValue({approval_levels: 1})}},
  } as unknown as AppRuntime;
  const props = {service:createService(), cache:createCache(), organizationId:7, runtime, canManage:true};
  const page = render(<OrganizationPage {...props}/>);
  await screen.findByLabelText("组织成员");
  expect(screen.queryByText("新员工入职")).toBeNull();
  expect(screen.queryByText("重置密码")).toBeNull();
  page.rerender(<OrganizationPage {...props} platformAdmin/>);
  const user = userEvent.setup();
  await user.click(await screen.findByText("重置密码"));
  const dialog = within(screen.getByRole("dialog", {name:"重置密码"}));
  const password = crypto.randomUUID();
  await user.type(dialog.getByLabelText("当前管理员密码"), crypto.randomUUID());
  await user.type(dialog.getByLabelText("新密码"), password);
  await user.type(dialog.getByLabelText("确认新密码"), password + "x");
  await user.click(dialog.getByText("确认更新密码"));
  expect(resetPassword).not.toHaveBeenCalled();
  await user.type(dialog.getByLabelText("确认新密码"), "{Backspace}");
  await user.click(dialog.getByText("确认更新密码"));
  expect(resetPassword).toHaveBeenCalledWith(5, expect.objectContaining({new_password:password}));
  expect(await dialog.findByText(/原有登录已失效/)).toBeVisible();
});
