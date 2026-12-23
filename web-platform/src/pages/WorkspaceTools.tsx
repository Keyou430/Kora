import { useCallback, useEffect, useRef, useState } from "react";
import type { UserResponse } from "../api/services/authService";
import type { AppRuntime } from "../app/appRuntime";
import { parseSseFrames } from "../api/services/chatStream";
import "./WorkspaceTools.css";
import type { Workflow } from "../api/services/officeService";
import { Pager } from "./officeUi";
import { FlowTimeline, TaskControls } from "./FlowProgress";
type HandoverList = {
  fixed: boolean;
  items: { id: number; project_id: number; title: string; workflow: Workflow }[];
};

type Section = "projects" | "calendar" | "library" | "assistant";
type Row = Record<string, unknown>;
type Props = {
  runtime: AppRuntime;
  section: Section;
  user: Pick<UserResponse, "id" | "organization_id" | "membership_id" | "permissions">;
};
const list = (value: unknown): Row[] => {
  if (Array.isArray(value)) return value as Row[];
  if (value && typeof value === "object" && Array.isArray((value as Row).items))
    return (value as { items: Row[] }).items;
  return [];
};
const str = (row: Row, key: string, fallback = "") =>
  String(row[key] ?? row[key.replace(/_([a-z])/g, (_, c: string) => c.toUpperCase())] ?? fallback);
const err = (e: unknown) => (e instanceof Error ? e.message : "请求失败，请重试");

const taskLabels: Record<string, string> = {
  pending: "待处理", in_progress: "进行中", completed: "已完成", cancelled: "已取消",
};

function reminderTime(value: string) {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return "时间未注明";
  return date.toLocaleString("zh-CN", {
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false,
  }) + "（本地时间）";
}

