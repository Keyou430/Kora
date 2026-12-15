import { afterAll, beforeAll, expect, test, vi } from "vitest";
import html from "../index.html?raw";

const getLegacyBootstrap = vi.fn(async () => ({
  portal: {
    services: { items: ["行政申请", "日程预约"] },
    news: { items: ["首条资讯", { id: 49, title: "部门动态", body: "周报", source: "部门周刊" }] },
    preferences: { system_layouts: { "办公行政类": [{ code: "office", x: 0, y: 0 }] } },
  },
}));
const user = { id: 7, username: "member", roles: ["user"], is_active: true };
const listUsers = vi.fn(async () => ({ items: [user], total: 1 }));
const updateUser = vi.fn(async () => ({}));
const deleteUser = vi.fn(async () => ({}));
const createUser = vi.fn(async () => ({}));
const listAuditEvents = vi.fn(async () => ({ items: [], total: 50 }));
const listAnnouncements = vi.fn(async () => ({ items: [{ id: 23, title: "公告" }], total: 50 }));
const withdrawAnnouncement = vi.fn(async () => ({}));
const createPublishedAnnouncement = vi.fn(async () => ({ id: 24 }));
const prepareAttachment = vi.fn(async () => ({ id: 45, title: "附件", content: "摘要" }));
const login = vi.fn(async () => { throw new Error("登录失败"); });
const createSession = vi.fn(async () => ({ id: 41, title: "新会话" }));
const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
const system = {
  code: "oa",
  name: "OA 办公",
  category: "办公行政类",
  path: "/systems?code=oa",
  enabled: true,
  description: "内部办公资料筛选工作台",
};
const el = (selector: string) => document.querySelector<HTMLElement>(selector)!;
const click = (selector: string) => el(selector).click();
const tab = (name: string) => click('[data-admin-panel="' + name + '"]');
const change = (id: string) => el("#" + id).dispatchEvent(new Event("change", { bubbles: true }));

beforeAll(async () => {
  document.body.innerHTML = new DOMParser().parseFromString(html, "text/html").body.innerHTML;
  const services = document.createElement("button");
  services.dataset.openAssetCenter = "services";
  document.body.append(services);
  vi.stubGlobal("scrollTo", vi.fn());
  vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener() {} }));
  vi.stubGlobal("ResizeObserver", class { observe = vi.fn(); disconnect = vi.fn(); });
  vi.stubGlobal("confirm", () => true);
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = new URL(String(input), "http://localhost");
    if (url.pathname === "/api/systems")
      return Response.json({ items: [system] });
    if (url.pathname === "/api/systems/oa/open")
      return Response.json(system);
    if (url.pathname === "/api/systems/oa/workspace")
      return Response.json({ work_items: [], projects: [], knowledge: [], people: [] });
    return new Response("{}", { status: 401 });
  }));
  vi.stubGlobal("GridStack", { init: (_options: unknown, grid: HTMLElement) => ({
    on: (event: string, callback: () => void) => grid.addEventListener(event, callback),
    destroy: vi.fn(),
    batchUpdate: vi.fn(),
    makeWidget: (widget: HTMLElement) => grid.append(widget),
    engine: {
      get nodes() {
        return Array.from(grid.children, (el, x) => ({ el, x, y: 0 }));
      },
    },
  }) });
  vi.stubGlobal("App", { components: {} });
  vi.stubGlobal("__contractAuth", {
    login,
    fetchMe: async () => ({ id: 1, username: "operator", roles: ["admin"] }),
  });
  vi.stubGlobal("__agentRuntime", { services: {
    users: { listUsers, updateUser, deleteUser, createUser },
    audit: { listAuditEvents },
    enterprise: { getLegacyBootstrap, listAnnouncements, withdrawAnnouncement, createPublishedAnnouncement },
    chat: { createSession, prepareAttachment },
  } });
  await import("./app.js");
});

afterAll(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  document.body.replaceChildren();
  localStorage.clear();
});

