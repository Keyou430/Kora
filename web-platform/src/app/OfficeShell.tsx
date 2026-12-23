import { type ReactNode, lazy, Suspense, useCallback, useEffect, useState, useSyncExternalStore } from "react";
import type { AppRuntime } from "./appRuntime";
import type { UserResponse } from "../api/services/authService";
import { OfficePage } from "../pages/OfficePage";
import { ReportReviewPage } from "../pages/PipelinePage";
import { InboxPage } from "../pages/InboxPage";
import { ChatPage } from "../pages/ChatPage";
import { PortalPage } from "../pages/PortalPage";
import { OrganizationPage } from "../pages/OrganizationPage";
import { OfficeIcon } from "../pages/OfficeIcon";
import { OfficeDialog } from "../pages/officeUi";
import { Brand } from "../pages/OfficeArt";
import { BusinessPage } from "../pages/BusinessPage";
import { OfficeAssistant } from "../pages/OfficeAssistant";
import { WorkspaceTools } from "../pages/WorkspaceTools";
import { SystemsAccessPage } from "../pages/SystemsAccessPage";
import { InsightsPage, SearchBox } from "../pages/OfficeOverview";
import { appRoutes } from "./routes";
import { useCommand, useOfficeQuery } from "../pages/officeHooks";
import "./office.css";
import "./workspace.css";
import "./officeNavigation.css";
import "./officeTasks.css";

const MessagesPage = lazy(async () => ({ default: (await import("../pages/MessagesPage")).MessagesPage }));

const navigationGroups = [
  { label: "个人办公", ids: ["portal", "inbox", "office", "messages"] },
  { label: "业务与协作", ids: ["services", "projects", "calendar", "insights"] },
  { label: "知识与助手", ids: ["library", "assistant", "chat"] },
  { label: "管理", ids: ["users", "organization", "systems", "access"] },
];

type Props = { runtime: AppRuntime; route: string; reviewId?: string; children?: ReactNode };
export function OfficeShell({ runtime, route, reviewId, children }: Props) {
  const store = runtime.auth.store;
  const state = useSyncExternalStore(store.subscribe, store.getState);
  const cmd = useCommand();
  useEffect(() => {
    document.title = "衡序 · 企业智能协同平台";
  }, []);
  if (!state.user || !state.organizationId) {
    return (
      <div className="hx">
        <form
          className="hx-card hx-login hx-form"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            void cmd.run(async () => {
              await store.login({
                username: String(f.get("name")),
                password: String(f.get("pass")),
              });
            });
          }}
        >
          <Brand />
          <h2>登录企业工作台</h2>
          <label>
            账号
            <input required name="name" autoComplete="username" />
          </label>
          <label>
            密码
            <input required name="pass" type="password" autoComplete="current-password" />
          </label>
          {cmd.error && <p role="alert">登录失败，请检查账号、密码或网络状态。</p>}
          <button type="submit" className="hx-primary" disabled={cmd.pending}>
            登录
          </button>
        </form>
      </div>
    );
  }
  return (
    <Workspace
      key={state.organizationId + ":" + state.user.membership_id}
      runtime={runtime}
      route={route}
      reviewId={reviewId}
      user={state.user}
    >
      {children}
    </Workspace>
  );
}

