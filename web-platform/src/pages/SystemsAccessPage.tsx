import { useCallback, useEffect, useState } from "react";
import type {
  AccessMatrix,
  AccessRole,
  SystemItem,
  SystemWorkspace,
  SystemsAccessService,
} from "../api/services/systemsAccessService";
import { errorStatus } from "./pageUtils";
import { ConnectorPanel } from "./ConnectorPanel";
import { CenterRows } from "./BusinessCenter";
import "./SystemsAccessPage.css";

type Props = {
  service: SystemsAccessService;
  organizationId: number | null;
  role: string;
  permissions?: string[];
  section: "systems" | "access";
};

type WorkspaceItem = {
  key: string;
  title: string;
  meta: string;
  description: string;
};

export function SystemsAccessPage(props: Readonly<Props>) {
  // 切换组织立即销毁旧工作台与待提交快照，避免旧请求回写其他组织的页面。
  // 浏览器前进、后退时重新加载地址对应的授权数据，并隔离切换前尚未返回的请求。
  const [navigation, setNavigation] = useState(0);
  useEffect(() => {
    if (props.section !== "systems") return;
    const restore = () => setNavigation((value) => value + 1);
    window.addEventListener("popstate", restore);
    return () => window.removeEventListener("popstate", restore);
  }, [props.section]);
  return <OrganizationWorkspace key={props.organizationId + ":" + navigation} {...props} />;
}