test("切换审计与公告页后翻页，切换过滤条件时回到第一页", async () => {
  for (const name of ["audit", "news"]) {
    const prefix = name === "audit" ? "adminAudit" : "adminNews";
    const list = name === "audit" ? listAuditEvents : listAnnouncements;
    tab(name);
    await vi.waitFor(() => expect(list).toHaveBeenCalledWith(expect.objectContaining({ page: 1 })));
    click("#" + prefix + "PageNext");
    expect(list).toHaveBeenLastCalledWith(expect.objectContaining({ page: 2 }));
    await vi.waitFor(() => expect(el("#" + prefix + "PagePrev")).not.toHaveProperty("disabled", true));
    click("#" + prefix + "PagePrev");
    expect(list).toHaveBeenLastCalledWith(expect.objectContaining({ page: 1 }));
  }
  click("#adminAuditRefresh");
  change("adminAuditDecision");
  expect(listAuditEvents).toHaveBeenLastCalledWith(expect.objectContaining({ page: 1 }));
});

test("未接入的管理接口不向网络发送请求，切换、筛选与翻页仍可操作", () => {
  const before = vi.mocked(fetch).mock.calls.length;
  for (const name of ["aiquery", "sessions", "anomalies"]) tab(name);
  for (const prefix of ["adminAIQuery", "adminSession"]) {
    for (const suffix of ["Refresh", "PageNext", "PagePrev"]) click("#" + prefix + suffix);
  }
  for (const id of ["adminAIQueryDecision", "adminAIQueryRisk", "adminSessionActiveOnly"]) change(id);
  expect(fetch).toHaveBeenCalledTimes(before);
  expect(warn).toHaveBeenCalledWith("Frontend contract missing.", expect.anything());
});

test("管理员操作使用当前行的账号并在提交后重新载入", async () => {
  tab("users");
  await vi.waitFor(() => expect(el("[data-admin-toggle]")).toBeTruthy());
  const count = listUsers.mock.calls.length;
  click("[data-admin-toggle]");
  await vi.waitFor(() => expect(listUsers).toHaveBeenCalledTimes(count + 1));
  expect(updateUser).toHaveBeenCalledWith(7, expect.objectContaining({ is_active: false }));
  click("[data-admin-delete]");
  await vi.waitFor(() => expect(listUsers).toHaveBeenCalledTimes(count + 2));
  expect(deleteUser).toHaveBeenCalledWith(7);
  (el("#adminUsername") as HTMLInputElement).value = "new-member";
  (el("#adminPassword") as HTMLInputElement).value = crypto.randomUUID();
  el("#adminUserForm").dispatchEvent(new Event("submit", { cancelable: true }));
  await vi.waitFor(() => expect(listUsers).toHaveBeenCalledTimes(count + 3));
  expect(createUser).toHaveBeenCalledOnce();
});

test("门户切换分组与服务后保留正确的服务编号", async () => {
  await vi.waitFor(() => expect(getLegacyBootstrap).toHaveBeenCalled());
  await vi.waitFor(() => expect(fetch).toHaveBeenCalledWith(expect.stringContaining("/api/systems"), expect.anything()));
  await vi.waitFor(() => expect(el("#systemGrid").textContent).toContain("OA 办公"));
  el("#systemGrid .grid-stack").dispatchEvent(new Event("change"));
  click('[data-category="人力组织类"]');
  expect(el('[data-category="人力组织类"]').classList.contains("active")).toBe(true);
  click('[data-category="办公行政类"]');
  expect(el("#systemGrid").textContent).toContain("OA 办公");
  click("#portal-personal .card:nth-child(2) .card-link");
  expect(el("#newsSubGrid").textContent).toContain("部门周刊");
  click("[data-close-news-sub]");
  click('[data-open-asset="news:49"]');
  expect(el("#newsDetail").textContent).toContain("周报");
  click('[data-open-asset="news:1"]');
  expect(el("#newsDetail").textContent).toContain("首条资讯");
  click('[data-open-asset-center="services"]');
  click('[data-service-category="服务分类"]');
  const button = el('[data-open-asset="services:service-2"]');
  expect(button.textContent).toContain("日程预约");
  button.click();
  expect(el("#servicesDetail").textContent).toContain("日程预约");
  click('.nav-main[data-view="portal"]');
});

