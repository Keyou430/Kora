import { useCallback, useEffect, useMemo, useState } from "react";
import type {
  OrganizationService,
  OrganizationStructureResponse,
} from "../api/services/organizationService";
import {
  asObject,
  errorStatus,
  readArray,
  readNumber,
  readString,
  type PageCache,
} from "./pageUtils";

import type { OfficeService } from "../api/services/officeService";
import { Reassignments } from "./Reassignments";
import { FlowDesigner } from "./FlowDesigner";
import { useOfficeQuery } from "./officeHooks";
import { Feedback, OfficeDialog } from "./officeUi";
import { PasswordDialog } from "./PasswordDialog";
import "./OrganizationPage.css";
import type { UserRole } from "../api/services/usersService";
import type { AppRuntime } from "../app/appRuntime";

type OrganizationPageProps = {
  office?: OfficeService;
  cache: PageCache;
  organizationId: number | null;
  service: OrganizationService;
  runtime?: AppRuntime;
  canManage?: boolean;
  platformAdmin?: boolean;
};

type PageStatus = "loading" | "empty" | "error" | "forbidden" | "conflict" | "success";

type UnitRow = {
  code: string;
  id: number;
  isActive: boolean;
  name: string;
  parentId: number | null;
};

type PositionRow = {
  id: number;
  isActive: boolean;
  level: string;
  title: string;
  unitId: number;
};

type PersonRow = {
  userId: number;
  displayName: string;
  email: string;
  accountActive: boolean;
  membershipId: number;
  isActive: boolean;
  memberType: string;
  role: string;
  username: string;
};

type OrganizationViewModel = {
  organizationId: number;
  people: PersonRow[];
  placements: unknown[];
  placementsCount: number;
  positions: PositionRow[];
  revision: number;
  units: UnitRow[];
};

function mapUnit(value: unknown, index: number): UnitRow {
  const item = asObject(value);
  const parentId = readNumber(item.parent_id, -1);
  return {
    code: readString(item.code, `unit-${index + 1}`),
    id: readNumber(item.id, index + 1),
    isActive: item.is_active !== false,
    name: readString(item.name, `组织单元 ${index + 1}`),
    parentId: parentId > 0 ? parentId : null,
  };
}

function mapPosition(value: unknown, index: number): PositionRow {
  const item = asObject(value);
  return {
    id: readNumber(item.id, index + 1),
    isActive: item.is_active !== false,
    level: readString(item.level, "未分级"),
    title: readString(item.title, readString(item.name, `职位 ${index + 1}`)),
    unitId: readNumber(item.unit_id),
  };
}

function mapPerson(value: unknown, index: number): PersonRow {
  const item = asObject(value);
  return {
    userId: readNumber(item.user_id),
    email: readString(item.email),
    accountActive: item.account_active !== false,
    displayName: readString(item.display_name, readString(item.username, `成员 ${index + 1}`)),
    membershipId: readNumber(item.membership_id, index + 1),
    isActive: item.is_active !== false,
    memberType: readString(item.member_type, "internal"),
    role: readString(item.role, "user"),
    username: readString(item.username, `成员 ${index + 1}`),
  };
}

function mapOrganization(response: OrganizationStructureResponse): OrganizationViewModel {
  return {
    organizationId: readNumber(response.organization_id),
    people: readArray(response.people).map((value, index) => mapPerson(value, index)),
    placements: readArray(response.placements),
    placementsCount: readArray(response.placements).length,
    positions: readArray(response.positions).map((value, index) => mapPosition(value, index)),
    revision: readNumber(response.revision),
    units: readArray(response.units).map((value, index) => mapUnit(value, index)),
  };
}

function messageForError(error: unknown) {
  const status = errorStatus(error);
  if (status === 403) return "没有组织架构访问权限";
  if (status === 409) return "组织架构版本已变化，请刷新后再试";
  if (status === 404) return "组织资源不存在或已被隐藏";
  return "组织架构加载失败";
}