export function WorkspaceTools({ runtime, section, user }: Props) {
  const org = user.organization_id;
  const memberId = user.membership_id;
  const canAssign = user.permissions.includes("org:admin");
  const [changes, setChanges] = useState<Record<string, string>>({});
  const [offset, setOffset] = useState(0);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [projectError, setProjectError] = useState(false);
  const [handoverError, setHandoverError] = useState(false);
  const generation = useRef<symbol | null>(null);
  const target = new URLSearchParams(window.location.search).get("id");
  const linked = target && /^[1-9]\d*$/.test(target) ? target : null;
  const [rows, setRows] = useState<Row[]>([]);
  const [handovers, setHandovers] = useState<HandoverList>({ fixed: false, items: [] });
  const [projects, setProjects] = useState<Row[]>([]);
  const [members, setMembers] = useState<Row[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState("");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [policyQuery, setPolicyQuery] = useState("");
  const [originalReason, setOriginalReason] = useState("");
  const [leaveReason, setLeaveReason] = useState("");
  const [reportPrompt, setReportPrompt] = useState("");
  const [answer, setAnswer] = useState<Row[] | null>(null);
  const [policyAnswer, setPolicyAnswer] = useState("");
  const [projectId, setProjectId] = useState("");
  const [assignee, setAssignee] = useState(String(user.membership_id ?? ""));
  const [taskDue, setTaskDue] = useState("");
  const [reportDraft, setReportDraft] = useState<Row | null>(null);
  const [reportOutput, setReportOutput] = useState("");

  const load = useCallback(async () => {
    const request = Symbol();
    generation.current = request;
    setError("");
    setLoading(true);
    if (org === null) {
      setError("请先选择组织");
      setLoading(false);
      return;
    }
    try {
      if (section === "projects") {
        // 各区域独立处理失败。交接模板未知时禁止把交接任务当普通工作项办理。
        const [projects, tasks, people, flows] = await Promise.allSettled([
          runtime.auth.client.request<unknown>("/api/projects?include_progress=true"),
          runtime.services.workItems.listWorkItems({}),
          canAssign ? runtime.services.organization.getStructure() : Promise.resolve({
            people: [{membership_id: memberId, display_name: "本人", member_type: "internal"}],
          }),
          runtime.auth.client.request<HandoverList>("/api/projects/handovers"),
        ]);
        if (request !== generation.current) return;
        setProjectError(projects.status === "rejected");
        setHandoverError(flows.status === "rejected");
        setProjects(projects.status === "fulfilled" ? list(projects.value) : []);
        setRows(tasks.status === "fulfilled" ? list(tasks.value) : []);
        setHandovers(flows.status === "fulfilled" ? flows.value : {fixed:false, items:[]});
        setMembers(people.status === "fulfilled" ? list(people.value.people).filter(
          person => person.is_active !== false && person.account_active !== false,
        ) : []);
        const failed = [projects, tasks, people, flows].flatMap((result, index) =>
          result.status === "rejected" ? [["项目", "工作项", "成员", "交接流程"][index]] : []);
        if (failed.length) setError(failed.join("、") + "加载失败，请刷新重试");
      } else if (section === "calendar" || section === "library") {
        const result = section === "calendar"
          ? await runtime.services.reminders.listReminders({limit:30, offset, reminder_id:linked ?? undefined})
          : await runtime.services.knowledge.listEntries({page:offset / 30 + 1, page_size:30});
        if (request !== generation.current) return;
        const items = list(result);
        if (!items.length && offset > 0) { setOffset(Math.max(0,offset-30)); return; }
        setRows(items);
        setTotal(Number(result.total ?? items.length));
      } else {
        const [tasks, decisions] = await Promise.allSettled([
          runtime.services.pipeline.listTasks({ limit: 10 }),
          runtime.services.pipeline.listDecisions(),
        ]);
        if (request !== generation.current) return;
        setRows([...(tasks.status === "fulfilled" ? list(tasks.value) : []),
          ...(decisions.status === "fulfilled" ? list(decisions.value) : [])]);
        if (tasks.status === "rejected" || decisions.status === "rejected")
          setError("部分报告任务或审核记录加载失败，请刷新重试");
      }
    } catch (e) {
      if (request === generation.current) { setRows([]); setTotal(0); setError(err(e)); }
    } finally {
      if (request === generation.current) setLoading(false);
    }
  }, [org, runtime, section, canAssign, memberId, linked, offset]);
  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => { generation.current = null; window.clearTimeout(timer); };
  }, [load]);
  useEffect(() => {
    if (linked && !loading) document.getElementById("workspace-target")?.focus();
  }, [linked, loading]);

  async function act(fn: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await fn();
      await load();
    } catch (e) {
      setError(err(e));
    } finally {
      setBusy(false);
    }
  }
  async function createProject() {
    const value = name.trim();
    if (!value) return;
    await act(async () => {
      await runtime.auth.client.request("/api/projects", {
        method: "POST",
        body: { name: value, visibility: "private" },
      });
      setName("");
    });
  }
  async function createTask() {
    if (!title.trim()) return;
    await act(async () => {
      const task = {
        title: title.trim(),
        ...(projectId && handovers.fixed ? {} : { assignee_membership_id: Number(assignee) }),
        task_scope: taskDue ? "day" : "week",
        priority: "medium",
        ...(taskDue ? { due_at: new Date(taskDue).toISOString() } : {}),
      };
      if (projectId)
        await runtime.auth.client.request(`/api/projects/${projectId}/tasks`, {
          method: "POST",
          body: task,
        });
      else await runtime.services.workItems.createWorkItem(task);
      setTitle("");
      setTaskDue("");
    });
  }
  async function createReminder() {
    if (!title.trim() || !body) return;
    await act(async () => {
      await runtime.services.reminders.createReminder({
        title: title.trim(),
        due_date: new Date(body).toISOString(),
        type: "one-time",
        notification_channel: "in-app",
      });
      setTitle("");
      setBody("");
    });
  }
  async function createTaskFollowup(task: Row) {
    await act(async () => {
      const deadline = str(task, "due_at");
      const dueDate = deadline
        ? new Date(deadline)
        : new Date(Date.now() + 24 * 60 * 60 * 1000);
      await runtime.services.reminders.createReminder({
        title: `督办：${str(task, "title", "工作项")}`,
        description: `工作项 #${str(task, "id")} 的站内跟进提醒`,
        due_date: dueDate.toISOString(),
        type: "one-time",
        notification_channel: "in-app",
      });
    });
  }
  async function searchKnowledge() {
    if (busy || !body.trim()) return;
    setAnswer(null);
    setBusy(true);
    setError("");
    try {
      const result = await runtime.services.knowledge.retrieve({ query: body.trim(), limit: 8 });
      setAnswer(
        list(result.citations).map((citation) => ({
          ...citation,
          content: citation.text,
          source: `知识条目 #${citation.entry_id} · ${citation.content_sha256}`,
        })),
      );
    } catch {
      setError("引用检索暂不可用，以下仅按已加载文档的标题和正文匹配。");
      setAnswer(
        rows
          .filter((r) => [str(r, "title"), str(r, "content")].some((v) => v.includes(body.trim())))
          .map((r) => ({ ...r, source: "文档 #" + r.id })),
      );
    } finally {
      setBusy(false);
    }
  }
  function checkOrg() {
    if (runtime.auth.store.getState().organizationId !== org)
      throw new Error("组织已切换，请重新发起请求");
  }
  async function compose(content: string, knowledge: boolean, evidence: Row[] = []) {
    checkOrg();
    const capabilities = await runtime.auth.client.request<Row>("/api/office/capabilities");
    if (!capabilities.model) throw new Error("当前未启用模型服务");
    checkOrg();
    let sessionId = "";
    try {
      const session = await runtime.services.chat.createSession({
        surface: "knowledge",
        title: knowledge ? "Kora 制度问答" : "Kora 请假起草",
      });
      sessionId = String(session.id ?? "");
      if (!sessionId) throw new Error("AI 会话创建失败");
      checkOrg();
      if (knowledge)
        await runtime.services.chat.setKnowledgeScope(sessionId, {
          mode: "selected",
          source_ids: [...new Set(evidence.map((e) => Number(e.entry_id)))],
        });
      checkOrg();
      const response = await runtime.services.chatStream.sendMessageStream(sessionId, {
        office_assist: knowledge ? "policy" : "reason",
        content,
        attachments: [],
        client_message_id: `kora-${Date.now()}`,
        links: [],
        metadata: { mode: "auto", command_mode: false },
      });
      if (!response.ok) throw new Error(`AI 服务返回 ${response.status}`);
      const frames = parseSseFrames(await response.text());
      const text = frames
        .filter((frame) => frame.event === "response.output_text.delta")
        .map((frame) => {
          const value = frame.data as Row;
          return str(value, "delta", str(value, "text", str(value, "content")));
        })
        .join("");
      const failed = frames.some(
        (frame) => frame.event === "response.failed" || frame.event === "upstream.disconnected",
      );
      checkOrg();
      if (failed || !text || !frames.some((f) => f.event === "response.completed"))
        throw new Error("模型未配置或未返回回答");
      if (knowledge) {
        const context = frames.find((f) => f.event === "knowledge.context")?.data as
          | Row
          | undefined;
        const actual = list(context?.citations);
        const ids = [...text.matchAll(/[#＃](\d+)/g)].map((m) => Number(m[1]));
        if (
          !actual.length ||
          context?.rejected_source_count ||
          actual.some(
            (c) =>
              !evidence.some(
                (e) =>
                  e.entry_id === c.entry_id &&
                  e.content_sha256 === c.content_sha256 &&
                  (e.source_locator ?? null) === (c.source_locator ?? null),
              ),
          ) ||
          !ids.length ||
          ids.some((id) => !actual.some((c) => c.entry_id === id))
        )
          throw new Error("回答包含未经授权或未检索到的引用编号，已隐藏回答");
      }
      return text;
    } finally {
      if (sessionId) {
        try {
          await runtime.services.chat.deleteSession(sessionId);
        } catch {
          setNotice("临时会话未能清理，请在会话列表中核对。");
        }
      }
    }
  }
  async function askPolicy() {
    const query = policyQuery.trim();
    if (!query) return;
    setBusy(true);
    setError("");
    setPolicyAnswer("");
    setAnswer([]);
    try {
      const retrieved = await runtime.services.knowledge.retrieve({ query, limit: 8 });
      const citations = list(retrieved.citations);
      if (!citations.length) throw new Error("未检索到可引用的制度");
      if (runtime.auth.store.getState().organizationId !== org)
        throw new Error("组织已切换，请重新发起问题");
      setAnswer(
        citations.map((c) => ({
          ...c,
          content: c.text,
          source: `知识条目 #${c.entry_id} · ${c.content_sha256}`,
        })),
      );
      const response = await compose(query, true, citations);
      checkOrg();
      setPolicyAnswer(response);
    } catch (e) {
      setError(`AI 问答不可用，${err(e)}。请人工核对制度原文。`);
    } finally {
      setBusy(false);
    }
  }
  async function polishReason() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const reason = await compose(
        `将这段请假事由整理成简短的正式中文，仅返回事由正文，不新增事实、不调用工具、不提交申请。原文：${leaveReason.trim()}`,
        false,
      );
      checkOrg();
      setOriginalReason(leaveReason);
      setLeaveReason(reason);
      setNotice((prev) => [prev, "已生成建议，请核对后保存。"].join(" "));
    } catch (e) {
      setError(`AI 起草不可用，${err(e)}。已保留原文，可手工填写。`);
    } finally {
      setBusy(false);
    }
  }
  async function generateLeaveDraft() {
    const reason = leaveReason.trim();
    if (!reason) return;
    sessionStorage.setItem(`kora:draft:${org}:${user.membership_id}`, reason);
    setNotice("事由已保存为纯文本草稿。请核对并填写申请。");
  }
  async function generateReportDraft() {
    if (!reportPrompt.trim()) return;
    setBusy(true);
    setError("");
    try {
      setReportDraft(await runtime.services.pipeline.createDraft({ prompt: reportPrompt.trim() }));
    } catch (e) {
      setError(`报告草稿生成失败：${err(e)}`);
    } finally {
      setBusy(false);
    }
  }
  async function confirmReport() {
    if (!reportDraft) return;
    await act(async () => {
      const task = await runtime.services.pipeline.createTask({ ...reportDraft, confirmed: true });
      setReportDraft(null);
      setNotice(
        `报告任务「${str(task, "title", "已创建")}」已创建。可在报告审核队列查看产物与审批。`,
      );
    });
  }
  async function runReport(task: Row) {
    setBusy(true);
    setError("");
    setReportOutput("");
    try {
      const run = await runtime.services.pipeline.runTask(str(task, "id"));
      runtime.services.pipeline.releaseRunIntent(str(task, "id"));
      if (run.output_id != null) {
        const output = await runtime.services.pipeline.getOutput(run.output_id);
        setReportOutput(str(output, "markdown", "报告产物为空"));
      } else setNotice(`报告运行状态为 ${str(run, "status", "queued")}，请在报告任务中查看详情。`);
      await load();
    } catch (e) {
      setError(`报告运行失败：${err(e)}`);
    } finally {
      setBusy(false);
    }
  }

  const headings: Record<Section, string> = {
    projects: "项目与协作",
    calendar: "日程提醒",
    library: "知识文档",
    assistant: "AI 办公助手",
  };
  return (
    <main className="workspace-tools" aria-labelledby="workspace-title">
      <header className="hx-title">
        <div>
          <h1 id="workspace-title">{headings[section]}</h1>
          <p>
            {section === "assistant"
              ? "AI 输出需要人工核对，不会自动提交或代审。"
              : section === "calendar"
                ? "未完成的提醒会同步至待办中心，时间为提醒到期时间。"
                : section === "projects"
                  ? "跟进项目进度和个人任务。"
                  : "检索当前组织内有权查看的文档。"}
          </p>
        </div>
        <button type="button" onClick={() => void load()}>
          刷新
        </button>
      </header>
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      {linked && (section === "projects" || section === "calendar") && !loading && <>
        {!error && !rows.some(row => String(row.id) === linked) && <p role="alert">该记录不存在或当前不可见。</p>}
        <a href={section === "projects" ? "/projects" : "/calendar"}>查看全部记录</a>
      </>}
      {org === null ? (
        <section className="hx-card">
          <p>当前没有可用组织身份。</p>
        </section>
      ) : null}
      {section === "projects" && (
        <>
          <section className="hx-card">
            <div className="hx-title">
              <h2>项目</h2>
              {!projectError && !loading && <span>{projects.length} 个可见项目</span>}
            </div>
            <div className="workspace-grid">
              {projects.map((p) => {
                const progress = (p.progress as Row | undefined) ?? {};
                return (
                  <article className="workspace-item" key={str(p, "id")}>
                    <strong>{str(p, "name")}</strong>
                    <p>{str(p, "description", "暂无描述")}</p>
                    <small>
                      已关联任务进度：{str(progress, "completed_tasks", "0")}/
                      {str(progress, "total_tasks", "0")} 已完成
                    </small>
                  </article>
                );
              })}
            </div>
            <form
              className="hx-form workspace-form"
              onSubmit={(e) => {
                e.preventDefault();
                void createProject();
              }}
            >
              <label>
                项目名称
                <input
                  aria-label="项目名称"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
              <button type="submit" className="hx-primary" disabled={busy || !name.trim()}>
                创建项目
              </button>
            </form>
          </section>
          <section className="hx-card">
            <h2>任务与进度</h2>
            {handovers.items.map(({ id, project_id, title, workflow }) => (
              <details
                key={id}
                className="workspace-item"
                open={
                  String(id) === new URLSearchParams(window.location.search).get("task") ||
                  !!workflow.node_task_id
                }
              >
                <summary>
                  {title} ·{" "}
                  {workflow.status === "completed"
                    ? "已验收"
                    : workflow.nodes[workflow.cursor]?.name}
                </summary>
                <FlowTimeline flow={workflow} />
                <TaskControls
                  flow={workflow}
                  key={workflow.node_task_id}
                  reload={load}
                  execute={(action, comment) =>
                    runtime.services.office.handover(project_id, id, workflow, action, comment)
                  }
                />
              </details>
            ))}
            <div className="workspace-grid">
              {rows
                .filter(
                  (r) =>
                    ("assigneeMembershipId" in r || "assignee_membership_id" in r) &&
                    !handovers.items.some((h) => h.id === Number(r.id)),
                )
                .map((r) => (
                  <article className="workspace-item" key={str(r, "id")} tabIndex={-1}
                    id={str(r,"id") === linked ? "workspace-target" : undefined}>
                    {str(r,"description") && <p>{str(r,"description")}</p>}
                    {str(r,"due_at") && <small>截止 {reminderTime(str(r,"due_at"))}</small>}
                    <strong>{str(r, "title")}</strong>
                    <span className="hx-tag">{taskLabels[str(r, "status", "pending")] ?? "未知状态"}</span>
                    <button
                      disabled={busy || handoverError || !["pending","in_progress"].includes(str(r,"status")) || !user.permissions.includes("work_items:write")}
                      onClick={() =>
                        void act(() =>
                          runtime.services.workItems.updateWorkItemStatus(Number(r.id), {
                            status: "completed",
                          }),
                        )
                      }
                    >
                      完成 {str(r, "title")}
                    </button>
                    <button disabled={busy || str(r,"status") === "cancelled" || !user.permissions.includes("reminders:write")} onClick={() => void createTaskFollowup(r)}>
                      创建站内督办提醒
                    </button>
                  </article>
                ))}
            </div>
            <form
              className="hx-form workspace-form"
              onSubmit={(e) => {
                e.preventDefault();
                void createTask();
              }}
            >
              <label>
                任务名称
                <input value={title} onChange={(e) => setTitle(e.target.value)} />
              </label>
              <label>
                项目
                <select value={projectId} onChange={(e) => setProjectId(e.target.value)}>
                  <option value="">未关联</option>
                  {projects
                    .filter(
                      (p) =>
                        p.owner_user_id === user.id || user.permissions.includes("projects:manage"),
                    )
                    .map((p) => (
                      <option key={str(p, "id")} value={str(p, "id")}>
                        {str(p, "name")}
                      </option>
                    ))}
                </select>
              </label>
              {projectId && handovers.fixed ? (
                <p>交付、接收与验收人由流程模板指定</p>
              ) : (
                <label>
                  负责人
                  <select value={assignee} onChange={(e) => setAssignee(e.target.value)}>
                    {members
                      .filter((m) => str(m, "member_type") === "internal")
                      .map((m) => (
                        <option key={str(m, "membership_id")} value={str(m, "membership_id")}>
                          {str(m, "display_name", str(m, "username"))}
                        </option>
                      ))}
                  </select>
                </label>
              )}
              <label>
                截止时间
                <input
                  type="datetime-local"
                  value={taskDue}
                  onChange={(e) => setTaskDue(e.target.value)}
                />
              </label>
              <button type="submit" className="hx-primary" disabled={busy || !title.trim() || handoverError || (!handovers.fixed && !members.length)}>
                {projectId && handovers.fixed ? "发起项目交接" : "创建并指派"}
              </button>
            </form>
          </section>
        </>
      )}
      {section === "calendar" && (
        <section className="hx-card">
          <h2>提醒与日程</h2>
          <div className="workspace-grid">
            {rows.map((r) => (
              <article className="workspace-item" key={str(r, "id")} tabIndex={-1}
                id={str(r,"id") === linked ? "workspace-target" : undefined}>
                {str(r,"description") && <p>{str(r,"description")}</p>}
                <strong>{str(r, "title")}</strong>
                <small>{reminderTime(str(r, "due_date"))}</small>
                <button
                  disabled={busy || str(r, "status") === "completed" || !user.permissions.includes("reminders:write")}
                  onClick={() =>
                    void act(() => runtime.services.reminders.completeReminder(Number(r.id)))
                  }
                >
                  {str(r, "status") === "completed" ? "已完成" : "完成提醒"}
                </button>
              </article>
            ))}
          </div>
          <Pager offset={offset} total={total} change={setOffset} />
          <form
            className="hx-form workspace-form"
            onSubmit={(e) => {
              e.preventDefault();
              void createReminder();
            }}
          >
            <label>
              提醒事项
              <input value={title} onChange={(e) => setTitle(e.target.value)} />
            </label>
            <label>
              提醒时间
              <input type="datetime-local" value={body} onChange={(e) => setBody(e.target.value)} />
            </label>
            <button type="submit" className="hx-primary" disabled={busy || !title.trim() || !body}>
              创建提醒
            </button>
          </form>
        </section>
      )}
      {section === "library" && (
        <section className="hx-card">
          <h2>知识文档检索</h2>
          <a href="/knowledge">管理文档与知识集合</a>
          <label className="workspace-search">
            检索制度或文档
            <input
              value={body}
              disabled={busy}
              onChange={(e) => {
                setBody(e.target.value);
                setAnswer(null);
                setError("");
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter") void searchKnowledge();
              }}
            />
          </label>
          <button
            className="hx-primary"
            disabled={busy || !body.trim()}
            onClick={() => void searchKnowledge()}
          >
            检索并获取引用
          </button>
          {busy && <p role="status">正在检索…</p>}
          {answer?.length === 0 && <p role="status">{error ? "已加载文档中没有匹配项" : "未找到匹配的文档，请更换关键词"}</p>}
          {answer?.map((r, i) => (
            <article className="workspace-item" key={i}>
              <strong>{str(r, "title", "检索结果")}</strong>
              <p>{str(r, "content", str(r, "snippet"))}</p>
              <small>
                来源：{str(r, "source", "知识库文档")} · 定位：{str(r, "source_locator", "未提供")}
              </small>
            </article>
          ))}
          <h2>可见文档</h2>
          {rows.length ? (
            rows.map((r) => (
              <details key={str(r, "id")} className="workspace-item">
                <summary>{str(r, "title")}</summary>
                <p>{str(r, "content", "请进入文档管理查看详情")}</p>
              </details>
            ))
          ) : (
            !loading && !error && <p>暂无可见文档</p>
          )}
          <Pager offset={offset} total={total} change={setOffset} />
        </section>
      )}
      {section === "assistant" && (
        <>
          <section className="hx-card">
            <h2>制度问答</h2>
            <label>
              问题
              <textarea value={policyQuery} onChange={(e) => setPolicyQuery(e.target.value)} />
            </label>
            <button disabled={busy || !policyQuery.trim()} onClick={() => void askPolicy()}>
              AI 回答并显示制度来源
            </button>
            <p>提交后，问题和本次授权检索到的制度片段会发送至已配置的模型；请勿输入敏感信息。</p>
            {policyAnswer && (
              <article className="workspace-item">
                <strong>AI 回答</strong>
                <p>{policyAnswer}</p>
              </article>
            )}
            {answer?.map((r, i) => (
              <article className="workspace-item" key={i}>
                <strong>{str(r, "title", "制度依据")}</strong>
                <p>{str(r, "content", str(r, "snippet"))}</p>
                <small>
                  引用：{str(r, "source", "知识库")} · {str(r, "source_locator", "未提供")}
                </small>
              </article>
            ))}
          </section>
          <section className="hx-card">
            <h2>请假申请事由草稿</h2>
            <p>润色时会将事由发送至配置的模型，请先移除敏感信息。</p>
            {originalReason && (
              <button
                disabled={busy}
                onClick={() => {
                  setLeaveReason(originalReason);
                  setOriginalReason("");
                }}
              >
                恢复润色前原文
              </button>
            )}
            <label>
              请假事由
              <textarea
                disabled={busy}
                value={leaveReason}
                onChange={(e) => setLeaveReason(e.target.value)}
              />
            </label>
            <div className="hx-actions">
              <button disabled={busy || !leaveReason.trim()} onClick={() => void polishReason()}>
                AI 润色事由
              </button>
              <button
                disabled={busy || !leaveReason.trim()}
                onClick={() => void generateLeaveDraft()}
              >
                保存事由草稿
              </button>
              <a className="hx-primary" href="/office?new=leave&draft=ai">
                手工填写申请
              </a>
            </div>
            <p>
              润色会将事由发送至已配置的模型；请勿输入敏感信息。原文会保留，失败时可手工继续；保存后不会自动提交。
            </p>
          </section>
          <section className="hx-card">
            <h2>报告生成与审核</h2>
            <p>报告目标将发给已配置的模型，确认草稿后才会创建任务。</p>
            <a href="/pipeline">报告任务与历史产物</a>
            <small>此处显示最近 10 个报告任务，完整列表请进入报告任务与历史产物。</small>
            <label>
              报告目标
              <textarea value={reportPrompt} onChange={(e) => setReportPrompt(e.target.value)} />
            </label>
            <button
              disabled={busy || !reportPrompt.trim()}
              onClick={() => void generateReportDraft()}
            >
              生成报告任务草稿
            </button>
            {reportDraft && (
              <article className="workspace-item">
                <strong>{str(reportDraft, "title", "报告草稿")}</strong>
                <p>{str(reportDraft, "prompt")}</p>
                <button disabled={busy} onClick={() => void confirmReport()}>
                  确认创建报告任务
                </button>
              </article>
            )}
            {rows
              .filter((r) => "id" in r && !("run_id" in r) && "prompt" in r)
              .map((task) => (
                <article className="workspace-item" key={`task-${str(task, "id")}`}>
                  <strong>{str(task, "title", "报告任务")}</strong>
                  <p>状态：{str(task, "status")}</p>
                  <button
                    disabled={busy || str(task, "status") !== "ready"}
                    onClick={() => void runReport(task)}
                  >
                    运行并生成报告
                  </button>
                </article>
              ))}
            {rows
              .filter((r) => "run_id" in r)
              .map((d) => (
                <article className="workspace-item" key={`decision-${str(d, "id")}`}>
                  <strong>{str(d, "title", "报告审核")}</strong>
                  <p>{str(d, "summary")}</p>
                  {d.workflow ? (
                    <>
                      <FlowTimeline flow={d.workflow as Workflow} />
                      {(d.workflow as Workflow).node_task_id&&<a href={`/pipeline?review=${d.id}`}>核对本次报告全文</a>}
                      <TaskControls
                        flow={d.workflow as Workflow}
                        includeReview
                        reload={load}
                        execute={(action, comment) =>
                          runtime.services.pipeline.executeReportWorkflow(str(d, "id"), {
                            action: action === "approve" ? "approve" : "reject",
                            comment,
                            node_task_id: (d.workflow as Workflow).node_task_id!,
                          })
                        }
                      />
                    </>
                  ) : (
                    <>
                      <button
                        disabled={busy || str(d, "status") !== "pending"}
                        onClick={() =>
                          void act(() => runtime.services.pipeline.approveDecision(str(d, "id")))
                        }
                      >
                        批准并记录审核
                      </button>
                      {str(d, "status") === "pending" && (
                        <>
                          <label>
                            退回原因
                            <input
                              value={changes[str(d, "id")] ?? ""}
                              onChange={(e) =>
                                setChanges({ ...changes, [str(d, "id")]: e.target.value })
                              }
                            />
                          </label>
                          <button
                            disabled={busy || !changes[str(d, "id")]?.trim()}
                            onClick={() =>
                              void act(() =>
                                runtime.services.pipeline.requestChanges(str(d, "id"), {
                                  reason: changes[str(d, "id")].trim(),
                                }),
                              )
                            }
                          >
                            退回修改
                          </button>
                        </>
                      )}
                    </>
                  )}
                </article>
              ))}
            {reportOutput && (
              <article className="workspace-item">
                <strong>报告预览</strong>
                <pre>{reportOutput}</pre>
              </article>
            )}
            <p>创建报告任务需人工确认；运行和审核均通过 Pipeline 后端接口并受组织权限控制。</p>
          </section>
        </>
      )}
    </main>
  );
}
