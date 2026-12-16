import { useCallback, useEffect, useState } from "react";
import type { AppRuntime } from "../app/appRuntime";
import "./FlowDesigner.css";

type Kind =
  | "data_export"
  | "vacancy" | "candidate" | "training" | "care" | "purchase"
  | "leave"
  | "general"
  | "expense"
  | "certificate"
  | "seal"
  | "asset"
  | "repair"
  | "attendance"
  | "project"
  | "supervision"
  | "onboard"
  | "regularize"
  | "transfer"
  | "offboard"
  | "report";
type Action =
  | "checkin" | "assess" | "feedback" | "quote" | "order" | "receive"
  | "approve"
  | "cc"
  | "repair"
  | "accept"
  | "rate"
  | "issue"
  | "sign"
  | "return"
  | "inspect"
  | "handover"
  | "register"
  | "confirm";
type Source = "manager" | "department_head" | "director" | "members" | "role" | "position" | "department" | "applicant";
type Mode = "sequence" | "all" | "any" | "quorum";
type Node = {
  key: string;
  name: string;
  action: Action;
  source: Source;
  members: number[];
  target_id: number | null;
  role: string | null;
  mode: Mode;
  quorum: number | null;
  deputy_id?: number | null;
  escalation_id?: number | null;
  match?: "all" | "any";
  parallel_group?: string | null;
  min_quantity?: number | null;
  min_cents: number | null;
  max_cents: number | null;
  unit_id: number | null;
  hours: number;
  return_to: string | null;
};
type Scope = { kind: Kind; unit_id: number; expected_revision: number; reason: string };
type Template = Scope & { nodes: Node[]; draft_token?: string | null };
type FlowVersion = {
  draft_token?: string | null;
  author_id?: number;
  created_at?: string;
  id: number;
  kind: Kind;
  revision: number;
  unit_id: number;
  nodes: Node[];
  state: string;
  reason: string;
};
type FlowList = { revision: number; draft: FlowVersion | null; history: FlowVersion[] };
type PreviewNode = Partial<Pick<Node, "key" | "name" | "action">> & { actors?: number[] };

