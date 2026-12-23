import { FlowProgress } from "./FlowProgress";
import { useRequestSubmission } from "./flowPreview";
import { lazy, Suspense, useCallback, useState } from "react";
import type { OfficeRequest, OfficeService, Leave } from "../api/services/officeService";
import { dateLabel, states, useCommand, useOfficeQuery } from "./officeHooks";
import { Feedback, Pager } from "./officeUi";
import { errorStatus } from "./pageUtils";
import { BusinessForm } from "./BusinessPage";
import { TemplateList } from "./ApplicationPicker";
import { isBusiness, labels, displayField, titleOf, saveCsv } from "./businessTypes";

const InterviewSchedule = lazy(async () => ({ default: (await import("./PeopleRecords")).InterviewSchedule }));

type Props = { service: OfficeService; requestId?: number; draftKey?:string };
const registerTabs: Record<string, string> = {
  onboard: "personnel", regularize: "personnel", transfer: "personnel", offboard: "personnel",
  expense: "finance", vacancy: "recruit", candidate: "recruit",
};
const categories: Record<string, string> = {
  annual: "年假",
  personal: "事假",
  sick: "病假",
  compensatory: "调休",
};
function Form({ service, original, initialReason }: { service: OfficeService; original?: OfficeRequest; initialReason?:string }) {
  const persistRequest = useRequestSubmission(service);
  const [draft, save] = useState(original?.status === "draft" ? original : undefined);
  const [form, set] = useState<Leave>({
    leave_type: original?.leave_type ?? "annual",
    start_date: original?.start_date ?? "",
    end_date: original?.end_date ?? "",
    reason: original?.reason ?? initialReason ?? "",
  });
  const [stale, setStale] = useState(false);
  const cmd = useCommand();
  const datesReady = !!form.start_date && form.end_date >= form.start_date;
  function persist(send: boolean) {
    if (stale || cmd.pending || !datesReady || (send && !form.reason.trim())) return;
    void cmd.run(
      async () => {
        // 草稿和提交分两次落库，提交失败后继续编辑同一张草稿。
        const id = await persistRequest(send, form, async () => {
          const row = draft
            ? await service.edit(draft, form)
            : await service.create(form, original?.id);
          save(row);
          return row;
        });
        if (id !== null) window.location.assign("/office?requestId=" + id);
      },
      () => setStale(true),
    );
  }
  return (
    <form
      className="hx-card hx-form"
      onSubmit={(e) => {
        e.preventDefault();
        persist(true);
      }}
    >
      <div className="hx-title"><h2>请假申请</h2><a href="/office">返回办事大厅</a></div>
      {initialReason&&<p>来自智能助手的草稿，请核对事由和日期后再提交。</p>}
      <label>
        假期类型
        <select
          value={form.leave_type}
          onChange={(e) => set({ ...form, leave_type: e.target.value })}
        >
          {Object.entries(categories).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </label>
      <div className="hx-date-pair">
        <label>
          开始日期
          <input
            type="date"
            required
            value={form.start_date}
            onChange={(e) => set({ ...form, start_date: e.target.value })}
          />
        </label>
        <label>
          结束日期
          <input
            type="date"
            required
            min={form.start_date}
            value={form.end_date}
            onChange={(e) => set({ ...form, end_date: e.target.value })}
          />
        </label>
      </div>
      <label>
        申请事由
        <textarea
          required
          maxLength={500}
          value={form.reason}
          onChange={(e) => set({ ...form, reason: e.target.value })}
        />
      </label>
      {form.start_date && form.end_date && form.end_date < form.start_date
        ? <p role="alert">结束日期不能早于开始日期，请重新选择。</p>
        : <p>按自然日申请，办理流程由当前公司的配置确定。</p>}
      {cmd.error && <p role="alert">{cmd.error}</p>}
      {draft && <a href={"/office?requestId=" + draft.id}>查看已保存草稿</a>}
      <div className="hx-actions">
        <button
          type="button"
          disabled={stale || cmd.pending || !datesReady}
          onClick={() => persist(false)}
        >
          保存草稿
        </button>
        <button type="submit" className="hx-primary" disabled={stale || cmd.pending || !datesReady || !form.reason.trim()}>
          提交申请
        </button>
      </div>
    </form>
  );
}

const decisionMessages: Record<string, string> = {
  approve: "已提交通过意见", reject: "已驳回", back: "已退回",
};

export function RequestDetail({ service, requestId, onDecided }: Readonly<{ service: OfficeService; requestId: number; onDecided?: (message: string) => void }>) {
  const {
    value: r,
    error,
    reload,
  } = useOfficeQuery(useCallback(() => service.detail(requestId), [service, requestId]));
  const [downloaded, setDownloaded] = useState(false);
  const [revoked, setRevoked] = useState(false);
  const [urgeNotice, setUrgeNotice] = useState("");
  const [comment, note] = useState(""),
    [again, resubmit] = useState(false);
  const cmd = useCommand();
  if (revoked) return <p role="alert">当前身份没有操作权限，请关闭详情并重新核对待办。</p>;
  if (!r) return <Feedback error={error} reload={reload} />;
  if (r.status === "draft" || again) return isBusiness(r.kind)
    ? <BusinessForm service={service} original={r} kind={r.kind}/>
    : <Form service={service} original={r} />;
  const registerTab = registerTabs[r.kind] ?? r.kind;
  const interview = r.kind === "candidate" && r.current_step_id === r.steps[0]?.id;
  const can = r.allowed_actions.includes("approve");
  function decide(action: string) {
    if (!r) return;
    void cmd.run(async () => {
      try {
        await service.decide(r, action, comment);
      } catch (failure) {
        // 详情可能来自旧授权，服务端撤权后立即停办，不能依赖下一次轮询。
        if (errorStatus(failure) === 403) setRevoked(true);
        throw failure;
      }
      note("");
      if (onDecided) onDecided(decisionMessages[action]);
      else reload();
    }, reload);
  }
  return (
    <section className="hx-card hx-form hx-request">
      <div className="hx-title">
        <h2>{r.applicant_name}的{titleOf(r.kind)}</h2>
        <span className="hx-tag" data-status={r.status}>{states[r.status]}</span>
      </div>
      <small className="hx-request-meta">
        {r.number}　{dateLabel(r.submitted_at ?? r.created_at)}
      </small>
      {r.previous_id && <a href={"/office?requestId=" + r.previous_id}>原申请 #{r.previous_id}</a>}
      {isBusiness(r.kind) || r.kind === "data_export" ? <div className="hx-fields">
        {Object.entries(r.fields??{}).filter(([key])=>labels[key]).map(([key,value])=><div key={key}><small>{labels[key]}</small><b>{displayField(key,value)}</b></div>)}
        {["repair","asset","finance","attendance","personnel","supervision","training","recruit","purchase","care"].includes(registerTab)&&<a href={"/services?tab="+registerTab}>查看业务台账 ›</a>}
      </div> : <b>{categories[r.leave_type??""]}　{r.start_date} 至 {r.end_date}</b>}
      {r.reason && <div className="hx-reason"><small>申请事由</small><p>{r.reason}</p></div>}
      {r.allowed_actions.includes("download") && <div>
        <button type="button" disabled={cmd.pending || downloaded} onClick={() => void cmd.run(async () => {
          saveCsv(await service.downloadExport(r.id), "业务明细.csv");
          setDownloaded(true);
        })}>{downloaded ? "已下载" : "下载业务明细"}</button>
        <small>　批准后 24 小时内限下载一次</small>
      </div>}
      {interview && can && <Suspense fallback={null}><InterviewSchedule row={r} service={service} reload={reload} /></Suspense>}
      {r.allowed_actions.includes("onboard") && (
        <a className="hx-primary" href={`/office?new=onboard&candidate=${r.id}&position=${r.fields.position_id}`}>办理入职登记</a>
      )}
      {r.allowed_actions.includes("urge") && (
        <div className="hx-actions">
          <button disabled={cmd.pending} onClick={() => void cmd.run(async () => {
            const { notified } = await service.urge(r);
            setUrgeNotice(notified ? `已提醒 ${notified} 名办理人` : "今日没有可重复催办的任务");
          }, reload)}>催办反馈</button>
          {urgeNotice && <output>{urgeNotice}</output>}
        </div>
      )}
      {r.workflow?<FlowProgress row={r} service={service} reload={reload}/>:<h3>审批记录</h3>}
      {!r.workflow&&r.steps.map((s) => (
        <div className="hx-step hx-review-step" key={s.id} data-status={s.status}>
          <b>
            {s.step_order}　{s.reviewer_name} · {states[s.status]}
          </b>{" "}
          <small>{dateLabel(s.decided_at)}</small>
          <p>{s.comment}</p>
        </div>
      ))}
      {cmd.error && <p role="alert">{cmd.error}</p>}
      {(can || !!comment) && (
        <label>
          {interview ? "面试评价（必填）" : "审批意见"}
          <textarea
            readOnly={!can}
            value={comment}
            maxLength={500}
            onChange={(e) => note(e.target.value)}
            placeholder="驳回时请填写原因"
          />
        </label>
      )}
      {can && (
        <div className="hx-actions">
          {r.allowed_actions.includes("back") && (
            <button type="button" disabled={cmd.pending || !comment.trim()} onClick={() => decide("back")}>
              退回模板指定节点
            </button>
          )}
          <button className="hx-reject" disabled={cmd.pending || !comment.trim()} onClick={() => decide("reject")}>
            驳回
          </button>
          <button className="hx-primary" disabled={cmd.pending || (interview && !comment.trim())} onClick={() => decide("approve")}>
            通过
          </button>
        </div>
      )}
      {r.allowed_actions.includes("resubmit") && (
        <button onClick={() => resubmit(true)}>修改后重提</button>
      )}
    </section>
  );
}
function History({ service }: { service: OfficeService }) {
  const initial = new URLSearchParams(location.search).get("scope");
  const [scope, setScope] = useState(initial === "handled" || initial === "new" ? initial : "mine");
  return (
    <section className="hx-card">
      <div className="hx-title">
        <h2>办事大厅</h2>
        <a href="/services">业务台账 ›</a>
      </div>
      <fieldset className="hx-switch" aria-label="办事视图">
        {Object.entries({ new: "发起申请", mine: "我发起的", handled: "已办理" }).map(([key, title]) =>
          <button key={key} aria-pressed={scope === key} onClick={() => {
            setScope(key);
            history.replaceState(history.state, "", "/office?scope=" + key);
          }}>{title}</button>
        )}
      </fieldset>
      {scope === "new" ? <TemplateList/> : <RequestHistory key={scope} service={service} scope={scope}/>}
    </section>
  );
}

function RequestHistory({ service, scope }: Readonly<{ service: OfficeService; scope: string }>) {
  const [offset, setOffset] = useState(0);
  const { value, error, reload } = useOfficeQuery(
    useCallback(() => service.requests(scope, offset), [service, scope, offset]),
  );
  if (!value) return <Feedback error={error} reload={reload} />;
  return (
    <>
      {!value.items.length && <p>暂无申请</p>}
      {value.items.map((r) => (
        <div key={r.id} className="hx-row">
          <a href={"/office?requestId=" + r.id}>
            {r.applicant_name} · {isBusiness(r.kind) ? titleOf(r.kind) : categories[r.leave_type ?? ""]}
            {!isBusiness(r.kind) && <span className="hx-period">{r.start_date} 至 {r.end_date}</span>}
          </a>
          <small>{r.number}</small>
          <span className="hx-tag" data-status={r.status}>{states[r.status]}</span>
        </div>
      ))}
      <Pager offset={offset} total={value.total} change={setOffset} />
    </>
  );
}
export function OfficePage({ service, requestId, draftKey }: Props) {
  if (requestId) return <RequestDetail key={requestId} service={service} requestId={requestId} />;
  const query=new URLSearchParams(window.location.search);
  const kind=query.get("new")??"";
  if(isBusiness(kind))return <BusinessForm kind={kind} service={service}/>;
  if (kind === "leave")
    return <Form service={service} initialReason={draftKey&&query.get("draft")==="ai"?sessionStorage.getItem(draftKey)?.slice(0,500):undefined} />;
  return <History service={service} />;
}
