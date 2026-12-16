import { lazy, Suspense, useCallback, useEffect, useState, useSyncExternalStore } from "react";
import type { AppRuntime } from "./appRuntime";
import type { UserResponse } from "../api/services/authService";
import { OfficePage } from "../pages/OfficePage";
import { ReportReviewPage } from "../pages/PipelinePage";
import { InboxPage } from "../pages/InboxPage";
import { ChatPage } from "../pages/ChatPage";
import { PortalPage } from "../pages/PortalPage";
import { OrganizationPage } from "../pages/OrganizationPage";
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

const MessagesPage = lazy(async () => ({ default: (await import("../pages/MessagesPage")).MessagesPage }));

type Props = { runtime: AppRuntime; route: string; reviewId?: string };
export function OfficeShell({ runtime, route, reviewId }: Props) {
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
    />
  );
}

function Workspace({ runtime, route, user, reviewId }: Props & { user: UserResponse }) {
  const { auth, services } = runtime;
  const service = services.office;
  const org = user.organization_id;
  const [revision, bump] = useState(0);
  const [menuOpen, setMenuOpen] = useState(false);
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
  const allowed = officeAllowed || (route === "chat" && user.permissions.includes("chat:use"));
  const canReassign = user.permissions.includes("office:reassign");
  const admin = user.permissions.includes("org:admin");
  const draftKey="kora:draft:"+org+":"+user.membership_id;
  const navigation = officeAllowed
    ? ["portal","inbox","office","messages","services","projects","calendar","library","assistant","chat","insights","organization"]
    : ["chat"];
  const links = navigation
    .flatMap(id=>appRoutes.filter(r=>r.id===id&&r.permissions.every(p=>user.permissions.includes(p))))
    .concat(officeAllowed ? specialLinks.flatMap(id=>appRoutes.filter(r=>r.id===id)) : []);
  const canOpen=links.some(item=>item.id===route);
  return (
    <div className="hx hx-workspace">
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
        <b>{user.username}</b>
        <button disabled={cmd.pending} onClick={() => cmd.run(async() => {sessionStorage.removeItem(draftKey);await auth.store.logout()})}>
          退出
        </button>
      </div>
      {cmd.error && <p role="alert">{cmd.error}</p>}
      {!allowed ? (
        <p role="alert">当前身份没有办公权限</p>
      ) : cmd.pending ? (
        <p>正在切换身份…</p>
      ) : (
        <>
          <nav aria-label="办公应用" className={menuOpen ? "hx-menu-open" : undefined}>
            <button type="button" className="hx-menu-toggle" aria-expanded={menuOpen}
              onClick={() => setMenuOpen(!menuOpen)}>{menuOpen ? "收起应用" : "全部应用"}</button>
            {links.map(({id, label}) => (
              <a href={"/" + id} key={id} aria-current={route === id ? "page" : undefined}>
                <NavIcon id={id}/>{id==="portal"?"工作台":id==="organization"?"组织管理":label}
                {id === "inbox" || id === "messages" ? (
                  <Counter key={revision} service={service} source={id} />
                ) : null}
              </a>
            ))}
          </nav>
          <div className="hx-content">
          {!canOpen?<p role="alert">当前身份没有此应用的访问权限</p>:<>
          {route === "chat" && (
            <ChatPage cache={auth.cache} organizationId={org} pipeline={services.pipeline}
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
              cache={auth.cache}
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
function NavIcon({id}:{id:string}){
  const paths:Record<string,string>={
    portal:"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
    inbox:"M20 12v8H4V4h12M8 10l4 4 10-11",
    office:"M5 3h10l4 4v14H5zM9 11h6M9 15h5M14 3v5h5",
    messages:"M3 4h18v13H9l-6 4zM8 9h8M8 13h5",
    services:"M5 3h15v18H5zM9 3v18M13 8h4M13 12h4",
    projects:"M3 6h7l2 2h9v12H3zM7 14h10",
    calendar:"M4 5h16v16H4zM4 10h16M8 3v4M16 3v4M8 14h3",
    library:"M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14",
    chat:"M3 4h18v13H9l-6 4zM7 9h10M7 13h6",
    assistant:"M10 3l2.2 6.8L19 12l-6.8 2.2L10 21l-2.2-6.8L1 12l6.8-2.2zM19 2v6M16 5h6",
    systems:"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 17h7M17.5 14v7",
    access:"M12 2l8 3v6q0 7-8 11-8-4-8-11V5zM8 12l3 3 5-6",
    insights:"M3 3v18h18M8 16v-5M13 16V5M18 16V8",
    organization:"M9 3h6v5H9zM12 8v4M5 16v-4h14v4M2 16h6v5H2zM16 16h6v5h-6z"
  };
  return <svg width="18" height="18" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" strokeLinecap="round"><path d={paths[id]}/></svg>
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
  return value ? <span className="hx-tag">{value}</span> : null;
}
