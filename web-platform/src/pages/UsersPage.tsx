import { useCallback, useEffect, useMemo, useState } from "react";
import type { AppRuntime } from "../app/appRuntime";
import { PasswordDialog } from "./PasswordDialog";
import { AccountEnrollment } from "./OrganizationPage";
import type { UsersService, UserListResponse } from "../api/services/usersService";
import {
  asObject,
  errorStatus,
  readArray,
  readNumber,
  readString,
  type PageCache,
} from "./pageUtils";

type UsersPageProps = {
  cache: PageCache;
  organizationId: number | null;
  service: UsersService;
  runtime?: AppRuntime;
  role?: string;
  currentUserId?: number;
};

type PageStatus = "loading" | "empty" | "error" | "forbidden" | "success";

type UserRow = {
  email: string;
  id: number;
  isActive: boolean;
  memberType: string;
  role: string;
  username: string;
};

type UsersViewModel = {
  page: number;
  pageSize: number;
  total: number;
  users: UserRow[];
};

function mapUser(value: unknown, index: number): UserRow {
  const item = asObject(value);
  return {
    email: readString(item.email),
    id: readNumber(item.id, index + 1),
    isActive: item.is_active !== false,
    memberType: readString(item.member_type, "internal"),
    role: readString(item.role, "user"),
    username: readString(item.username, `用户 ${index + 1}`),
  };
}

function mapUsers(response: UserListResponse): UsersViewModel {
  return {
    page: readNumber(response.page, 1),
    pageSize: readNumber(response.page_size, 20),
    total: readNumber(response.total, readArray(response.items).length),
    users: readArray(response.items).map((value, index) => mapUser(value, index)),
  };
}

function messageForError(error: unknown) {
  const status = errorStatus(error);
  if (status === 403) return "没有用户管理访问权限";
  if (status === 404) return "用户不存在或已被隐藏";
  if (status === 409) return "用户状态已变化，请刷新后再试";
  return "用户列表加载失败";
}

