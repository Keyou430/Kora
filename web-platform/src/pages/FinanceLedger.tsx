import { useCallback, useState } from "react";
import type { OfficeService } from "../api/services/officeService";
import { money } from "./businessTypes";
import { dateLabel, states, useOfficeQuery } from "./officeHooks";
import { Feedback } from "./officeUi";

const decisionLabels: Record<string, string> = {
  ...states, pending: "待办理", claimed: "已领取", reassigned: "已改派", returned: "已退回",
};
type Props = Readonly<{ service: OfficeService }>;
export function FinanceLedger({ service }: Props) {
  const [offset, setOffset] = useState(0);
  const { value, error, reload } = useOfficeQuery(
    useCallback(() => service.financeLedger(offset, 30), [service, offset]),
    true,
    useCallback((page: Awaited<ReturnType<OfficeService["financeLedger"]>>) => {
      if (page.offset && !page.items.length)
        setOffset(Math.max(0, Math.floor((page.total - 1) / 30) * 30));
    }, []),
  );
  if (!value) return <Feedback error={error} reload={reload} />;
  if (value.offset && !value.items.length) return <p role="status">正在返回有记录的页面…</p>;
  const page = value;
  return (
    <section aria-label="报销明细台账">
      <div className="hx-title"><h2>报销明细台账</h2><a href="/services?tab=expense">查看费用预算</a></div>
      {error && <p role="alert">更新失败，以下为上次加载的报销记录。<button onClick={reload}>重试</button></p>}
      <p>累计预占 {money(page.summary.reserved_cents)}　累计已核准 {money(page.summary.spent_cents)}</p>
      {page.summary.budget_cents !== null && <p>
        预算 {money(page.summary.budget_cents)}　可用 {money(page.summary.available_cents ?? 0)}
        {page.summary.reconciled === false && <strong role="alert">　预算台账与报销明细不一致
          （预占差额 {money(page.summary.reserved_variance_cents ?? 0)}，已用差额 {money(page.summary.spent_variance_cents ?? 0)}）</strong>}
        {page.summary.reconciled && <strong>　账目核对一致</strong>}
      </p>}
      {!page.items.length && <p>暂无报销记录</p>}
      {page.items.map((item) => <article className="hx-step" key={item.request_id}>
        <div className="hx-title"><b>#{item.request_id}　{item.category}</b><strong>{money(item.amount_cents)}</strong></div>
        <p>{item.number}　{item.applicant_name}　{states[item.status] ?? item.status}</p>
        {item.purpose && <p>用途：{item.purpose}</p>}
        <p>创建：{dateLabel(item.created_at)}{item.submitted_at ? `　提交：${dateLabel(item.submitted_at)}` : "　草稿"}
          {item.completed_at ? `　完成：${dateLabel(item.completed_at)}` : ""}</p>
        {item.can_view && <a href={`/office?requestId=${item.request_id}`}>查看审批详情</a>}
        {!!item.approval_steps.length && <ol>{item.approval_steps.map((step) => <li key={step.id}>
          第{step.step_order}步　{step.reviewer_name}　{decisionLabels[step.status] ?? step.status}
          {step.comment ? `：${step.comment}` : ""}{step.decided_at ? `　${dateLabel(step.decided_at)}` : ""}
        </li>)}</ol>}
      </article>)}
      <div className="hx-actions"><button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 30))}>上一页</button>
        <span>{page.total ? offset + 1 : 0}–{Math.min(offset + page.items.length, page.total)} / {page.total}</span>
        <button disabled={offset + page.items.length >= page.total} onClick={() => setOffset(offset + 30)}>下一页</button></div>
    </section>
  );
}