test("新会话创建失败时不添加附件或资料，不误报成功", async () => {
  const target = el("#chatInput");
  const file = new File(["内容"], "申请附件.txt");
  createSession.mockRejectedValueOnce(new Error("会话创建失败"));
  const drop = (files: File[]) => target.dispatchEvent(Object.assign(new Event("drop"), {
    dataTransfer: { files, getData: () => JSON.stringify({ name: "未添加的资料", ref: "12" }) },
  }));
  drop([file]);
  drop([]);
  await vi.waitFor(() => expect(el("#toast").textContent).toContain("会话创建失败"));
  expect(prepareAttachment).not.toHaveBeenCalled();
  expect(el("#contextChipsWrap").textContent).not.toContain("未添加的资料");
});

test("首次拖入两个知识项共用同一会话，重复项不重复显示", async () => {
  function drop(name: string) {
    const dataTransfer = { files: [], getData: () => JSON.stringify({ kind: "kb", name, ref: name }) };
    el("#chatInput").dispatchEvent(Object.assign(new Event("drop", { cancelable: true }), { dataTransfer }));
  }
  const before = createSession.mock.calls.length;
  drop("会议手册");
  drop("审批指南");
  await vi.waitFor(() => expect(el("#contextChipsWrap").textContent).toContain("审批指南"));
  drop("会议手册");
  expect(createSession).toHaveBeenCalledTimes(before + 1);
  expect(el("#contextChipsWrap").textContent?.match(/会议手册/g)).toHaveLength(1);
});

test("发布和撤回公告后同步刷新列表", async () => {
  tab("news");
  await vi.waitFor(() => expect(el("[data-news-delete]")).toBeTruthy());
  const before = listAnnouncements.mock.calls.length;
  click("[data-news-delete]");
  await vi.waitFor(() => expect(withdrawAnnouncement).toHaveBeenCalledWith(23));
  await vi.waitFor(() => expect(listAnnouncements.mock.calls.length).toBeGreaterThan(before));
  click("#adminNewsAddBtn");
  (el("#adminNewsTitle") as HTMLInputElement).value = "会务";
  el("#adminNewsForm").dispatchEvent(new Event("submit", { cancelable: true }));
  await vi.waitFor(() => expect(createPublishedAnnouncement).toHaveBeenCalledOnce());
  await vi.waitFor(() => expect(listAnnouncements.mock.calls.length).toBeGreaterThan(before + 1));
});

test("拖放和选择附件都关联当前会话", async () => {
  const input = el("#chatFileInput") as HTMLInputElement;
  const files = [new File(["内容"], "记录.txt", { type: "text/plain" })];
  Object.defineProperty(input, "files", { value: files, configurable: true });
  change("chatFileInput");
  el("#chatInput").dispatchEvent(Object.assign(new Event("drop"), { dataTransfer: { files } }));
  await vi.waitFor(() => expect(prepareAttachment).toHaveBeenCalledTimes(2));
  expect(el("#contextChipsWrap").textContent).toContain("记录.txt");
});

test("知识库选择完成后再显示成功提示", async () => {
  click('[data-plus-action="pick-kb"]');
  const card = document.createElement("div");
  card.className = "kb-card";
  card.innerHTML = '<h3>部门资料</h3><button data-knowledge-rename="37"></button>';
  el("#aiLeftBottom").append(card);
  card.click();
  await vi.waitFor(() => expect(el("#toast").textContent).toContain("已添加上下文"));
  expect(el("#contextChipsWrap").textContent).toContain("部门资料");
});