type Props = {
  runtime: AppRuntime;
  units: { id: number; name: string }[];
  positions?: { id: number; name: string }[];
  people: { id: number; name: string }[];
};
const businessTypes: { kind: Kind; label: string }[] = [
  { kind: "leave", label: "请假" },
  { kind: "data_export", label: "明细导出审批" },
  { kind: "vacancy", label: "招聘需求" },
  { kind: "candidate", label: "应聘申请" },
  { kind: "training", label: "培训报名" },
  { kind: "care", label: "关怀活动" },
  { kind: "purchase", label: "采购申请" },
  { kind: "supervision", label: "督办任务" },
  { kind: "onboard", label: "入职登记" },
  { kind: "regularize", label: "转正申请" },
  { kind: "transfer", label: "调岗申请" },
  { kind: "offboard", label: "离职申请" },
  { kind: "general", label: "通用申请" },
  { kind: "expense", label: "费用报销" },
  { kind: "certificate", label: "证明申请" },
  { kind: "seal", label: "用印" },
  { kind: "asset", label: "资产借还" },
  { kind: "repair", label: "报修" },
  { kind: "attendance", label: "考勤补签" },
  { kind: "project", label: "项目交接" },
  { kind: "report", label: "报告审核" },
];
const actionLabels: Record<Action, string> = {
  approve: "审批",
  checkin: "本人签到", assess: "考核登记", feedback: "活动反馈",
  quote: "询价", order: "下单", receive: "验收入库",
  cc: "抄送",
  repair: "维修办理",
  accept: "验收",
  rate: "评价",
  issue: "资产发放",
  sign: "签收",
  return: "归还",
  inspect: "归还验收",
  handover: "交付",
  register: "人事登记",
  confirm: "接收确认",
};
const sourceLabels: Record<Source, string> = {
  manager: "直属主管",
  director: "上级主管",
  department_head: "申请人所在部门负责人",
  members: "指定成员",
  role: "组织角色",
  position: "指定职位成员",
  department: "指定部门成员",
  applicant: "原发起人",
};
const modeLabels: Record<Mode, string> = {
  sequence: "依次办理",
  all: "全员完成",
  any: "任一人完成",
  quorum: "达到指定人数",
};
const emptyNode = (index: number, action: Action = "approve"): Node => ({
  key: `node-${index}`,
  name: actionLabels[action],
  action,
  source: "manager",
  members: [],
  target_id: null,
  role: null,
  mode: "all",
  quorum: null,
  min_cents: null,
  max_cents: null,
  unit_id: null,
  hours: 24,
  return_to: null,
});
function preset(kind: Kind): Node[] {
  if (kind === "candidate")
    return [{ ...emptyNode(1), name: "面试评价" }, { ...emptyNode(2), name: "录用审批", source: "director" }];
  if (kind === "training")
    return [emptyNode(1), { ...emptyNode(2, "checkin"), source: "applicant" }, emptyNode(3, "assess")];
  if (kind === "care") return [emptyNode(1), { ...emptyNode(2, "feedback"), source: "applicant" }];
  if (kind === "purchase")
    return [emptyNode(1), { ...emptyNode(2, "quote"), source: "members" },
      { ...emptyNode(3, "order"), source: "members" }, { ...emptyNode(4, "receive"), source: "members" }];
  if (kind === "supervision")
    return [
      emptyNode(1),
      { ...emptyNode(2, "handover"), name: "任务反馈", source: "members" },
      { ...emptyNode(3, "accept"), name: "督办验收", source: "applicant", return_to: "node-2" },
    ];
  if (["onboard", "regularize", "transfer", "offboard"].includes(kind))
    return [
      emptyNode(1),
      { ...emptyNode(2, "register"), source: "role", role: "admin", mode: "any" },
    ];
  if (kind === "repair")
    return [
      emptyNode(1),
      { ...emptyNode(2, "repair"), source: "role", role: "维修人员" },
      { ...emptyNode(3, "accept"), source: "applicant", return_to: "node-2" },
      { ...emptyNode(4, "rate"), source: "applicant" },
    ];
  if (kind === "asset")
    return [
      emptyNode(1),
      { ...emptyNode(2, "issue"), source: "role", role: "资产管理员" },
      { ...emptyNode(3, "sign"), source: "applicant" },
      { ...emptyNode(4, "return"), source: "applicant" },
      { ...emptyNode(5, "inspect"), source: "role", role: "资产管理员" },
    ];
  if (kind === "project")
    return [
      { ...emptyNode(1, "handover"), source: "manager" },
      { ...emptyNode(2, "confirm"), source: "applicant" },
      { ...emptyNode(3, "accept"), source: "manager" },
    ];
  if (kind === "expense")
    return [emptyNode(1), { ...emptyNode(2), name: "金额达到阈值时复核", min_cents: 100000 }];
  // 当前后端 seal 仅接受审批和抄送；印章办理待对应业务动作接入后再加入预置。
  if (kind === "seal")
    return [
      emptyNode(1),
      { ...emptyNode(2), name: "法务复核", source: "role", role: "法务" },
      { ...emptyNode(3), name: "行政复核", source: "role", role: "行政" },
    ];
  if (kind === "report")
    return [emptyNode(1), { ...emptyNode(2), name: "部门负责人批准", source: "director" }];
  return [emptyNode(1)];
}
function versionChanges(before: Node[], after: Node[]) {
  const changes: string[] = [];
  const previous = new Map(before.map((n, index) => [n.key, { n, index }]));
  after.forEach((n, index) => {
    const old = previous.get(n.key);
    if (!old) changes.push("新增 " + n.name);
    else if (old.index !== index || Object.keys({ ...old.n, ...n }).some((k) =>
      JSON.stringify(old.n[k as keyof Node]) !== JSON.stringify(n[k as keyof Node]))) {
      changes.push("调整 " + n.name);
    }
    previous.delete(n.key);
  });
  for (const { n } of previous.values()) changes.push("移除 " + n.name);
  return changes.join("、") || "与当前编辑内容一致";
}

