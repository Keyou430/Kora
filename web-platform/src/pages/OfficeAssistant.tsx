import { useState } from "react";
import type { OfficeProposal, OfficeRequest, OfficeService } from "../api/services/officeService";
import { CenterRows } from "./BusinessCenter";
import { displayField, labels, titleOf } from "./businessTypes";
import { useCommand } from "./officeHooks";

const examples = ["我的待办", "查询进度 HX", "帮我申请通用事项 办公用品 领用打印纸", "申请报销 交通 52.50元 客户拜访"];
const leaveLabels: Record<string, string> = { annual: "年假", sick: "病假", personal: "事假", compensatory: "调休" };

function Preview({ result }: Readonly<{ result: OfficeProposal }>) {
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
  const [text, setText] = useState("");
  const [result, setResult] = useState<OfficeProposal>();
  const [submitted, setSubmitted] = useState<OfficeRequest>();
  const command = useCommand();
  function edit(value: string) {
    setText(value);
    setResult(undefined);
    setSubmitted(undefined);
  }
  async function query() {
    setResult(undefined);
    setSubmitted(undefined);
    setResult(await service.propose(text.trim()));
  }
  async function submit() {
    if (result?.intent !== "apply") return;
    setSubmitted(await service.confirmProposal(result.preview_id));
    setResult(undefined);
  }
  return <section className="hx-card hx-form">
    <h2>智能办理</h2>
    <p>查待办和进度，或预览请假、通用事项、报销申请。指令在本地解析。</p>
    <div className="hx-actions">
      {examples.map((example) => <button key={example} disabled={command.pending}
        onClick={() => edit(example)}>{example}</button>)}
    </div>
    <label><span>办理指令</span>
      <textarea value={text} maxLength={500} disabled={command.pending}
        onChange={(e) => edit(e.target.value)} placeholder="申请年假 2027-05-06 2027-05-07 探亲" />
    </label>
    <button disabled={!text.trim() || command.pending} onClick={() => void command.run(query)}>查询或预览</button>
    {command.error && <p role="alert">{command.error}</p>}
    {result && <Preview result={result} />}
    {result?.intent === "apply" && <div className="hx-actions">
      <button disabled={command.pending} onClick={() => edit("")}>取消</button>
      <button className="hx-primary" disabled={command.pending} onClick={() => void command.run(submit)}>确认提交申请</button>
    </div>}
    {submitted && <output>已提交　<a href={"/office?requestId=" + submitted.id}>{submitted.number}</a></output>}
  </section>;
}
