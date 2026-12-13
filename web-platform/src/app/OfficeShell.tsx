import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import type { AppRuntime } from "./appRuntime";
import type { UserResponse } from "../api/services/authService";
import { OfficePage } from "../pages/OfficePage";
import { InboxPage } from "../pages/InboxPage";
import { MessagesPage } from "../pages/MessagesPage";
import { PortalPage } from "../pages/PortalPage";
import { OrganizationPage } from "../pages/OrganizationPage";
import { Brand } from "../pages/OfficeArt";
import { useCommand, useOfficeQuery } from "../pages/officeHooks";
import "./office.css";

type Props = { runtime: AppRuntime; route: string };
export function OfficeShell({ runtime, route }: Props) {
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
          <button className="hx-primary" disabled={cmd.pending}>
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
      user={state.user}
    />
  );
}

function Workspace({ runtime, route, user }: Props & { user: UserResponse }) {
  const { auth, services } = runtime;
  const service = services.office;
  const org = user.organization_id;
  const [revision, bump] = useState(0);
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
  const allowed = user.member_type === "internal" && user.permissions.includes("office:apply");
  const admin = user.permissions.includes("office:reassign");
  const links = [
    ["portal", "工作台"],
    ["inbox", "待办中心"],
    ["office", "办事大厅"],
    ["messages", "消息中心"],
  ];
  if (user.permissions.includes("org:read")) links.push(["organization", "组织管理"]);
  return (
    <div className="hx">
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
        <b>{user.username}</b>
        <button disabled={cmd.pending} onClick={() => cmd.run(() => auth.store.logout())}>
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
          <nav>
            {links.map(([id, label]) => (
              <a href={"/" + id} key={id} aria-current={route === id ? "page" : undefined}>
                {label}
                {id === "inbox" || id === "messages" ? (
                  <Counter key={revision} service={service} source={id} />
                ) : null}
              </a>
            ))}
          </nav>
          {route === "portal" && (
            <PortalPage
              service={services.enterprise}
              cache={auth.cache}
              organizationId={org}
              office={service}
            />
          )}
          {route === "office" && (
            <OfficePage
              service={service}
              requestId={Number(new URLSearchParams(location.search).get("requestId"))}
            />
          )}
          {route === "inbox" && <InboxPage service={service} />}
          {route === "messages" && <MessagesPage service={service} />}
          {route === "organization" && (
            <OrganizationPage
              service={services.organization}
              cache={auth.cache}
              organizationId={org}
              office={admin ? service : undefined}
            />
          )}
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
  return value ? <span className="hx-tag">{value}</span> : null;
}