function OrganizationWorkspace({
  service,
  organizationId,
  role,
  permissions = [],
  section,
}: Readonly<Props>) {
  const [systems, setSystems] = useState<SystemItem[]>([]);
  const [matrix, setMatrix] = useState<AccessMatrix | null>(null);
  const [workspace, setWorkspace] = useState<{
    name: string;
    code: string;
    data: SystemWorkspace;
  } | null>(null);
  const [workspaceQuery, setWorkspaceQuery] = useState("");
  const [selectedRole, setSelectedRole] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");
  const [loading, setLoading] = useState(true);

  const normalizedRole = role.toLowerCase();
  const canViewRoles = ["admin", "org_admin"].includes(normalizedRole);
  const canManageSystems =
    normalizedRole === "admin" || permissions.includes("systems:manage");

  const loadSystems = useCallback(async () => {
    const response = canManageSystems
      ? await service.manageSystems()
      : await service.listSystems();
    setSystems(response.items);
    const code = new URLSearchParams(window.location.search).get("code");
    const item = response.items.find((entry) => entry.enabled && entry.code === code);
    if (item) {
      await service.openSystem(item.code);
      const data = await service.getSystemWorkspace(item.code);
      setWorkspace({ name: item.name, code: item.code, data });
    }
  }, [canManageSystems, service]);

  const load = useCallback(async () => {
    setWorkspace(null);
    if (!organizationId) {
      setLoading(false);
      setError("请先选择组织后再管理系统与权限。");
      return;
    }

    setLoading(true);
    setError("");
    try {
      if (section === "systems") {
        await loadSystems();
      } else {
        if (!canViewRoles) {
          setError("只有组织管理员可以查看角色权限。");
          return;
        }
        setMatrix(await service.getAccessMatrix());
      }
    } catch (requestError) {
      setError(
        errorStatus(requestError) === 403
          ? "当前账号无权访问此页面。"
          : "加载失败，请稍后重试。",
      );
    } finally {
      setLoading(false);
    }
  }, [loadSystems, canViewRoles, organizationId, section, service]);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  async function openSystem(item: SystemItem) {
    const startPath = window.location.href;
    setBusy(item.code);
    setError("");
    setWorkspaceQuery("");
    try {
      const opened = await service.openSystem(item.code);
      const data = await service.getSystemWorkspace(item.code);
      if (window.location.href !== startPath) return;
      if (opened.path !== window.location.pathname + window.location.search) {
        window.history.pushState({}, "", opened.path);
      }
      setWorkspace({ name: item.name, code: item.code, data });
      window.requestAnimationFrame(() =>
        document.querySelector(".systems-workspace")?.scrollIntoView?.({ block: "start" }),
      );
    } catch (requestError) {
      setError(
        errorStatus(requestError) === 403
          ? "没有该系统的访问权限。"
          : "打开系统失败，请稍后重试。",
      );
    } finally {
      setBusy("");
    }
  }

  async function toggleSystem(item: SystemItem) {
    setBusy(item.code);
    setError("");
    try {
      const updated = await service.updateSystem(item.code, !item.enabled);
      if (!updated.enabled && new URLSearchParams(window.location.search).get("code") === item.code) {
        setWorkspace(null);
        window.history.replaceState({}, "", "/systems");
      }
      setSystems((rows) =>
        rows.map((row) => (row.code === updated.code ? updated : row)),
      );
    } catch (requestError) {
      setError(
        errorStatus(requestError) === 403
          ? "没有管理系统入口的权限。"
          : "保存失败，请刷新后重试。",
      );
    } finally {
      setBusy("");
    }
  }

  async function saveRole(
    roleItem: AccessRole,
    nextPermissions: string[],
    scope: AccessRole["scope"],
  ) {
    setBusy(roleItem.name);
    setError("");
    setNotice("");
    try {
      const updated = await service.updateRole(roleItem.name, {
        permissions: nextPermissions,
        scope,
        revision: roleItem.revision,
      });
      setMatrix((current) =>
        current && {
          ...current,
          roles: current.roles.map((item) =>
            item.name === updated.name ? updated : item,
          ),
        },
      );
      setNotice(`${roleItem.name} 权限已保存。`);
    } catch (requestError) {
      if (errorStatus(requestError) === 409) {
        await load();
        setError("权限已被其他管理员修改，已重新加载最新版本。");
      } else {
        setError(
          errorStatus(requestError) === 403
            ? "没有修改此角色的权限。"
            : "保存失败，请稍后重试。",
        );
      }
    } finally {
      setBusy("");
    }
  }

  const selectedRoleName = selectedRole || matrix?.roles[0]?.name || "";
  const visibleRole = matrix?.roles.find((item) => item.name === selectedRoleName);
  const canEditSelectedRole =
    normalizedRole === "admin" &&
    !!visibleRole?.editable &&
    ["manager", "user"].includes(visibleRole.name.toLowerCase());

  return (
    <main
      className="page-view systems-access-page"
      aria-labelledby="systems-access-title"
    >
      <header className="page-header">
        <div>
          <p className="systems-eyebrow">组织控制台 · 本组织生效</p>
          <h1 id="systems-access-title">
            {section === "systems" ? "子系统入口" : "授权管理"}
          </h1>
          <p>当前组织的授权和入口设置独立生效。</p>
        </div>
        <button type="button" onClick={() => void load()} disabled={loading}>
          刷新
        </button>
      </header>

      {error && (
        <p role="alert" className="error-message">
          {error}
        </p>
      )}
      {notice && <output>{notice}</output>}
      {loading && <output>正在加载…</output>}

      {section === "systems" && !loading && !error && (
        <SystemsSection
          service={service}
          onSynced={() => void load()}
          systems={systems}
          canManage={canManageSystems}
          busy={busy}
          workspace={workspace}
          workspaceQuery={workspaceQuery}
          onOpen={(item) => void openSystem(item)}
          onToggle={(item) => void toggleSystem(item)}
          onQueryChange={setWorkspaceQuery}
        />
      )}

      {section === "access" && !loading && matrix && (
        <AccessSection
          matrix={matrix}
          selectedRole={selectedRoleName}
          editable={canEditSelectedRole}
          saving={busy === visibleRole?.name}
          onRoleChange={setSelectedRole}
          onSave={(permissionsToSave, scope) => {
            if (visibleRole) {
              void saveRole(visibleRole, permissionsToSave, scope);
            }
          }}
        />
      )}
    </main>
  );
}

