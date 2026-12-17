import { useState } from "react";
import type { OfficeProposal, OfficeRequest, OfficeService } from "../api/services/officeService";
import { CenterRows } from "./BusinessCenter";
import { cents, displayField, labels, titleOf, stages } from "./businessTypes";
import { useCommand } from "./officeHooks";

const examples = ["我的办公简报", "申请报销", "申请年假", "我的待办", "查询进度 HX", "帮我申请通用事项 办公用品 领用打印纸", "申请报销 交通 52.50元 客户拜访"];
const leaveLabels: Record<string, string> = { annual: "年假", sick: "病假", personal: "事假", compensatory: "调休" };

function Preview({ result, edit, pending }: Readonly<{ result: OfficeProposal; edit: (value: string) => void; pending: boolean }>) {
  if (result.intent === "briefing") return <section className="hx-stack">
    <h3>我的待办 · {result.inbox.total}</h3>
    {result.inbox.items.map((item) => <a href={item.href} key={item.source_type + item.source_id}>{item.title}</a>)}
    <h3>已提交的可见单据</h3>
    <p>{result.stages.map((s) => stages[s.key] + " " + s.count + " 单").join("　") || "暂无单据"}</p>
    <h3>可报名的培训</h3>
    {result.plans.map((plan) => <div key={plan.id} className="hx-title">
      <span>{plan.title} · {plan.date} · 剩余 {plan.available} 人</span>
      <button disabled={pending} aria-label={"报名" + plan.title}
        onClick={() => edit("报名培训 " + plan.id + " 参加业务学习")}>填写报名指令</button>
    </div>)}
    {!result.plans.length && <p>暂无可报名计划</p>}
  </section>;
  if (result.intent === "clarify") return <output>已填写　{result.summary}。请补充{result.field}。</output>;
  if (result.intent === "progress") return <CenterRows rows={result.items} />;
  if (result.intent === "inbox") return <>
    <h3>待办共 {result.total} 项</h3>
    {result.items.map((row) =>
      <p key={row.source_type + row.source_id}><a href={row.href}>{row.title}</a></p>)}
    <a href="/inbox">打开待办中心</a>
  </>;
  const { form, nodes } = result;
  return <section className="hx-step">
    <strong>{titleOf(form.kind)} · 请核对申请</strong>
    {form.leave_type && <p>{leaveLabels[form.leave_type]}　{form.start_date} 至 {form.end_date}</p>}
    {Object.entries(form.fields ?? {}).map(([key, value]) =>
      <p key={key}>{labels[key]}　{displayField(key, value)}</p>)}
    <p>事由　{form.reason}</p>
    <p>流程　{nodes.join(" → ")}</p>
    <small>预览有效期 10 分钟。确认提交后进入审批。</small>
  </section>;
}

export function OfficeAssistant({ service }: Readonly<{ service: OfficeService }>) {
  const [verification, setVerification] = useState("");
  const [text, setText] = useState("");
  const [result, setResult] = useState<OfficeProposal>();
  const [submitted, setSubmitted] = useState<OfficeRequest>();
  const command = useCommand();
  function edit(value: string) {
    setVerification("");
    setText(value);
    setResult(undefined);
    setSubmitted(undefined);
  }
  const context = result?.intent === "clarify" ? result.context_id : undefined;
  async function query() {
    setSubmitted(undefined);
    const next = await service.propose(text.trim(), context);
    setResult(next);
    if (next.intent === "clarify") setText("");
  }
  const expense = result?.intent === "apply" && result.form.kind === "expense";
  const verified = expense ? cents(verification) : undefined;
  async function submit() {
    if (result?.intent !== "apply") return;
    setSubmitted(await (expense
      ? service.confirmProposal(result.preview_id, verified ?? undefined)
      : service.confirmProposal(result.preview_id)));
    setResult(undefined);
  }
  return <section className="hx-card hx-form hx-assistant">
    <h2>智能办理</h2>
    <p>查看简报和待办，或预览请假、报销、培训报名和通用申请。确认后才会提交。</p>
    <div className="hx-actions">
      {examples.map((example) => <button key={example} disabled={command.pending}
        onClick={() => edit(example)}>{example}</button>)}
    </div>
    <label><span>办理指令</span>
      <textarea value={text} maxLength={500} disabled={command.pending}
        onChange={(e) => context ? setText(e.target.value) : edit(e.target.value)} placeholder="申请年假 2027-05-06 2027-05-07 探亲" />
    </label>
    <button disabled={!text.trim() || command.pending} onClick={() => void command.run(query)}>{context ? "补充信息" : "查询或预览"}</button>
    {context && <button disabled={command.pending} onClick={() => edit("")}>重新开始</button>}
    {command.error && <p role="alert">{command.error}</p>}
    {result && <Preview result={result} edit={edit} pending={command.pending} />}
    {expense && <label>再次输入金额（元）<input inputMode="decimal" value={verification} autoComplete="off"
      onChange={(e) => setVerification(e.target.value)} /></label>}
    {result?.intent === "apply" && <div className="hx-actions">
      <button disabled={command.pending} onClick={() => edit("")}>取消</button>
      <button className="hx-primary" disabled={command.pending || (expense && verified !== result.form.fields?.amount_cents)} onClick={() => void command.run(submit)}>确认提交申请</button>
    </div>}
    {submitted && <output>已提交　<a href={"/office?requestId=" + submitted.id}>{submitted.number}</a></output>}
  </section>;
}