function Workspace({ runtime, route, user, reviewId, children }: Props & { user: UserResponse }) {
  const { auth, services } = runtime;
  const capabilities = useCallback(
    () => auth.client.request<{model: boolean}>("/api/office/capabilities"), [auth.client],
  );
  const service = services.office;
  const org = user.organization_id;
  const [revision, bump] = useState(0);
  const [menuOpen, setMenuOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(() => sessionStorage.getItem("kora:nav-collapsed") === "1");
  const cmd = useCommand();
  useEffect(() => {
    const changed = () => {
      auth.cache.invalidateOrganization(org);
      bump((v) => v + 1);
    };
    window.addEventListener("office:changed", changed);
    return () => window.removeEventListener("office:changed", changed);
  }, [auth, org]);
  const { value: companies } = useOfficeQuery(
    useCallback(() => service.organizations(), [service]),
  );
  const role = user.role.toLowerCase();
  const canOpenSystems =
    (user.permissions.includes("systems:read") &&
      user.permissions.includes("systems:access")) ||
    role === "admin" ||
    role === "org_admin";
  const specialLinks = [
    ...(canOpenSystems ? ["systems"] : []),
    ...(role === "admin" || role === "org_admin" ? ["access"] : []),
  ];
  const officeAllowed = user.member_type === "internal" && (user.permissions.includes("office:apply") || specialLinks.length > 0);
  // 会话只要求聊天授权，不为仅有聊天权限的成员加载办公搜索和待办。
  // 二级页面保留独立授权。无办公权限的用户不能借深链接加载搜索、待办等数据。
  const page = children ? appRoutes.find((item) => item.id === route) : undefined;
  const pageAllowed = page?.permissions.every((permission) => user.permissions.includes(permission)) ?? false;
  const allowed = pageAllowed || officeAllowed || (route === "chat" && user.permissions.includes("chat:use"));
  const canReassign = user.permissions.includes("office:reassign");
  const admin = user.permissions.includes("org:admin");
  const draftKey="kora:draft:"+org+":"+user.membership_id;
  // 两端共用授权结果，特殊入口仍按原有的角色和权限组合判断。
  const groups = navigationGroups.map(({ label, ids }) => ({
    label,
    links: ids.flatMap(id => appRoutes.filter(r => {
      if (r.id !== id || (!officeAllowed && id !== "chat")) return false;
      if (id === "users" && role !== "admin") return false;
      if (id === "systems" || id === "access") return specialLinks.includes(id);
      return r.permissions.every(permission => user.permissions.includes(permission));
    })),
  })).filter(group => group.links.length);
  const canOpen = pageAllowed || groups.some(group => group.links.some(link => link.id === route));
  const hasMore = groups.length > 1;
  // 项目、组织和报告等独立页面已有 main，外壳只为其余页面补齐主区域。
  const needsMain = ["portal", "services", "insights", "office", "messages"].includes(route)
    || (route === "inbox" && reviewId === undefined);
  function navigation(sheet = false) {
    return groups.map(({ label, links }) => (
      <div className="hx-nav-group" key={label} data-main={label === groups[0].label}>
        <span className="hx-nav-heading">{label}</span>
        {links.map(({ id, label: text, path }) => {
          const routeLabel = id === "organization" ? "组织管理" : text;
          const name = id === "portal" ? "工作台" : routeLabel;
          return (
            <a href={path} key={id} title={name} aria-label={name} aria-current={route === id ? "page" : undefined}>
              <OfficeIcon id={id}/><span className="hx-nav-text">{name}</span>
              {!sheet && (id === "inbox" || id === "messages") &&
                <Counter key={revision} service={service} source={id} />}
            </a>
          );
        })}
      </div>
    ));
  }
  return (
    <div className={"hx hx-workspace" + (collapsed ? " hx-collapsed" : "")}>
      <div className="hx-top">
        <Brand />
        <select
          aria-label="公司"
          value={org}
          disabled={cmd.pending}
          onChange={(e) => {
            const next = Number(e.target.value);
            void cmd.run(async () => {
              await auth.store.switchOrganization({ organization_id: next });
              window.location.replace("/portal");
            });
          }}
        >
          {companies?.items.map((c) => (
            <option value={c.organization_id} key={c.organization_id}>
              {c.organization_name}
            </option>
          ))}
        </select>
        {officeAllowed&&!cmd.pending&&<SearchBox service={service}/>}
        <div className="hx-person" title={user.username}>
          <span aria-hidden="true">{Array.from(user.username)[0]?.toUpperCase()}</span>
          <b>{user.username}</b>
        </div>
        <button className="hx-icon-btn" title="退出" aria-label="退出" disabled={cmd.pending} onClick={() => cmd.run(async() => {sessionStorage.removeItem(draftKey);await auth.store.logout()})}>
          <OfficeIcon id="logout"/>
        </button>
      </div>
      {cmd.error && <p role="alert">{cmd.error}</p>}
      {!allowed ? (
        <p role="alert">当前身份没有办公权限</p>
      ) : cmd.pending ? (
        <p>正在切换身份…</p>
      ) : (
        <>
          <nav aria-label="办公应用" className="hx-navigation">
            {navigation()}
            <button type="button" className="hx-collapse" aria-label={collapsed ? "展开导航" : "收起导航"}
              title={collapsed ? "展开导航" : "收起导航"} onClick={() => {
                sessionStorage.setItem("kora:nav-collapsed", collapsed ? "0" : "1");
                setCollapsed(!collapsed);
              }}>
              <OfficeIcon id={collapsed ? "expand" : "collapse"}/><span className="hx-nav-text">收起导航</span>
            </button>
            {hasMore && <button type="button" className="hx-menu-toggle" aria-expanded={menuOpen}
              aria-label="全部应用" onClick={() => setMenuOpen(true)}>
              <OfficeIcon id="more"/>全部
            </button>}
          </nav>
          {menuOpen && <OfficeDialog title="全部应用" onDismiss={() => setMenuOpen(false)}>
            <div className="hx-all-apps">{navigation(true)}</div>
          </OfficeDialog>}
          <div className="hx-content" role={needsMain ? "main" : undefined}>
          {!canOpen?<p role="alert">当前身份没有此应用的访问权限</p>:<>
          {page && <>
            <a href={route === "knowledge" ? "/library" : route === "pipeline" ? "/assistant" : "/portal"}>
              {route === "knowledge" ? "返回知识文档" : route === "pipeline" ? "返回智能助手" : "返回工作台"}
            </a>
            {children}
          </>}
          {route === "chat" && (
            <ChatPage capabilities={user.permissions.includes("office:apply") ? capabilities : undefined} cache={auth.cache} organizationId={org} pipeline={services.pipeline}
              service={services.chat} stream={services.chatStream} />
          )}
          {route === "assistant" && user.permissions.includes("office:apply") && (
            <OfficeAssistant key={org} service={service} />
          )}
          {route==="services"&&<BusinessPage service={service} admin={admin} canReassign={canReassign}/>}
          {route==="insights"&&<InsightsPage service={service}/>}
          {(route==="projects"||route==="calendar"||route==="library"||route==="assistant")&&<WorkspaceTools key={route} runtime={runtime} user={user} section={route}/>}
          {route === "portal" && (
            <PortalPage
              service={services.enterprise}
              organizationId={org}
              office={service}
              showSystemsLink={specialLinks.includes("systems")}
              showAccessLink={specialLinks.includes("access")}
            />
          )}
          {route === "office" && (
            <OfficePage
              service={service}
              draftKey={draftKey}
              requestId={Number(new URLSearchParams(location.search).get("requestId"))}
            />
          )}
          {route === "inbox" && (reviewId === undefined
            ? <InboxPage service={service} />
            : <ReportReviewPage key={reviewId} service={services.pipeline} reviewId={reviewId} />)}
          {route === "messages" && <Suspense fallback={<p>正在读取消息…</p>}>
            <MessagesPage service={service} notifications={service.notifications} admin={admin} />
          </Suspense>}
          {route === "organization" && (
            <OrganizationPage
              runtime={runtime}
              canManage={admin}
              platformAdmin={role === "admin"}
              service={services.organization}
              cache={auth.cache}
              organizationId={org}
              office={canReassign ? service : undefined}
            />
          )}
          {route === "systems" && <SystemsAccessPage key={draftKey + route} service={services.systemsAccess} organizationId={org} role={role} permissions={user.permissions} section="systems"/>}
          {route === "access" && <SystemsAccessPage key={draftKey + route} service={services.systemsAccess} organizationId={org} role={role} permissions={user.permissions} section="access"/>}
          </>}
          </div>
        </>
      )}
    </div>
  );
}
function Counter({
  service,
  source,
}: {
  service: AppRuntime["services"]["office"];
  source: string;
}) {
  const { value } = useOfficeQuery(
    useCallback(
      async () =>
        source === "inbox"
          ? (await service.inbox("", "", 1)).total
          : (await service.messages(0, 1)).unread,
      [source, service],
    ),
  );
  return value ? <span className="hx-tag" title={String(value)}>{value > 99 ? "99+" : value}</span> : null;
}