function SystemsSection({
  service,
  onSynced,
  systems,
  canManage,
  busy,
  workspace,
  workspaceQuery,
  onOpen,
  onToggle,
  onQueryChange,
}: Readonly<{
  service: SystemsAccessService;
  onSynced: () => void;
  systems: SystemItem[];
  canManage: boolean;
  busy: string;
  workspace: { name: string; code: string; data: SystemWorkspace } | null;
  workspaceQuery: string;
  onOpen: (item: SystemItem) => void;
  onToggle: (item: SystemItem) => void;
  onQueryChange: (value: string) => void;
}>) {
  if (systems.length === 0) {
    return <p>当前组织暂无可用系统入口。</p>;
  }

  return (
    <>
      <p className="systems-scope-note">
        查看已授权的工作项、项目、知识和同步记录。同步记录来自管理员导入的快照。
      </p>
      {workspace && (
        <WorkspacePanel
          workspace={workspace}
          query={workspaceQuery}
          onQueryChange={onQueryChange}
        />
      )}
      {canManage && workspace && (
        <ConnectorPanel key={workspace.code} service={service} code={workspace.code}
          name={workspace.name} onSynced={onSynced} />
      )}
      <section className="systems-grid" aria-label="子系统列表">
        {systems.map((item) => (
          <article className="systems-card" key={item.code}>
            <div className="systems-card-top">
              <span>{item.category}</span>
              <span
                className={
                  item.enabled ? "systems-state" : "systems-state is-off"
                }
              >
                {item.enabled ? "已启用" : "已停用"}
              </span>
            </div>
            <h2>{item.name}</h2>
            <p>{item.description || "暂无说明"}</p>
            <div className="systems-actions">
              <button
                type="button"
                disabled={!item.enabled || !!busy}
                onClick={() => onOpen(item)}
              >
                {busy === item.code ? "处理中…" : "打开工作台"}
              </button>
              {canManage && (
                <button
                  type="button"
                  className="systems-secondary"
                  disabled={!!busy}
                  onClick={() => onToggle(item)}
                >
                  {item.enabled ? "停用" : "启用"}
                </button>
              )}
            </div>
          </article>
        ))}
      </section>

    </>
  );
}

function WorkspacePanel({
  workspace,
  query,
  onQueryChange,
}: Readonly<{
  workspace: { name: string; code: string; data: SystemWorkspace };
  query: string;
  onQueryChange: (value: string) => void;
}>) {
  const office = workspace.data.office_requests;
  const records = (workspace.data.records ?? []).map((item) => ({
    key: item.external_id,
    title: item.title,
    meta: item.status,
    description: item.external_id,
  }));
  const workItems: WorkspaceItem[] = workspace.data.work_items.map((item) => ({
    key: String(item.id),
    title: item.title,
    meta: item.status,
    description: item.description,
  }));
  const projects: WorkspaceItem[] = workspace.data.projects.map((item) => ({
    key: String(item.id),
    title: item.name,
    meta: "项目",
    description: item.description,
  }));
  const knowledge: WorkspaceItem[] = workspace.data.knowledge.map((item) => ({
    key: String(item.id),
    title: item.title,
    meta: item.type,
    description: "",
  }));
  const actions = (workspace.data.actions ?? []).filter(
    (action) =>
      action.path.startsWith("/") &&
      !action.path.startsWith("//") &&
      !action.path.includes("\\"),
  );

  return (
    <section
      className="systems-role systems-workspace"
      aria-label={`${workspace.name}只读工作台`}
    >
      <h2>{workspace.name} · 只读工作台</h2>
      <p>在对话中输入 <code>/工作台 {workspace.code}</code> 可查看当前可见的记录数量。</p>
      {actions.length > 0 && (
        <nav className="systems-workspace-actions" aria-label="快速办理">
          {actions.map((action) => (
            <a key={`${action.label}:${action.path}`} href={action.path}>
              {action.label}
            </a>
          ))}
        </nav>
      )}
      {office && (
        <section className="systems-workspace-list" aria-label="业务单据">
          <h3>业务单据 · {office.total} <small>含本人草稿，最多显示最近 5 条</small></h3>
          <CenterRows rows={office.items} />
        </section>
      )}
      <label className="systems-workspace-search">
        <span>筛选聚合内容</span>
        <input
          type="search"
          value={query}
          onChange={(event) => onQueryChange(event.target.value)}
          placeholder="搜索标题、状态或说明"
        />
      </label>
      <WorkspaceList title="同步记录" items={records} filter={query} />
      <WorkspaceList title="工作项" items={workItems} filter={query} />
      <WorkspaceList title="项目" items={projects} filter={query} />
      <WorkspaceList title="知识条目" items={knowledge} filter={query} />
    </section>
  );
}

function WorkspaceList({
  title,
  items,
  filter,
}: Readonly<{
  title: string;
  items: WorkspaceItem[];
  filter: string;
}>) {
  const query = filter.trim().toLocaleLowerCase();
  const filtered = items.filter((item) =>
    `${item.title} ${item.meta} ${item.description}`
      .toLocaleLowerCase()
      .includes(query),
  );

  return (
    <section className="systems-workspace-list">
      <h3>
        {title} <small>({filtered.length}/{items.length})</small>
      </h3>
      {filtered.length ? (
        <ul>
          {filtered.map((item) => (
            <li key={item.key}>
              <strong>{item.title}</strong>
              <span>{item.meta}</span>
              {item.description && <p>{item.description}</p>}
            </li>
          ))}
        </ul>
      ) : (
        <p>{items.length ? "没有匹配的内容" : "暂无可查看内容"}</p>
      )}
    </section>
  );
}