test("编辑对话框撤回时使用当前公告编号，发布后刷新首页", async () => {
  tab("news");
  await vi.waitFor(() => expect(el("[data-news-edit]")).toBeTruthy());
  const before = withdrawAnnouncement.mock.calls.length;
  click("[data-news-edit]");
  click("#adminNewsDeleteBtn");
  expect(withdrawAnnouncement).toHaveBeenCalledTimes(before + 1);
  expect(withdrawAnnouncement).toHaveBeenLastCalledWith(23);
  const posted = createPublishedAnnouncement.mock.calls.length;
  el("#noticePublishForm").dispatchEvent(new Event("submit", { cancelable: true }));
  await vi.waitFor(() => expect(createPublishedAnnouncement).toHaveBeenCalledTimes(posted + 1));
  await vi.waitFor(() => expect(el("#toast").textContent).toContain("公告已发布"));
});

test("角色及重置弹窗只针对所选用户，未提供密码服务时不显示成功", async () => {
  tab("users");
  await vi.waitFor(() => expect(el("[data-admin-roles]")).toBeTruthy());
  click("[data-admin-roles]");
  await vi.waitFor(() => expect(el("#adminKbAuthModal").classList.contains("show")).toBe(true));
  expect(el("#adminKbAuthUserName").textContent).toBe(user.username);
  click("[data-admin-reset-pwd]");
  click("#adminResetPwdConfirmBtn");
  await vi.waitFor(() => expect(el("#toast").textContent).toContain("尚未纳入"));
  expect(el("#adminResetPwdOutput").textContent).toBe("");
});

test("从会话菜单发起新会话，创建完成时恢复按钮", async () => {
  const before = createSession.mock.calls.length;
  click('[data-kb-sub-link="sessions"]');
  click("#newChatSession");
  await vi.waitFor(() => expect(createSession).toHaveBeenCalledTimes(before + 1));
  await vi.waitFor(() => expect(el("#newChatSession")).toHaveProperty("disabled", false));
});

test("自定义网站拒绝空地址并保留编辑状态", () => {
  click("#customWebsiteAdd");
  const field = el('[data-custom-website-field="name"]');
  field.closest("form")!.dispatchEvent(new Event("submit", { cancelable: true }));
  expect(el("[data-custom-website-error]").textContent).not.toBe("");
});

test("登录失败、注册与改密未接入时分别展示错误，退出后清理本地会话", async () => {
  const submit = (id: string) => el(id).dispatchEvent(new Event("submit", { cancelable: true }));
  for (const selector of ["#loginUsername", "#loginPassword", "#cpCurrentPassword", "#cpNewPassword", "#cpConfirmPassword"]) {
    (el(selector) as HTMLInputElement).value = "form-value";
  }
  submit("#loginForm");
  await vi.waitFor(() => expect(el("#loginError").textContent).toContain("登录失败"));
  expect(login).toHaveBeenCalledOnce();
  click("#loginSwitchBtn");
  (el("#loginUsername") as HTMLInputElement).value = "new-member";
  (el("#loginPassword") as HTMLInputElement).value = crypto.randomUUID();
  submit("#loginForm");
  expect(el("#loginError").textContent).toContain("注册接口");
  submit("#changePasswordForm");
  expect(el("#changePasswordError").textContent).toContain("修改密码接口");
  click("#logoutButton");
  await vi.waitFor(() => expect(el("#toast").textContent).toContain("已安全退出"));
  expect(localStorage.getItem("collab-chat-sessions")).toBeNull();
});

test("旧门户系统卡片打开前复核权限并加载筛选工作台", async () => {
  click('.nav-main[data-view="portal"]');
  await vi.waitFor(() => expect(el("#systemGrid").textContent).toContain("OA 办公"));
  click("#systemGrid .system-card");
  await vi.waitFor(() => expect(fetch).toHaveBeenCalledWith(
    expect.stringContaining("/api/systems/oa/open"),
    expect.objectContaining({ method: "POST" }),
  ));
  await vi.waitFor(() => expect(fetch).toHaveBeenCalledWith(
    expect.stringContaining("/api/systems/oa/workspace"),
    expect.anything(),
  ));
});
