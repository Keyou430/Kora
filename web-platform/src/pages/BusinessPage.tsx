import { useRequestSubmission } from "./flowPreview";
import { useCallback, useLayoutEffect, useState, type FormEvent } from "react";
import type { Fields, OfficeRequest, OfficeService } from "../api/services/officeService";
import { cents, money, templates, ticketStates, type BusinessKind } from "./businessTypes";
import { useCommand, useOfficeQuery, states } from "./officeHooks";
import { Feedback } from "./officeUi";
import { FlowMonitor } from "./FlowMonitor";
import { BusinessCenter } from "./BusinessCenter";
import { CaseRegister } from "./CaseRegister";
import { FinanceLedger } from "./FinanceLedger";

type Props = { service: OfficeService; admin?: boolean; canReassign?: boolean };
const text = (data: FormData, key: string) => String(data.get(key) ?? "").trim();

function Options({
  service,
  kind,
  fields,
  onReady,
}: {
  service: OfficeService;
  kind: "asset" | "expense" | "onboard" | "transfer" | "vacancy" | "candidate";
  fields: Fields;
  onReady: (ready: boolean) => void;
}) {
  const { value, error, reload } = useOfficeQuery(
    useCallback(async () => {
      if (kind === "candidate") return (await service.vacancies()).items;
      if (kind === "onboard" || kind === "transfer" || kind === "vacancy")
        return (await service.personnelPositions()).items;
      if (kind === "asset")
        return (await service.assets()).items
          .filter((a) => a.available)
          .map((a) => ({ id: a.id, label: a.name }));
      return (await service.ledger()).items.map((a) => ({ id: a.category, label: a.category }));
    }, [service, kind]),
    false,
  );
  // 下拉框可操作的同一帧同步按钮状态，避免快速选择后第一次提交被忽略。
  useLayoutEffect(() => {
    onReady(Boolean(value?.length));
  }, [onReady, value]);
  if (!value) return <Feedback error={error} reload={reload} />;
  const [field, label] = {
    candidate: ["vacancy_id", "招聘岗位"],
    vacancy: ["position_id", "招聘部门与岗位"],
    asset: ["asset_id", "借用资产"],
    expense: ["category", "费用科目"],
    onboard: ["position_id", "目标部门与岗位"],
    transfer: ["position_id", "目标部门与岗位"],
  }[kind];
  if (!value.length) return <p role="status">没有可选的{label}，请联系管理员配置后重试。</p>;
  return (
    <label>
      {label}
      <select required name={field} defaultValue={fields[field] ?? ""}>
        <option value="">请选择</option>
        {value.map((item) => (
          <option key={item.id} value={item.id}>
            {item.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export function BusinessForm({
  service,
  kind,
  original,
}: Props & { kind: BusinessKind; original?: OfficeRequest }) {
  const persistRequest = useRequestSubmission(service);
  const [draft, setDraft] = useState(original?.status === "draft" ? original : undefined);
  const [stale, setStale] = useState(false);
  const needsOptions = kind === "asset" || kind === "expense" || kind === "onboard" ||
    kind === "transfer" || kind === "vacancy" || kind === "candidate";
  const [optionsReady, setOptionsReady] = useState(false);
  const unavailable = needsOptions && !optionsReady;
  const cmd = useCommand();
  const query = new URLSearchParams(location.search);
  const fields: Fields = { ...original?.fields };
  if (kind === "training" && !original && query.has("plan")) {
    fields.plan_id = Number(query.get("plan"));
    fields.title = query.get("title") ?? "";
    fields.date = query.get("date") ?? "";
  }
  if (kind === "onboard" && !original && query.has("candidate")) {
    fields.candidate_id = Number(query.get("candidate"));
    if (query.has("position")) fields.position_id = Number(query.get("position"));
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (unavailable || stale || cmd.pending) return;
    const form = new FormData(e.currentTarget);
    const send = (e.nativeEvent as SubmitEvent).submitter?.getAttribute("value") !== "save";
    const input: Fields = {};
    for (const [key, value] of form.entries())
      if (key !== "reason") input[key] = String(value).trim();
    if (kind === "expense") input.amount_cents = cents(String(input.amount_cents)) ?? 0;
    for (const key of ["asset_id", "position_id", "slots", "quantity", "vacancy_id"]) {
      if (key in input) input[key] = Number(input[key]);
    }
    if (kind === "training" && fields.plan_id) input.plan_id = fields.plan_id;
    if (kind === "onboard" && fields.candidate_id) input.candidate_id = fields.candidate_id;
    const reason = text(form, "reason");
    void cmd.run(
      async () => {
        const id = await persistRequest(send, [reason, input], async () => {
          const row = draft
            ? await service.editBusiness(draft, reason, input)
            : await service.createBusiness(kind, reason, input, original?.id);
          setDraft(row);
          return row;
        });
        if (id !== null) window.location.assign("/office?requestId=" + id);
      },
      () => setStale(true),
    );
  }
  function field(name: string, label: string, type = "text") {
    return (
      <label>
        {label}
        <input required readOnly={!!fields.plan_id} name={name} type={type} maxLength={200}
          {...(type === "number" ? { min: 1, max: name === "quantity" ? 1000000 : 10000, step: 1 } : {})}
          onChange={type === "number" ? (event) => {
            const input = event.currentTarget;
            input.setCustomValidity("");
            if (!input.validity.valid) input.setCustomValidity(label + "须为 1 至 " + input.max + " 的整数");
          } : undefined}
          defaultValue={fields[name] ?? ""} />
      </label>
    );
  }
  return (
    <form className="hx-card hx-form" onSubmit={submit}>
      <div className="hx-title">
        <h2>{templates[kind]}</h2>
        <a href="/office">返回办事大厅</a>
      </div>
      {kind === "vacancy" && field("slots", "招聘人数", "number")}
      {kind === "candidate" && field("profile", "应聘简介")}
      {kind === "onboard" && fields.candidate_id && <p>关联录用记录 #{fields.candidate_id}，请选择原录用岗位；系统会核验岗位和本人身份。</p>}
      {(kind === "training" || kind === "care") && <>
        {field("title", kind === "training" ? "课程名称" : "活动名称")}
        {field("date", "活动日期", "date")}
      </>}
      {kind === "purchase" && <>
        {field("item", "采购物品")}
        {field("quantity", "采购数量", "number")}
        {field("unit", "计量单位")}
      </>}
      {kind === "supervision" && <>
        {field("title", "督办事项")}
        {field("deadline", "截止日期", "date")}
        <p>审批后按管理员发布的模板分派，执行人反馈后进入验收。</p>
      </>}
      {kind === "regularize" && field("summary", "试用期总结")}
      {kind === "offboard" && <>
        {field("handover", "离职交接说明")}
        <p>管理员登记后将停用本人在当前组织的成员身份。</p>
      </>}
      {kind === "certificate" && field("document", "证明名称")}
      {kind === "general" && field("category", "申请类别")}
      {kind === "seal" && (
        <>
          {field("document", "文件名称")}
          {field("purpose", "用印用途")}
        </>
      )}
      {kind === "repair" && field("description", "故障描述")}
      {kind === "attendance" && (
        <>
          {field("date", "补签日期", "date")}
          <label>
            打卡类型
            <select name="action" defaultValue={fields.action ?? "in"}>
              <option value="in">上班</option>
              <option value="out">下班</option>
            </select>
          </label>
          {field("clock_time", "打卡时间", "time")}
        </>
      )}
      {needsOptions && (
        <Options kind={kind} fields={fields} service={service} onReady={setOptionsReady} />
      )}
      {kind === "expense" && (
        <>
          <label>
            报销金额（元）
            <input
              name="amount_cents"
              required
              type="number"
              step="0.01"
              min="0.01"
              max="21474836.47"
              defaultValue={fields.amount_cents ? Number(fields.amount_cents) / 100 : ""}
              onChange={(e) =>
                e.target.setCustomValidity(
                  cents(e.target.value) ? "" : "请输入最多两位小数的正金额",
                )
              }
            />
          </label>
          {field("purpose", "费用用途")}
        </>
      )}
      <label>
        申请事由
        <textarea name="reason" required maxLength={500} defaultValue={original?.reason} />
      </label>
      {cmd.error && <p role="alert">{cmd.error}</p>}
      {draft && <a href={"/office?requestId=" + draft.id}>查看已保存草稿</a>}
      <div className="hx-actions">
        <button type="submit" value="save" disabled={cmd.pending || stale || unavailable}>
          保存草稿
        </button>
        <button type="submit" className="hx-primary" value="send" disabled={cmd.pending || stale || unavailable}>
          提交申请
        </button>
      </div>
    </form>
  );
}

const tabs = {
  monitor: "流程监控", center: "全部单据", recruit: "招聘管理", training: "培训管理", care: "关怀活动", purchase: "采购入库",
  attendance: "我的考勤", asset: "资产借还", repair: "报修工单", expense: "费用预算",
  finance: "报销明细", supervision: "督办跟踪", personnel: "人事变动",
};
type Tab = keyof typeof tabs;
export function BusinessPage({ service, admin, canReassign }: Props) {
  const selected = new URLSearchParams(location.search).get("tab") ?? "";
  const tab: Tab = Object.hasOwn(tabs, selected) && (admin || selected !== "monitor") ? (selected as Tab) : "attendance";
  const register = tab === "center" || tab === "recruit" || tab === "training" || tab === "care" || tab === "purchase";
  const createKind = tab === "finance" ? "expense" : tab;
  let content;
  if (tab === "monitor") content = <FlowMonitor service={service} />;
  else if (register) content = <BusinessCenter key={tab} group={tab} service={service} admin={admin} />;
  else if (tab === "finance") content = <FinanceLedger service={service} />;
  else if (tab === "supervision" || tab === "personnel")
    content = <CaseRegister service={service} group={tab} key={tab} />;
  else content = <Records tab={tab} service={service} admin={canReassign} />;
  return (
    <section className="hx-card">
      <div className="hx-title">
        <h2>业务台账</h2>
        {!register && createKind !== "monitor" && createKind !== "personnel" && createKind !== "recruit" && createKind !== "center" && <a className="hx-primary" href={"/office?new=" + createKind}>
          ＋ {templates[createKind]}
        </a>}
      </div>
      <div className="hx-tabs hx-register-tabs" role="navigation" aria-label="台账分类">
        {Object.entries(tabs).filter(([id]) => admin || id !== "monitor").map(([id, label]) => (
          <a key={id} href={"/services?tab=" + id} aria-current={tab === id ? "page" : undefined}>
            {label}
          </a>
        ))}
      </div>
      {content}
    </section>
  );
}

function Records({ service, admin, tab }: Props & { tab: Tab }) {
  const { value, error, reload } = useOfficeQuery(
    useCallback(async () => {
      if (tab === "attendance") return { clock: (await service.attendance()).items };
      if (tab === "asset") return { assets: (await service.assets()).items };
      if (tab === "expense") return { ledger: (await service.ledger()).items };
      const tickets = (await service.tickets()).items;
      const people =
        admin && tickets.some((t) => t.allowed_actions.includes("dispatch"))
          ? (await service.assignees()).items
          : [];
      return { tickets, people };
    }, [admin, service, tab]),
  );
  const cmd = useCommand();
  const [notice, show] = useState("");
  function act(path: string, data: Record<string, unknown>, ok: string) {
    show("");
    void cmd.run(async () => {
      await service.business(path, data);
      show(ok);
      reload();
    });
  }
  if (!value) return <Feedback error={error} reload={reload} />;
  const disabled = cmd.pending;
  return (
    <>
      {cmd.error && <p role="alert">{cmd.error}</p>}
      {notice && <p role="status">{notice}</p>}
      {value.clock && (
        <>
          <div className="hx-actions">
            <button
              disabled={disabled}
              onClick={() => act("attendance/clock", { action: "in" }, "上班打卡成功")}
            >
              上班打卡
            </button>
            <button
              disabled={disabled}
              onClick={() => act("attendance/clock", { action: "out" }, "下班打卡成功")}
            >
              下班打卡
            </button>
            <small>北京时间 · 最近记录</small>
          </div>
          {!value.clock.length && <p>暂无打卡记录</p>}
          {value.clock.map((r) => (
            <div className="hx-row" key={r.id}>
              <b>
                {r.date}　{r.clock_time}
              </b>
              <span>{r.action === "in" ? "上班" : "下班"}</span>
              <small>{r.source === "clock" ? "打卡" : "补签"}</small>
            </div>
          ))}
        </>
      )}
      {value.assets && (
        <>
          {admin && (
            <form
              className="hx-actions"
              onSubmit={(e) => {
                e.preventDefault();
                act("assets", { name: text(new FormData(e.currentTarget), "name") }, "资产已登记");
              }}
            >
              <input
                required
                maxLength={120}
                name="name"
                aria-label="资产名称"
                placeholder="资产名称与编号"
              />
              <button type="submit" disabled={disabled}>登记资产</button>
            </form>
          )}
          {!value.assets.length && <p>暂无已登记资产</p>}
          {value.assets.map((a) => (
            <div className="hx-row" key={a.id}>
              <b>
                #{a.id}　{a.name}
              </b>
              <small>{a.available ? "可借用" : a.can_return ? "本人借用中" : "已占用"}</small>
              {a.can_return && (
                <button
                  disabled={disabled}
                  onClick={() => act("assets/return", { request_id: a.request_id }, "资产已归还")}
                >
                  归还资产
                </button>
              )}
            </div>
          ))}
        </>
      )}
      {value.ledger && (
        <>
          {admin ? (
            <>
              <p>累计预算按费用科目管理。修改的是总额度，含已使用和在审金额。</p>
              <form
                className="hx-actions"
                onSubmit={(e) => {
                  e.preventDefault();
                  const f = new FormData(e.currentTarget);
                  const budget = cents(text(f, "amount"));
                  if (!budget) {
                    show("请输入大于零且最多两位小数的金额");
                    return;
                  }
                  act(
                    "budgets",
                    { category: text(f, "category"), budget_cents: budget },
                    "预算已更新",
                  );
                }}
              >
                <input
                  name="category"
                  required
                  maxLength={80}
                  aria-label="预算科目"
                  placeholder="费用科目"
                />
                <input
                  type="number"
                  min="0.01"
                  max="21474836.47"
                  step="0.01"
                  required
                  name="amount"
                  aria-label="预算总额"
                  placeholder="预算总额（元）"
                />
                <button type="submit" disabled={disabled}>设置预算</button>
              </form>
            </>
          ) : (
            <p>可申请报销的费用科目</p>
          )}
          {!value.ledger.length && <p>尚未设置费用预算</p>}
          {value.ledger.map((b) => (
            <div className="hx-row" key={b.category}>
              <b>{b.category}</b>
              {admin && (
                <>
                  <small>
                    总额 {money(b.budget_cents)}　预占 {money(b.reserved_cents)}　已用{" "}
                    {money(b.spent_cents)}
                  </small>
                  <strong>可用 {money(b.available_cents)}</strong>
                </>
              )}
            </div>
          ))}
        </>
      )}
      {value.tickets && !value.tickets.length && <p>暂无报修工单</p>}
      {value.tickets?.map((t) => (
        <article className="hx-step" key={t.id}>
          <b>
            #{t.id}　{t.fields.description}
          </b>
          　<span className="hx-tag">{ticketStates[t.fields.work_status] ?? states[t.status]}</span>
          {t.fields.resolution && <p>处理结果　{t.fields.resolution}</p>}
          {t.fields.rating && (
            <p>
              评价　{t.fields.rating} 星　{t.fields.rating_comment}
            </p>
          )}
          {t.templated && <a href={"/office?requestId="+t.id}>查看办理进度</a>}
          {t.allowed_actions.map((action) => (
            <form
              className="hx-actions"
              key={action}
              onSubmit={(e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                const body =
                  action === "dispatch"
                    ? { assignee_id: Number(f.get("member")) }
                    : action === "complete"
                      ? { resolution: text(f, "resolution") }
                      : { rating: Number(f.get("rating")), comment: text(f, "comment") };
                act("repair/" + t.id + "/" + action, body, "工单已更新");
              }}
            >
              {action === "dispatch" && (
                <select required name="member" aria-label="维修人员" defaultValue="">
                  <option value="">选择维修人员</option>
                  {value.people?.map((p) => (
                    <option key={p.membership_id} value={p.membership_id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              )}
              {action === "complete" && (
                <input
                  required
                  name="resolution"
                  aria-label="处理结果"
                  placeholder="填写处理结果"
                  maxLength={500}
                />
              )}
              {action === "rating" && (
                <>
                  <select name="rating" aria-label="评分">
                    {[5, 4, 3, 2, 1].map((n) => (
                      <option key={n} value={n}>
                        {n} 星
                      </option>
                    ))}
                  </select>
                  <input name="comment" aria-label="评价" placeholder="补充评价" maxLength={500} />
                </>
              )}
              <button type="submit" disabled={disabled}>
                {action === "dispatch" ? "派工" : action === "complete" ? "完成维修" : "提交评价"}
              </button>
            </form>
          ))}
        </article>
      ))}
    </>
  );
}