function errorText(error: unknown) {
  const status =
    error && typeof error === "object" ? Number((error as { status?: unknown }).status) : 0;
  if (status === 409) return "模板版本已变化，本地草稿已保留。刷新版本后可重新复制或继续编辑。";
  if (status === 403) return "仅当前组织管理员可以管理流程模板。";
  return error instanceof Error ? error.message : "操作失败，请重试。";
}

export function FlowDesigner({ runtime, units, positions = [], people }: Readonly<Props>) {
  const [kind, setKind] = useState<Kind>("leave");
  const [draftToken, setDraftToken] = useState<string | null>(null);
  const [unitId, setUnitId] = useState(0);
  const [revision, setRevision] = useState(0);
  const [nodes, setNodes] = useState<Node[]>(preset("leave"));
  const [history, setHistory] = useState<FlowVersion[]>([]);
  const [reason, setReason] = useState("");
  const [applicantId, setApplicantId] = useState(people[0]?.id ?? 0);
  const [quantity, setQuantity] = useState(0);
  const [amountCents, setAmountCents] = useState(0);
  const [preview, setPreview] = useState<PreviewNode[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [readOnly, setReadOnly] = useState(false);
  const base = "/api/office/settings/flows";

  const load = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const result = await runtime.auth.client.request<FlowList>(
        `${base}?kind=${kind}&unit_id=${unitId}`,
      );
      setRevision(result.revision ?? 0);
      setHistory(result.history ?? []);
      setDraftToken(result.draft?.draft_token ?? null);
      setReadOnly(false);
      if (result.draft) {
        setNodes(result.draft.nodes);
        setReason(result.draft.reason ?? "");
        setMessage("已读取当前草稿");
      } else if (result.history?.[0]?.state === "published") {
        setNodes(result.history[0].nodes);
        setReason("");
        setMessage("已载入当前发布版本，编辑后可另存为草稿");
      } else {
        setNodes(preset(kind));
        setReason("");
        setMessage("已载入业务预设，可继续编辑");
      }
      setPreview([]);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }, [kind, unitId, runtime]);
  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const template = (): Template => ({
    kind,
    unit_id: unitId,
    expected_revision: revision,
    reason: reason.trim(),
    nodes: nodes.map((node) => ({ ...node })),
    draft_token: draftToken,
  });
  const updateNode = (index: number, patch: Partial<Node>) => {
    setPreview([]);
    setNodes((current) => current.map((node, i) => (i === index ? { ...node, ...patch } : node)));
  };
  async function saveDraft() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await runtime.auth.client.request<FlowVersion>(`${base}/draft`, {
        method: "POST",
        body: template(),
      });
      setRevision((result.revision ?? 0) || revision);
      setDraftToken(result.draft_token ?? null);
      setMessage("草稿已保存；生效路线未改变");
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  async function runPreview() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await runtime.auth.client.request<{ nodes: PreviewNode[] }>(`${base}/preview`, {
        method: "POST",
        body: { ...template(), applicant_id: applicantId, amount_cents: amountCents, quantity },
      });
      setPreview(result.nodes ?? []);
      setMessage("试算完成；未创建单据、扣减预算或发送消息");
    } catch (e) {
      setPreview([]);
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  async function publish() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await runtime.auth.client.request<FlowVersion>(`${base}/publish`, {
        method: "POST",
        body: template(),
      });
      setRevision(result.revision);
      await load();
      setMessage(`已发布版本 ${result.revision}`);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  async function disable() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await runtime.auth.client.request(`${base}/disable`, {
        method: "POST",
        body: { kind, unit_id: unitId, expected_revision: revision, reason: reason.trim() },
      });
      await load();
      setMessage("模板已停用，新申请需等待发布有效版本");
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  function inspect(version: FlowVersion) {
    setPreview([]);
    setNodes(version.nodes.map((node) => ({ ...node })));
    setReason(version.reason ?? "");
    setReadOnly(true);
    setMessage(`正在查看历史版本 ${version.revision}，未修改历史记录`);
  }
  function copyVersion(version: FlowVersion) {
    setReadOnly(false);
    setPreview([]);
    setNodes(version.nodes.map((node) => ({ ...node })));
    setReason(`从版本 ${version.revision} 复制`);
    setMessage(`版本 ${version.revision} 已复制到本地编辑草稿，发布后生成新版本`);
  }
  function addNode(action: Action = "approve", at = nodes.length) {
    setPreview([]);
    setReadOnly(false);
    setNodes((current) => [
      ...current.slice(0, at),
      { ...emptyNode(current.length + 1, action), key: `node-${Date.now()}` },
      ...current.slice(at),
    ]);
  }
  function moveNode(index: number, direction: -1 | 1) {
    setPreview([]);
    setReadOnly(false);
    setNodes((current) => {
      const next = [...current];
      const target = index + direction;
      if (target < 0 || target >= next.length) return current;
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });
  }

  return (
    <section className="flow-designer" aria-label="流程模板管理">
      <header className="flow-designer__header">
        <div>
          <h2>流程模板</h2>
          <p>管理员配置固定路线；员工提交时不能改节点或办理人。</p>
        </div>
        <button type="button" onClick={() => void load()} disabled={busy}>
          重新读取
        </button>
      </header>
      {error && (
        <p role="alert" className="flow-designer__alert">
          {error}
        </p>
      )}
      {message && (
        <output className="flow-designer__notice">{message}</output>
      )}
      <div className="flow-designer__scope">
        <label>
          <span>业务类型</span>
          <select
            aria-label="业务类型"
            value={kind}
            disabled={busy}
            onChange={(event) => {
              setKind(event.target.value as Kind);
              setNodes(preset(event.target.value as Kind));
              setReadOnly(false);
            }}
          >
            {businessTypes.map((item) => (
              <option value={item.kind} key={item.kind}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>适用范围</span>
          <select
            aria-label="适用范围"
            value={unitId}
            disabled={busy}
            onChange={(event) => setUnitId(Number(event.target.value))}
          >
            <option value={0}>当前组织全部部门</option>
            {units.map((unit) => (
              <option key={unit.id} value={unit.id}>
                {unit.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>变更原因</span>
          <input
            aria-label="变更原因"
            maxLength={300}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            placeholder="说明本次模板调整"
            disabled={readOnly}
          />
        </label>
        <span>当前发布版本：{revision || "尚未发布"}</span>
      </div>
      <div className="flow-designer__layout">
        <div className="flow-designer__editor">
          <div className="flow-designer__nodes">
            {nodes.map((node, index) => (
              <article className="flow-designer__node" key={node.key}>
                <header>
                  <h3>
                    节点 {index + 1} · {node.name || actionLabels[node.action]}
                  </h3>
                  <div>
                    <button
                      type="button"
                      aria-label={`在节点 ${index + 1} 前插入`}
                      disabled={readOnly || busy || nodes.length >= 32}
                      onClick={() => addNode(kind === "project" ? "cc" : "approve", index)}
                    >
                      插入
                    </button>
                    <button
                      type="button"
                      aria-label={`上移节点 ${index + 1}`}
                      disabled={readOnly || busy || index === 0}
                      onClick={() => moveNode(index, -1)}
                    >
                      上移
                    </button>
                    <button
                      type="button"
                      aria-label={`下移节点 ${index + 1}`}
                      disabled={readOnly || busy || index === nodes.length - 1}
                      onClick={() => moveNode(index, 1)}
                    >
                      下移
                    </button>
                    <button
                      type="button"
                      aria-label={`删除节点 ${index + 1}`}
                      disabled={readOnly || busy}
                      onClick={() => {
                        setPreview([]);
                        setNodes((current) => current.filter((_, i) => i !== index));
                      }}
                    >
                      删除
                    </button>
                  </div>
                </header>
                <div className="flow-designer__fields">
                  <label>
                    <span>节点名称</span>
                    <input
                      aria-label={`节点 ${index + 1} 名称`}
                      value={node.name}
                      disabled={readOnly}
                      maxLength={80}
                      onChange={(event) => updateNode(index, { name: event.target.value })}
                    />
                  </label>
                  <label>
                    <span>允许动作</span>
                    <select
                      aria-label={`节点 ${index + 1} 动作`}
                      value={node.action}
                      disabled={readOnly}
                      onChange={(event) =>
                        updateNode(index, { action: event.target.value as Action })
                      }
                    >
                      {Object.entries(actionLabels).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    <span>办理人来源</span>
                    <select
                      aria-label={`节点 ${index + 1} 办理人来源`}
                      value={node.source}
                      disabled={readOnly}
                      onChange={(event) =>
                        updateNode(index, { source: event.target.value as Source })
                      }
                    >
                      {Object.entries(sourceLabels).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    <span>多人规则</span>
                    <select
                      aria-label={`节点 ${index + 1} 多人规则`}
                      value={node.mode}
                      disabled={readOnly}
                      onChange={(event) => updateNode(index, { mode: event.target.value as Mode })}
                    >
                      {Object.entries(modeLabels).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </label>
                  {node.source === "members" && (
                    <fieldset>
                      <legend>指定成员</legend>
                      {people.map((person) => (
                        <label key={person.id}>
                          <input
                            type="checkbox"
                            checked={node.members.includes(person.id)}
                            disabled={readOnly}
                            onChange={(event) =>
                              updateNode(index, {
                                members: event.target.checked
                                  ? [...node.members, person.id]
                                  : node.members.filter((id) => id !== person.id),
                              })
                            }
                          />
                          {person.name}
                        </label>
                      ))}
                    </fieldset>
                  )}
                  {node.source === "role" && (
                    <label>
                      <span>角色名称</span>
                      <input
                        aria-label={`节点 ${index + 1} 角色名称`}
                        value={node.role ?? ""}
                        disabled={readOnly}
                        maxLength={64}
                        onChange={(event) =>
                          updateNode(index, { role: event.target.value || null })
                        }
                      />
                    </label>
                  )}
                  {(node.source === "position" || node.source === "department") && (
                    <label>
                      {node.source === "position" ? "职位" : "部门"}
                      <select
                        aria-label={`节点 ${index + 1} 目标范围`}
                        value={node.target_id ?? ""}
                        disabled={readOnly}
                        onChange={(event) =>
                          updateNode(index, { target_id: Number(event.target.value) || null })
                        }
                      >
                        <option value="">请选择</option>
                        {(node.source === "position" ? positions : units).map((target) => (
                          <option key={target.id} value={target.id}>
                            {target.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                  {node.mode === "quorum" && (
                    <label>
                      <span>通过人数</span>
                      <input
                        aria-label={`节点 ${index + 1} 通过人数`}
                        type="number"
                        min={1}
                        value={node.quorum ?? 1}
                        disabled={readOnly}
                        onChange={(event) =>
                          updateNode(index, { quorum: Number(event.target.value) || 1 })
                        }
                      />
                    </label>
                  )}
                  <label>
                    <span>时限（小时）</span>
                    <input
                      aria-label={`节点 ${index + 1} 时限`}
                      type="number"
                      min={1}
                      max={720}
                      value={node.hours}
                      disabled={readOnly}
                      onChange={(event) =>
                        updateNode(index, { hours: Number(event.target.value) || 1 })
                      }
                    />
                  </label>
                  {node.action === "approve" && !["project", "report"].includes(kind) && (
                    <label><span>固定代理人（单人审批）</span>
                      <select value={node.deputy_id ?? ""} disabled={readOnly}
                        onChange={(e) => updateNode(index, { deputy_id: Number(e.target.value) || null })}>
                        <option value="">不允许委托</option>
                        {people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                      </select>
                    </label>
                  )}
                  {node.action !== "cc" && <label><span>超时升级至管理员</span>
                    <select value={node.escalation_id ?? ""} disabled={readOnly}
                      onChange={(e) => updateNode(index, { escalation_id: Number(e.target.value) || null })}>
                      <option value="">仅提醒经办人</option>
                      {people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                    </select>
                  </label>}
                  {kind === "purchase" && node.action === "approve" && <label><span>采购数量达到</span>
                    <input type="number" min={1} max={1000000} value={node.min_quantity ?? ""} disabled={readOnly}
                      onChange={(e) => updateNode(index, { min_quantity: Number(e.target.value) || null })} />
                  </label>}
                  <label>
                    <span>发起部门条件</span>
                    <select
                      aria-label={`节点 ${index + 1} 部门条件`}
                      value={node.unit_id ?? ""}
                      disabled={readOnly}
                      onChange={(event) =>
                        updateNode(index, { unit_id: Number(event.target.value) || null })
                      }
                    >
                      <option value="">全部部门</option>
                      {units.map((unit) => (
                        <option key={unit.id} value={unit.id}>
                          {unit.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  {kind === "expense" && node.action === "approve" && (
                    <>
                      <label>
                        <span>最低金额（分）</span>
                        <input
                          aria-label={`节点 ${index + 1} 最低金额`}
                          type="number"
                          min={0}
                          value={node.min_cents ?? ""}
                          disabled={readOnly}
                          onChange={(event) =>
                            updateNode(index, {
                              min_cents:
                                event.target.value === "" ? null : Number(event.target.value),
                            })
                          }
                        />
                      </label>
                      <label>
                        <span>最高金额（分）</span>
                        <input
                          aria-label={`节点 ${index + 1} 最高金额`}
                          type="number"
                          min={0}
                          value={node.max_cents ?? ""}
                          disabled={readOnly}
                          onChange={(event) =>
                            updateNode(index, {
                              max_cents:
                                event.target.value === "" ? null : Number(event.target.value),
                            })
                          }
                        />
                      </label>
                    </>
                  )}
                  {["approve", "cc"].includes(node.action) && ["expense", "purchase"].includes(kind) &&
                    <label><span>条件组合</span>
                      <select value={node.match ?? "all"} disabled={readOnly}
                        onChange={(e) => updateNode(index, { match: e.target.value as Node["match"] })}>
                        <option value="all">全部命中</option><option value="any">任一命中</option>
                      </select>
                    </label>}
                  {node.action === "approve" && !["project", "report"].includes(kind) && <>
                    {kind !== "candidate" && <label><span>并行组名</span>
                      <input value={node.parallel_group ?? ""} maxLength={24} placeholder="相邻同名分支同时办理"
                        disabled={readOnly} onChange={(e) => updateNode(index, { parallel_group: e.target.value || null })} />
                      <small>使用指定成员会签，各分支人员须不同。全部通过后进入下一步。</small>
                    </label>}
                    {index > 0 && <label><span>审批退回节点</span>
                      <select value={node.return_to ?? ""} disabled={readOnly}
                        onChange={(e) => updateNode(index, { return_to: e.target.value || null })}>
                        <option value="">不允许退回</option>
                        {nodes.slice(0, index).filter((n, i) => n.action === "approve" && !n.unit_id &&
                          n.min_cents == null && n.max_cents == null && !n.min_quantity &&
                          (!n.parallel_group || nodes[i - 1]?.parallel_group !== n.parallel_group))
                          .map((n) => <option key={n.key} value={n.key}>{n.name}</option>)}
                      </select>
                    </label>}
                  </>}
                  {node.action === "accept" && (
                    <label>
                      <span>验收退回节点</span>
                      <select
                        aria-label={`节点 ${index + 1} 返工目标`}
                        value={node.return_to ?? ""}
                        disabled={readOnly}
                        onChange={(event) =>
                          updateNode(index, { return_to: event.target.value || null })
                        }
                      >
                        <option value="">不允许返工</option>
                        {nodes
                          .filter((candidate) => ["repair", "handover"].includes(candidate.action))
                          .map((candidate) => (
                            <option key={candidate.key} value={candidate.key}>
                              {candidate.name}
                            </option>
                          ))}
                      </select>
                    </label>
                  )}
                </div>
              </article>
            ))}
          </div>
          <div className="flow-designer__actions">
            <button type="button" disabled={readOnly || busy} onClick={() => addNode("approve")}>
              插入审批
            </button>
            <button type="button" disabled={readOnly || busy} onClick={() => addNode("cc")}>
              插入抄送
            </button>
            <button type="button" disabled={busy || readOnly} onClick={() => void saveDraft()}>
              保存草稿
            </button>
            <button type="button" disabled={busy || readOnly} onClick={() => void publish()}>
              发布模板
            </button>
            <button
              type="button"
              disabled={busy || readOnly || revision === 0}
              onClick={() => void disable()}
            >
              停用模板
            </button>
          </div>
          <section className="flow-designer__preview" aria-label="流程试算">
            <h3>试算路径</h3>
            <div className="flow-designer__fields">
              <label>
                <span>试算申请人</span>
                <select
                  aria-label="试算申请人"
                  value={applicantId}
                  onChange={(event) => {
                    setPreview([]);
                    setApplicantId(Number(event.target.value));
                  }}
                >
                  {people.map((person) => (
                    <option key={person.id} value={person.id}>
                      {person.name}
                    </option>
                  ))}
                </select>
              </label>
              {kind === "purchase" && <label><span>试算采购数量</span>
                <input type="number" min={0} max={1000000} value={quantity}
                  onChange={(e) => { setPreview([]); setQuantity(Number(e.target.value)); }} />
              </label>}
              <label>
                <span>试算金额（分）</span>
                <input
                  aria-label="试算金额（分）"
                  type="number"
                  min={0}
                  value={amountCents}
                  onChange={(event) => {
                    setPreview([]);
                    setAmountCents(Number(event.target.value) || 0);
                  }}
                />
              </label>
              <button
                type="button"
                disabled={busy || readOnly || !people.length}
                onClick={() => void runPreview()}
              >
                试算路径
              </button>
            </div>
            {preview.length > 0 && (
              <ol>
                {preview.map((row, index) => {
                  const action = row.action && actionLabels[row.action];
                  return (
                    <li key={`${String(row.key ?? index)}-${index}`}>
                      {row.name ?? action ?? "流程节点"}{" "}
                      · 办理人{" "}
                      {Array.isArray(row.actors)
                        ? row.actors
                            .map((id) => people.find((p) => p.id === id)?.name ?? id)
                            .join("、")
                        : "待系统解析"}
                    </li>
                  );
                })}
              </ol>
            )}
            <p>试算只预览匹配路径和办理人，不创建正式单据、扣预算或发通知。</p>
          </section>
        </div>
        <aside className="flow-designer__history">
          <h3>已发布版本</h3>
          {history.length ? (
            history.map((version) => (
              <article key={version.id}>
                <strong>版本 {version.revision}</strong>
                <span>{version.state === "disabled" ? "已停用" : "已发布"}</span>
                {version.author_id && (
                  <small>
                    {people.find((p) => p.id === version.author_id)?.name ??
                      "成员 #" + version.author_id}{" "}
                    · {version.created_at?.slice(0, 10)}
                  </small>
                )}
                <p>{version.reason || "未填写原因"}</p>
                <small>相对此版本 · {versionChanges(version.nodes, nodes)}</small>
                <ol>
                  {version.nodes.map((n) => (
                    <li key={n.key}>
                      {n.name} · {modeLabels[n.mode]}
                    </li>
                  ))}
                </ol>
                <button type="button" onClick={() => inspect(version)}>
                  查看版本
                </button>
                <button
                  type="button"
                  disabled={busy || version.state === "disabled"}
                  onClick={() => copyVersion(version)}
                >
                  复制为草稿
                </button>
              </article>
            ))
          ) : (
            <p>暂无历史版本</p>
          )}
        </aside>
      </div>
    </section>
  );
}