export function UsersPage({ cache, organizationId, service, runtime, role, currentUserId }: UsersPageProps) {
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [status, setStatus] = useState<PageStatus>(
    organizationId === null ? "forbidden" : "loading",
  );
  const [viewModel, setViewModel] = useState<UsersViewModel | null>(null);
  const [page, setPage] = useState(1);
  const [pending, setPending] = useState(false);
  const [creating, setCreating] = useState(false);
  const [resetTarget, setResetTarget] = useState<UserRow | null>(null);
  const globalAccount = role === "admin";
  const action = globalAccount ? "停用账号" : "移出本组织";
  const cacheKey = useMemo(() => page === 1 ? ["users", "directory"] : ["users","directory",String(page)], [page]);

  const loadUsers = useCallback(async () => {
    if (organizationId === null) {
      setStatus("forbidden");
      setViewModel(null);
      setErrorMessage("没有用户管理访问权限");
      return;
    }

    setErrorMessage(null);
    setStatus("loading");
    try {
      const cached = cache.get<UsersViewModel>(organizationId, cacheKey);
      const next =
        cached ??
        mapUsers(await service.listUsers({ page, page_size: 20 }));
      if (page > 1 && next.users.length === 0) { setPage(page - 1); return; }
      if (!cached) cache.set(organizationId, cacheKey, next);
      setViewModel(next);
      setStatus(next.users.length ? "success" : "empty");
    } catch (error) {
      setStatus(errorStatus(error) === 403 ? "forbidden" : "error");
      setErrorMessage(messageForError(error));
      setViewModel(null);
    }
  }, [cache, cacheKey, organizationId, page, service]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadUsers();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadUsers]);

  async function refreshUsers() {
    if (organizationId === null) return;
    cache.invalidateOrganization(organizationId);
    await loadUsers();
  }

  async function assignManager(user: UserRow) {
    if (!viewModel || organizationId === null || status === "forbidden") return;
    setErrorMessage(null);
    try {
      const updated = mapUser(await service.assignRoles(user.id, { role: "manager" }), 0);
      cache.invalidateOrganization(organizationId);
      setViewModel({
        ...viewModel,
        users: viewModel.users.map((item) => (item.id === user.id ? updated : item)),
      });
      setStatus("success");
    } catch (error) {
      setStatus(errorStatus(error) === 403 ? "forbidden" : "error");
      setErrorMessage(messageForError(error));
    }
  }

  async function deleteUser(user: UserRow) {
    if (!viewModel || organizationId === null || status === "forbidden") return;
    setErrorMessage(null);
    try {
      const scope = globalAccount ? "该账号将无法登录任何组织。" : "仅停用该成员在当前组织的身份。";
      if (!window.confirm("确定" + action + "「" + user.username + "」？" + scope)) return;
      setPending(true);
      await service.deleteUser(user.id);
      await refreshUsers();
    } catch (error) {
      setStatus(errorStatus(error) === 403 ? "forbidden" : "error");
      setErrorMessage(messageForError(error));
    } finally { setPending(false); }
  }

  const canManage = organizationId !== null && status === "success" && !pending &&
    (globalAccount || role === "org_admin");

  return (
    <main aria-labelledby="users-title" className="page-view users-page">
      <header className="page-header">
        <div>
          <h1 id="users-title">账号管理</h1>
          <p>{globalAccount ? "开通成员账号、修改密码及管理登录状态。" : "查看当前组织成员及角色。"}</p>
        </div>
        <div className="hx-actions">
        <button
          disabled={organizationId === null || status === "forbidden"}
          onClick={() => void refreshUsers()}
          type="button"
        >
          刷新用户列表
        </button>
        {globalAccount && runtime && <button type="button" className="hx-primary"
          disabled={pending || status === "loading" || status === "forbidden"}
          onClick={() => setCreating(true)}>新建账号</button>}
        </div>
      </header>
      {globalAccount && runtime && creating && <AccountEnrollment runtime={runtime} close={() => setCreating(false)}
        onSaved={async () => {
          if (page === 1) await refreshUsers();
          else { if (organizationId !== null) cache.invalidateOrganization(organizationId); setPage(1); }
        }} />}
      {globalAccount && runtime && resetTarget && <PasswordDialog runtime={runtime} userId={resetTarget.id}
        username={resetTarget.username} own={resetTarget.id === currentUserId} close={() => setResetTarget(null)} />}

      {errorMessage ? (
        <p className="error-message" role="alert">
          {errorMessage}
        </p>
      ) : null}
      {status === "loading" ? <p>正在加载用户列表</p> : null}
      {status === "empty" ? <p>当前组织暂无用户</p> : null}

      {viewModel ? (
        <>
          <section aria-label="用户摘要">
            <p>共 {viewModel.total} 位用户</p>
          </section>

          {viewModel.users.length ? (
            <div className="table-wrap">
              <table aria-label="当前组织用户列表" className="data-table">
                <thead>
                  <tr>
                    <th scope="col">用户名</th>
                    <th scope="col">邮箱</th>
                    <th scope="col">角色</th>
                    <th scope="col">成员类型</th>
                    <th scope="col">状态</th>
                    <th scope="col">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {viewModel.users.map((user) => (
                    <tr key={user.id}>
                      <td data-label="用户名">{user.username}</td>
                      <td data-label="邮箱">{user.email}</td>
                      <td data-label="角色">{user.role}</td>
                      <td data-label="成员类型">{user.memberType}</td>
                      <td data-label="状态">{user.isActive ? "启用" : "停用"}</td>
                      <td data-label="操作">
                        {globalAccount && runtime && user.memberType === "internal" && user.isActive &&
                          (user.role !== "admin" || user.id === currentUserId) &&
                          <button type="button" disabled={!canManage} onClick={() => setResetTarget(user)}>
                            {user.id === currentUserId ? "修改我的密码" : "重置密码"}
                          </button>}
                        {user.role !== "admin" && currentUserId !== user.id && <>
                        {user.role === "user" && <button
                          disabled={!canManage || !user.isActive}
                          onClick={() => void assignManager(user)}
                          type="button"
                        >
                          设为主管
                        </button>}
                        <button
                          aria-label={action + " " + user.username}
                          disabled={!canManage || !user.isActive || currentUserId === user.id}
                          onClick={() => void deleteUser(user)}
                          type="button"
                        >
                          {action}
                        </button>
                        </> }
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
          {viewModel.total > 20 && <div className="hx-actions">
            <button disabled={page === 1 || pending || status === "loading"} onClick={() => setPage(page - 1)}>上一页</button>
            <span>第 {page} 页，共 {Math.ceil(viewModel.total / 20)} 页</span>
            <button disabled={page * 20 >= viewModel.total || pending || status === "loading"} onClick={() => setPage(page + 1)}>下一页</button>
          </div>}
        </>
      ) : null}
    </main>
  );
}