function AccessSection({
  matrix,
  selectedRole,
  editable,
  saving,
  onRoleChange,
  onSave,
}: Readonly<{
  matrix: AccessMatrix;
  selectedRole: string;
  editable: boolean;
  saving: boolean;
  onRoleChange: (value: string) => void;
  onSave: (permissions: string[], scope: AccessRole["scope"]) => void;
}>) {
  const role = matrix.roles.find((item) => item.name === selectedRole);
  return (
    <>
      <p className="systems-scope-note">
        <strong>数据范围说明</strong>　成员数据可限定为本组织、当前有效部门或本人。
        拒绝访问将停用业务权限。共享资料与审批任务还需单独授权。
      </p>
      {!matrix.roles.length ? (
        <p>当前组织暂无可管理角色。</p>
      ) : (
        <>
          <label className="systems-role-picker">
            <span>选择角色</span>
            <select
              value={selectedRole}
              onChange={(event) => onRoleChange(event.target.value)}
            >
              {matrix.roles.map((item) => (
                <option key={item.name} value={item.name}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
          {role && (
            <RoleEditor
              key={`${role.name}:${role.revision}`}
              role={role}
              matrix={matrix}
              editable={editable}
              saving={saving}
              onSave={onSave}
            />
          )}
        </>
      )}
    </>
  );
}

function RoleEditor({
  role,
  matrix,
  editable,
  saving,
  onSave,
}: Readonly<{
  role: AccessRole;
  matrix: AccessMatrix;
  editable: boolean;
  saving: boolean;
  onSave: (permissions: string[], scope: AccessRole["scope"]) => void;
}>) {
  const [permissions, setPermissions] = useState(role.permissions);
  const [scope, setScope] = useState(role.scope);
  const [search, setSearch] = useState("");

  const visiblePermissions = matrix.permissions.filter((permission) =>
    `${permission.code} ${permission.description}`
      .toLocaleLowerCase()
      .includes(search.trim().toLocaleLowerCase()),
  );

  return (
    <section className="systems-role">
      <header>
        <div>
          <h2>{role.name}</h2>
          <p>{editable ? "可由管理员编辑" : "只读角色"} · 版本 {role.revision}</p>
        </div>
        <span className="systems-scope-badge">
          {scope === "DENY" ? "DENY · 拒绝" : scope}
        </span>
      </header>
      <label className="systems-scope-select">
        <span>数据范围</span>
        <select
          value={scope}
          disabled={!editable || saving}
          onChange={(event) =>
            setScope(event.target.value as AccessRole["scope"])
          }
        >
          <option value="ORGANIZATION">组织（本组织）</option>
          <option value="DEPARTMENT">部门</option>
          <option value="SELF">个人</option>
          <option value="DENY">拒绝（DENY）</option>
        </select>
      </label>
      <label className="systems-permission-search">
        <span>搜索权限</span>
        <input
          type="search"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="输入权限名称或说明"
        />
      </label>
      <div className="systems-permissions">
        {visiblePermissions.map((permission) => (
          <label key={permission.code} htmlFor={permission.code} title={permission.description}>
            <input
              id={permission.code}
              aria-label={permission.code + " " + permission.description}
              type="checkbox"
              checked={permissions.includes(permission.code)}
              disabled={!editable || !permission.assignable || saving}
              onChange={(event) =>
                setPermissions((current) =>
                  event.target.checked
                    ? [...current, permission.code]
                    : current.filter((code) => code !== permission.code),
                )
              }
            />
            <span>
              <strong>{permission.code}</strong>
              <small>
                {permission.description}
                {!permission.assignable ? " · 固定权限" : ""}
              </small>
            </span>
          </label>
        ))}
      </div>
      {editable && (
        <button
          type="button"
          disabled={saving}
          onClick={() => onSave(permissions, scope)}
        >
          {saving ? "保存中…" : "保存角色权限"}
        </button>
      )}
    </section>
  );
}