export function OrganizationPage({
  office,
  cache,
  organizationId,
  service,
  runtime,
  canManage: mayManage = false,
  platformAdmin = false,
}: OrganizationPageProps) {
  // 访客通过邀请加入，内部员工入职时不切换成员类型。
  const internalRoles: UserRole[] = platformAdmin
    ? ["user", "manager", "org_admin"]
    : ["user", "manager"];
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [status, setStatus] = useState<PageStatus>(
    organizationId === null ? "forbidden" : "loading",
  );
  const [viewModel, setViewModel] = useState<OrganizationViewModel | null>(null);
  const [resetTarget, setResetTarget] = useState<PersonRow | null>(null);
  const currentId = platformAdmin ? runtime?.auth.store.getState().user?.id : undefined;
  const [memberSearch, setMemberSearch] = useState("");
  const [memberRole, setMemberRole] = useState("");
  const [memberStatus, setMemberStatus] = useState("");
  const [memberUnit, setMemberUnit] = useState("");
  const [memberPosition, setMemberPosition] = useState("");
  const [memberManager, setMemberManager] = useState("");
  const cacheKey = useMemo(() => ["organization", "structure"], []);

  const loadStructure = useCallback(async () => {
    if (organizationId === null) {
      setStatus("forbidden");
      setViewModel(null);
      setErrorMessage("没有组织架构访问权限");
      return;
    }

    setErrorMessage(null);
    setStatus("loading");
    try {
      const cached = cache.get<OrganizationViewModel>(organizationId, cacheKey);
      const next = cached ?? mapOrganization(await service.getStructure());
      if (!cached) cache.set(organizationId, cacheKey, next);
      setViewModel(next);
      setStatus(
        next.units.length || next.positions.length || next.people.length ? "success" : "empty",
      );
    } catch (error) {
      setStatus(errorStatus(error) === 403 ? "forbidden" : "error");
      setErrorMessage(messageForError(error));
      setViewModel(null);
    }
  }, [cache, cacheKey, organizationId, service]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadStructure();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadStructure]);

  async function refreshStructure() {
    if (organizationId === null) return;
    cache.invalidateOrganization(organizationId);
    await loadStructure();
  }

  async function deletePosition(position: PositionRow) {
    if (!viewModel || !canManage || !window.confirm(`确认删除职位“${position.title}”？`)) return;
    setErrorMessage(null);
    try {
      await service.deletePosition(position.id, {
        expected_revision: viewModel.revision,
      });
      await refreshStructure();
    } catch (error) {
      setStatus(
        errorStatus(error) === 409
          ? "conflict"
          : errorStatus(error) === 403
            ? "forbidden"
            : "error",
      );
      setErrorMessage(messageForError(error));
    }
  }

  const visibleMembers = viewModel ? viewModel.people.filter((person) => {
    const placement = asObject(
      viewModel.placements.find(
        (row) => readNumber(asObject(row).membership_id) === person.membershipId,
      ),
    );
    const unitId = readNumber(placement.unit_id);
    const positionId = readNumber(placement.position_id);
    const managerId = readNumber(placement.manager_membership_id);
    const unitName = viewModel.units.find((unit) => unit.id === unitId)?.name ?? "";
    const positionName =
      viewModel.positions.find((position) => position.id === positionId)?.title ??
      "";
    const needle = memberSearch.trim().toLocaleLowerCase();
    const enabled = person.isActive && person.accountActive;
    return (
      (!needle ||
        `${person.displayName} ${person.username} ${person.email}`
          .toLocaleLowerCase()
          .includes(needle)) &&
      (!memberRole || person.role === memberRole) &&
      (!memberStatus || (memberStatus === "active") === enabled) &&
      (!memberUnit || String(unitId) === memberUnit || unitName === memberUnit) &&
      (!memberPosition ||
        String(positionId) === memberPosition ||
        positionName === memberPosition) &&
      (!memberManager || String(managerId) === memberManager)
    );
  }) : [];

  const canManage =
    mayManage &&
    organizationId !== null &&
    viewModel !== null &&
    status !== "forbidden" &&
    status !== "conflict";

  return (
    <main aria-labelledby="organization-title" className="page-view organization-page">
      <header className="page-header">
        <div>
          <h1 id="organization-title">组织架构</h1>
          <p>管理当前组织的部门、职位和成员归属。</p>
        </div>
        <button
          disabled={organizationId === null || status === "forbidden"}
          onClick={() => void refreshStructure()}
          type="button"
        >
          刷新组织架构
        </button>
      </header>
      {runtime && canManage && viewModel && (
        <div className="hx-actions">
          {platformAdmin && <a href="#new-member">新建用户</a>}
          <a href="#member-list">管理成员</a>
          {platformAdmin && <a href="/access">设置角色权限</a>}
        </div>
      )}
      {runtime && canManage && platformAdmin && resetTarget && (
        <PasswordDialog runtime={runtime} username={resetTarget.username} userId={resetTarget.userId}
          own={resetTarget.userId === currentId} close={() => setResetTarget(null)} />
      )}
      {office && organizationId && <Reassignments key={organizationId} service={office} />}

      {errorMessage ? (
        <p className="error-message" role="alert">
          {errorMessage}
        </p>
      ) : null}
      {status === "loading" ? <p>正在加载组织架构</p> : null}
      {status === "empty" ? <p>组织架构暂无数据</p> : null}

      {viewModel ? (
        <>
          <section aria-label="组织摘要">
            <p>结构版本 {viewModel.revision}</p>
            <dl>
              <div>
                <dt>部门</dt>
                <dd>{viewModel.units.length}</dd>
              </div>
              <div>
                <dt>职位</dt>
                <dd>{viewModel.positions.length}</dd>
              </div>
              <div>
                <dt>成员</dt>
                <dd>{viewModel.people.length}</dd>
              </div>
              <div>
                <dt>任职记录</dt>
                <dd>{viewModel.placementsCount}</dd>
              </div>
            </dl>
          </section>

          {canManage && (
            <StructureForms
              key={viewModel.revision}
              org={viewModel}
              service={service}
              refresh={refreshStructure}
            />
          )}
          {canManage && runtime && (
            <details className="organization-admin-tools organization-flow-tools" open>
              <summary>流程模板配置</summary>
              <FlowDesigner
                runtime={runtime}
                units={viewModel.units.filter((unit) => unit.isActive).map(({ id, name }) => ({ id, name }))}
                positions={viewModel.positions.filter((position) => position.isActive).map(({ id, title }) => ({ id, name: title }))}
                people={viewModel.people
                  .filter((person) => person.isActive && person.accountActive && person.memberType === "internal")
                  .map(({ membershipId, displayName }) => ({ id: membershipId, name: displayName }))}
              />
            </details>
          )}
          <section aria-label="组织单元">
            <h2>部门</h2>
            {viewModel.units.length ? (
              <ul>
                {viewModel.units.map((unit) => (
                  <li key={unit.id}>
                    <strong>{unit.name}</strong>
                    <span>{unit.code}</span>
                    <span>{unit.isActive ? "启用" : "停用"}</span>
                    {canManage && unit.parentId !== null ? (
                      <button
                        type="button"
                        onClick={() =>
                          void service
                            .updateUnit(unit.id, {
                              expected_revision: viewModel.revision,
                              is_active: !unit.isActive,
                            })
                            .then(refreshStructure)
                            .catch((error) => setErrorMessage(messageForError(error)))
                        }
                      >
                        {unit.isActive ? "停用" : "启用"}
                      </button>
                    ) : null}
                  </li>
                ))}
              </ul>
            ) : (
              <p>暂无部门</p>
            )}
          </section>

          <section aria-label="组织职位">
            <h2>职位</h2>
            {viewModel.positions.length ? (
              <ul>
                {viewModel.positions.map((position) => (
                  <li key={position.id}>
                    <strong>{position.title}</strong>
                    <span>{position.level}</span>
                    <span>{position.isActive ? "启用" : "停用"}</span>
                    {canManage ? (
                      <button
                        type="button"
                        onClick={() =>
                          void service
                            .updatePosition(position.id, {
                              expected_revision: viewModel.revision,
                              is_active: !position.isActive,
                            })
                            .then(refreshStructure)
                            .catch((error) => setErrorMessage(messageForError(error)))
                        }
                      >
                        {position.isActive ? "停用" : "启用"}
                      </button>
                    ) : null}
                    {mayManage ? (
                      <button
                        aria-label={`删除 ${position.title} 职位`}
                        disabled={!canManage}
                        onClick={() => void deletePosition(position)}
                        type="button"
                      >
                        删除
                      </button>
                    ) : null}
                  </li>
                ))}
              </ul>
            ) : (
              <p>暂无职位</p>
            )}
          </section>

          <section aria-label="组织成员" id="member-list">
            <h2>成员</h2>
            <div className="organization-filters" aria-label="成员筛选">
              <label>
                姓名或邮箱
                <input
                  value={memberSearch}
                  onChange={(event) => setMemberSearch(event.target.value)}
                />
              </label>
              <label>
                部门
                <select value={memberUnit} onChange={(event) => setMemberUnit(event.target.value)}>
                  <option value="">全部</option>
                  {viewModel.units.map((unit) => (
                    <option key={unit.id} value={unit.id}>
                      {unit.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                职位
                <select
                  value={memberPosition}
                  onChange={(event) => setMemberPosition(event.target.value)}
                >
                  <option value="">全部</option>
                  {viewModel.positions.map((position) => (
                    <option key={position.id} value={position.id}>
                      {position.title}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                主管
                <select
                  value={memberManager}
                  onChange={(event) => setMemberManager(event.target.value)}
                >
                  <option value="">全部</option>
                  {viewModel.people
                    .filter((person) => person.isActive && person.accountActive)
                    .map((person) => (
                      <option key={person.membershipId} value={person.membershipId}>
                        {person.displayName}
                      </option>
                    ))}
                </select>
              </label>
              <label>
                角色
                <select value={memberRole} onChange={(event) => setMemberRole(event.target.value)}>
                  <option value="">全部</option>
                  {[...new Set(viewModel.people.map((person) => person.role))].map((role) => (
                    <option key={role}>{role}</option>
                  ))}
                </select>
              </label>
              <label>
                状态
                <select
                  value={memberStatus}
                  onChange={(event) => setMemberStatus(event.target.value)}
                >
                  <option value="">全部</option>
                  <option value="active">启用</option>
                  <option value="inactive">停用</option>
                </select>
              </label>
            </div>
            {visibleMembers.length ? (
              <ul>
                {visibleMembers.map((person) => {
                  const managerId = readNumber(asObject(viewModel.placements.find(
                    (row) => readNumber(asObject(row).membership_id) === person.membershipId,
                  )).manager_membership_id);
                  return (
                    <li key={person.membershipId}>
                      <strong>{person.displayName}</strong>
                      <span>{person.username}</span>
                      <span>{person.email}</span>
                      <span>
                        {viewModel.units.find(
                          (unit) =>
                            unit.id ===
                            readNumber(
                              asObject(
                                viewModel.placements.find(
                                  (row) =>
                                    readNumber(asObject(row).membership_id) === person.membershipId,
                                ),
                              ).unit_id,
                            ),
                        )?.name ?? "未分配部门"}
                      </span>
                      <span>
                        {viewModel.positions.find(
                          (position) =>
                            position.id ===
                            readNumber(
                              asObject(
                                viewModel.placements.find(
                                  (row) =>
                                    readNumber(asObject(row).membership_id) === person.membershipId,
                                ),
                              ).position_id,
                            ),
                        )?.title ?? "未分配职位"}
                      </span>
                      <span>
                        主管：
                        {managerId
                          ? viewModel.people.find((candidate) => candidate.membershipId === managerId)?.displayName ?? "已配置，姓名不可见"
                          : "未指定"}
                      </span>
                      <span>{person.role}</span>
                      <span>{person.memberType}</span>
                      {canManage ? (
                        <>
                          <label>
                            组织角色
                            <select
                              aria-label={`${person.username} 角色`}
                              value={person.role}
                              disabled={!internalRoles.includes(person.role as UserRole)}
                              onChange={(event) =>
                                void service
                                  .updateMember(person.membershipId, {
                                    expected_revision: viewModel.revision,
                                    role: event.target.value as UserRole,
                                  })
                                  .then(refreshStructure)
                                  .catch((error) => setErrorMessage(messageForError(error)))
                              }
                            >
                              {[...new Set([...internalRoles, person.role])].map((role) => (
                                <option key={role}>{role}</option>
                              ))}
                            </select>
                          </label>
                          <button
                            type="button"
                            disabled={person.role === "admin"}
                            onClick={() =>
                              void service
                                .updateMember(person.membershipId, {
                                  expected_revision: viewModel.revision,
                                  is_active: !person.isActive,
                                })
                                .then(refreshStructure)
                                .catch((error) => setErrorMessage(messageForError(error)))
                            }
                          >
                            {person.isActive ? "停用成员" : "启用成员"}
                          </button>
                          {platformAdmin && runtime && person.userId > 0 && person.isActive && person.accountActive &&
                            (person.role !== "admin" || person.userId === currentId) && (
                            <button type="button" onClick={() => setResetTarget(person)}>
                              {person.userId === currentId ? "修改我的密码" : "重置密码"}
                            </button>
                          )}
                        </>
                      ) : (
                        <span>
                          {person.isActive && person.accountActive
                            ? "启用"
                            : person.isActive
                              ? "账号已停用"
                              : "停用"}
                        </span>
                      )}
                      {canManage && person.isActive && person.accountActive ? (
                        <PlacementEditor
                          key={viewModel.revision}
                          person={person}
                          viewModel={viewModel}
                          service={service}
                          onSaved={refreshStructure}
                          onError={(error) => setErrorMessage(messageForError(error))}
                        />
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            ) : viewModel.people.length ? (
              <div>
                <p role="status">没有匹配的成员</p>
                <button type="button" onClick={() => {
                  setMemberSearch("");
                  setMemberRole("");
                  setMemberUnit("");
                  setMemberPosition("");
                  setMemberManager("");
                  setMemberStatus("");
                }}>清除筛选</button>
              </div>
            ) : (
              <p>暂无成员</p>
            )}
          </section>
        </>
      ) : null}
      {runtime && mayManage && organizationId ? (
        <AuditList runtime={runtime} organizationId={organizationId} />
      ) : null}
      {runtime && mayManage && organizationId ? <ApprovalSettings runtime={runtime} /> : null}
      {mayManage ? <RolePermissions service={service} /> : null}
      {runtime && platformAdmin && canManage && viewModel ? (
        <MemberEnrollment
          roles={internalRoles}
          runtime={runtime}
          service={service}
          viewModel={viewModel}
          onSaved={refreshStructure}
        />
      ) : null}
    </main>
  );
}

function PlacementEditor({
  person,
  viewModel,
  service,
  onSaved,
  onError,
}: {
  person: PersonRow;
  viewModel: OrganizationViewModel;
  service: OrganizationService;
  onSaved: () => Promise<void>;
  onError: (error: unknown) => void;
}) {
  const placement = viewModel.placements.find(
    (item) => readNumber(asObject(item).membership_id) === person.membershipId,
  );
  const current = asObject(placement);
  const [unitId, setUnitId] = useState(readNumber(current.unit_id, viewModel.units[0]?.id ?? 0));
  const [positionId, setPositionId] = useState(
    readNumber(
      current.position_id,
      viewModel.positions.find((item) => item.unitId === unitId)?.id ?? 0,
    ),
  );
  const [managerId, setManagerId] = useState(readNumber(current.manager_membership_id, 0));
  const positions = viewModel.positions.filter(
    (position) => position.unitId === unitId && position.isActive,
  );
  return (
    <div className="organization-placement">
      <label>
        部门
        <select
          value={unitId}
          onChange={(event) => {
            const next = Number(event.target.value);
            setUnitId(next);
            setPositionId(
              viewModel.positions.find((item) => item.unitId === next && item.isActive)?.id ?? 0,
            );
          }}
        >
          {viewModel.units
            .filter((unit) => unit.isActive)
            .map((unit) => (
              <option key={unit.id} value={unit.id}>
                {unit.name}
              </option>
            ))}
        </select>
      </label>
      <label>
        职位
        <select value={positionId} onChange={(event) => setPositionId(Number(event.target.value))}>
          {positions.map((position) => (
            <option key={position.id} value={position.id}>
              {position.title}
            </option>
          ))}
        </select>
      </label>
      <label>
        直属主管
        <select value={managerId} onChange={(event) => setManagerId(Number(event.target.value))}>
          <option value={0}>无</option>
          {viewModel.people
            .filter(
              (item) =>
                item.membershipId !== person.membershipId &&
                item.accountActive &&
                item.isActive &&
                item.memberType === "internal",
            )
            .map((item) => (
              <option key={item.membershipId} value={item.membershipId}>
                {item.username}
              </option>
            ))}
        </select>
      </label>
      <button
        type="button"
        disabled={!unitId || !positionId}
        onClick={() =>
          void service
            .updatePlacement(person.membershipId, {
              expected_revision: viewModel.revision,
              unit_id: unitId,
              position_id: positionId,
              manager_membership_id: managerId || null,
            })
            .then(onSaved)
            .catch(onError)
        }
      >
        保存归属
      </button>
    </div>
  );
}

function StructureForms({
  org,
  service,
  refresh,
}: {
  org: OrganizationViewModel;
  service: OrganizationService;
  refresh: () => Promise<void>;
}) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [unitId, setUnitId] = useState(0);
  const [positionId, setPositionId] = useState(0);
  const unit = org.units.find((row) => row.id === unitId);
  const position = org.positions.find((row) => row.id === positionId);
  const units = org.units.filter((row) => row.isActive);
  const revision = { expected_revision: org.revision };
  async function save(change: () => Promise<unknown>) {
    setPending(true);
    setError("");
    try {
      await change();
      await refresh();
    } catch (e) {
      setError(
        errorStatus(e) === 409
          ? "修改冲突，请确认编码未重复、归属关系有效并刷新组织架构。"
          : messageForError(e),
      );
    } finally {
      setPending(false);
    }
  }
  return (
    <section className="organization-admin-tools">
      <h2>部门与职位维护</h2>
      {error && <p role="alert">{error}</p>}
      <form
        key={"unit" + unitId}
        onSubmit={(e) => {
          e.preventDefault();
          const data = new FormData(e.currentTarget);
          const fields = {
            ...revision,
            name: String(data.get("name")).trim(),
            code: String(data.get("code")).trim(),
            ...(unit?.parentId === null ? {} : { parent_id: Number(data.get("parent")) }),
          };
          void save(() =>
            unit ? service.updateUnit(unit.id, fields) : service.createUnit(fields),
          );
        }}
      >
        <label>
          维护部门
          <select value={unitId} onChange={(e) => setUnitId(Number(e.target.value))}>
            <option value={0}>新增</option>
            {org.units.map((row) => (
              <option value={row.id} key={row.id}>
                {row.name}
              </option>
            ))}
          </select>
        </label>
        {unit?.parentId !== null && (
          <label>
            上级部门
            <select name="parent" required defaultValue={unit?.parentId ?? units[0]?.id}>
              {units
                .filter((row) => row.id !== unitId)
                .map((row) => (
                  <option key={row.id} value={row.id}>
                    {row.name}
                  </option>
                ))}
            </select>
          </label>
        )}
        <label>
          部门名称
          <input name="name" required maxLength={255} defaultValue={unit?.name} />
        </label>
        <label>
          部门编码
          <input
            name="code"
            placeholder="小写字母、数字或短横线"
            required
            maxLength={120}
            pattern="[a-z0-9][a-z0-9\-]*"
            defaultValue={unit?.code}
          />
        </label>
        <button type="submit" disabled={pending || !units.length}>{unit ? "保存部门" : "新建部门"}</button>
      </form>
      <form
        key={"position" + positionId}
        onSubmit={(e) => {
          e.preventDefault();
          const data = new FormData(e.currentTarget);
          const fields = {
            ...revision,
            title: String(data.get("title")).trim(),
            level: String(data.get("level")).trim() || null,
            unit_id: Number(data.get("unit")),
          };
          void save(() =>
            position ? service.updatePosition(position.id, fields) : service.createPosition(fields),
          );
        }}
      >
        <label>
          维护职位
          <select value={positionId} onChange={(e) => setPositionId(Number(e.target.value))}>
            <option value={0}>新增</option>
            {org.positions.map((row) => (
              <option key={row.id} value={row.id}>
                {row.title} · {org.units.find((u) => u.id === row.unitId)?.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          所属部门
          <select required name="unit" defaultValue={position?.unitId ?? units[0]?.id}>
            {units.map((row) => (
              <option key={row.id} value={row.id}>
                {row.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          职位名称
          <input required name="title" maxLength={255} defaultValue={position?.title} />
        </label>
        <label>
          职级
          <input
            name="level"
            maxLength={80}
            defaultValue={position?.level === "未分级" ? "" : position?.level}
          />
        </label>
        <button type="submit" disabled={pending || !units.length}>{position ? "保存职位" : "新建职位"}</button>
      </form>
    </section>
  );
}

function AuditList({ runtime, organizationId }: { runtime: AppRuntime; organizationId: number }) {
  const [items, setItems] = useState<unknown[]>([]);
  const [action, setAction] = useState("");
  const [actor, setActor] = useState("");
  const [after, setAfter] = useState("");
  useEffect(() => {
    let active = true;
    void runtime.services.audit
      .listAuditEvents({
        limit: 50,
        ...(action ? { action } : {}),
        ...(actor && Number(actor) > 0 ? { actor_user_id: Number(actor) } : {}),
        ...(after ? { created_after: new Date(after).toISOString() } : {}),
      })
      .then((result) => {
        if (active) setItems(readArray(asObject(result).items));
      })
      .catch(() => {
        if (active) setItems([]);
      });
    return () => {
      active = false;
    };
  }, [runtime, organizationId, action, actor, after]);
  return (
    <section className="hx-card" aria-label="组织操作审计">
      <h2>操作审计</h2>
      <div className="organization-filters">
        <label>
          动作
          <input
            value={action}
            onChange={(event) => setAction(event.target.value)}
            placeholder="如 organization.member.update"
          />
        </label>
        <label>
          操作人用户 ID
          <input
            type="number"
            min="1"
            value={actor}
            onChange={(event) => setActor(event.target.value)}
          />
        </label>
        <label>
          起始时间
          <input
            type="datetime-local"
            value={after}
            onChange={(event) => setAfter(event.target.value)}
          />
        </label>
      </div>
      {items.length ? (
        <ul>
          {items.map((value, index) => {
            const row = asObject(value);
            return (
              <li key={String(row.id ?? index)}>
                {readString(row.action, "组织操作")} · 操作人 #{String(row.actor_user_id ?? "系统")}{" "}
                · {readString(row.created_at)}
              </li>
            );
          })}
        </ul>
      ) : (
        <p>没有符合条件的操作记录</p>
      )}
    </section>
  );
}

function ApprovalSettings({ runtime }: { runtime: AppRuntime }) {
  const [levels, setLevels] = useState<1 | 2>(1);
  const [message, setMessage] = useState("");
  useEffect(() => {
    let active = true;
    void runtime.auth.client
      .request<{ approval_levels: 1 | 2 }>("/office/settings/approvals")
      .then((value) => {
        if (active) setLevels(value.approval_levels);
      })
      .catch(() => {
        if (active) setMessage("读取审批配置失败");
      });
    return () => {
      active = false;
    };
  }, [runtime]);
  return (
    <section className="hx-card" aria-label="审批配置">
      <h2>审批配置</h2>
      <label>
        审批层级
        <select value={levels} onChange={(event) => setLevels(Number(event.target.value) as 1 | 2)}>
          <option value={1}>一级审批</option>
          <option value={2}>两级审批</option>
        </select>
      </label>
      <button
        className="hx-primary"
        type="button"
        onClick={() => {
          setMessage("");
          void runtime.auth.client
            .request<{ approval_levels: 1 | 2 }>("/office/settings/approvals", {
              method: "PUT",
              body: { approval_levels: levels },
            })
            .then(() => setMessage("已保存"))
            .catch(() => setMessage("保存失败，请检查主管配置后重试"));
        }}
      >
        保存审批配置
      </button>
      {message && <p role="status">{message}</p>}
    </section>
  );
}

function RolePermissions({ service }: { service: OrganizationService }) {
  const [roles, setRoles] = useState<{ name: string; permissions: string[] }[]>([]);
  useEffect(() => {
    let active = true;
    void service
      .listRoles()
      .then((value) => {
        if (active) setRoles(value);
      })
      .catch(() => {
        if (active) setRoles([]);
      });
    return () => {
      active = false;
    };
  }, [service]);
  return (
    <section className="hx-card" aria-label="角色权限说明">
      <h2>角色权限</h2>
      {roles.length ? (
        <ul>
          {roles.map((role) => (
            <li key={role.name}>
              <strong>{role.name}</strong>
              <span>{role.permissions.join("、") || "未分配权限"}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p>暂时无法读取角色权限</p>
      )}
    </section>
  );
}

export function AccountEnrollment({runtime, close, onSaved}: {
  runtime: AppRuntime; close: () => void; onSaved: () => Promise<void>;
}) {
  const service = runtime.services.organization;
  const {value, error, reload} = useOfficeQuery(
    useCallback(async () => mapOrganization(await service.getStructure()), [service]), false,
  );
  const [saving, setSaving] = useState(false);
  return <OfficeDialog title="新建账号" onDismiss={() => { if (!saving) close(); }}>
    {value ? <MemberEnrollment roles={["user", "manager", "org_admin"]} runtime={runtime}
      service={service} viewModel={value} onSaved={onSaved} onPending={setSaving} /> :
      <Feedback error={error} reload={reload} />}
  </OfficeDialog>;
}

function MemberEnrollment({
  roles,
  runtime,
  service,
  viewModel,
  onSaved,
  onPending,
}: {
  onPending?: (value: boolean) => void;
  roles: UserRole[];
  runtime: AppRuntime;
  service: OrganizationService;
  viewModel: OrganizationViewModel;
  onSaved: () => Promise<void>;
}) {
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState(false);
  const units = viewModel.units.filter((unit) => unit.isActive);
  const [selectedUnit, setSelectedUnit] = useState(0);
  const activeUnit = units.find((row) => row.id === selectedUnit)?.id ?? units[0]?.id;
  const positions = viewModel.positions.filter(
    (position) => position.isActive && position.unitId === activeUnit,
  );
  return (
    <section id="new-member" className="hx-card organization-enrollment" aria-label="新员工入职">
      {!onPending && <h2>新员工入职</h2>}
      <p>创建新账号并加入当前组织。已有账号的资料保持不变。</p>
      <form
        className="hx-form"
        onSubmit={(event) => {
          event.preventDefault();
          const formElement = event.currentTarget;
          const form = new FormData(formElement);
          setMessage("");
          const password = String(form.get("password"));
          if (Array.from(password.trim()).length < 8 || new TextEncoder().encode(password).length > 72) {
            setMessage("初始密码至少 8 个字符，且不超过 72 个 UTF-8 字节");
            return;
          }
          setPending(true);
          onPending?.(true);
          void (async () => {
            let createdId = 0;
            try {
              const created = await runtime.services.users.createUser({
                username: String(form.get("username")).trim(),
                display_name: String(form.get("display_name")).trim(),
                email: String(form.get("email")).trim(),
                password,
                role: form.get("role") as UserRole,
              });
              const membershipId = readNumber(created.membership_id);
              createdId = membershipId;
              const latest = mapOrganization(await service.getStructure());
              await service.updatePlacement(membershipId, {
                expected_revision: latest.revision,
                unit_id: Number(form.get("unit_id")),
                position_id: Number(form.get("position_id")),
                manager_membership_id: Number(form.get("manager_membership_id")) || null,
              });
              setMessage("成员已加入当前组织");
              await onSaved();
              formElement.reset();
            } catch (error) {
              if (createdId) {
                formElement.reset();
                setMessage("账号已创建，归属未保存。请在组织成员中补全该成员的部门、职位与主管。");
                await onSaved();
                return;
              }
              setMessage(
                errorStatus(error) === 409
                  ? "账号创建冲突或当前为单用户模式，请检查用户名、邮箱和系统配置"
                  : "入职未完成，请检查必填信息及部门职位设置",
              );
            } finally {
              setPending(false);
              onPending?.(false);
            }
          })();
        }}
      >
        <label>
          姓名
          <input name="display_name" required maxLength={255} />
        </label>
        <label>
          登录账号
          <input name="username" required autoComplete="off" />
        </label>
        <label>
          邮箱
          <input name="email" type="email" required />
        </label>
        <label>
          初始密码
          <input
            name="password"
            type="password"
            required
            minLength={8}
            placeholder="至少 8 个字符"
            autoComplete="new-password"
          />
        </label>
        <label>
          组织角色
          <select name="role">
            {roles.map((role) => <option key={role} value={role}>{role}</option>)}
          </select>
        </label>
        <label>
          部门
          <select
            name="unit_id"
            required
            value={activeUnit ?? ""}
            onChange={(e) => setSelectedUnit(Number(e.target.value))}
          >
            {units.map((unit) => (
              <option key={unit.id} value={unit.id}>
                {unit.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          职位
          <select name="position_id" key={activeUnit} required>
            {positions.map((position) => (
              <option key={position.id} value={position.id}>
                {position.title}
              </option>
            ))}
          </select>
        </label>
        <label>
          直属主管
          <select name="manager_membership_id" defaultValue="">
            <option value="">暂不指定</option>
            {viewModel.people
              .filter(
                (person) =>
                  person.isActive && person.accountActive && person.memberType === "internal",
              )
              .map((person) => (
                <option key={person.membershipId} value={person.membershipId}>
                  {person.displayName}
                </option>
              ))}
          </select>
        </label>
        <button type="submit" className="hx-primary" disabled={pending || !units.length || !positions.length}>
          {pending ? "正在创建" : "创建并加入组织"}
        </button>
        {message && <p role="status">{message}</p>}
      </form>
    </section>
  );
}
