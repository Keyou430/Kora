import { useCallback } from "react";
import type { OfficeService } from "../api/services/officeService";
import { money, titleOf } from "./businessTypes";
import { useOfficeQuery } from "./officeHooks";
import { Feedback } from "./officeUi";

const scopeLabels: Record<string, string> = { ORGANIZATION: "本组织", DEPARTMENT: "本部门", SELF: "本人" };

export function OperationsMetrics({ service }: Readonly<{ service: OfficeService }>) {
  const { value, error, reload } = useOfficeQuery(useCallback(() => service.metrics(), [service]));
  if (!value) return <Feedback error={error} reload={reload} />;
  const { budget, average_hours: hours } = value;
  const scope = scopeLabels[value.scope] ?? "当前可见范围";
  return <section className="hx-card hx-operations">
    <div className="hx-title">
      <h2>运营分析 · {scope}</h2>
      <a href="/services?tab=center">查看可见单据</a>
    </div>
    <p>{scope}已提交单据 · 单位为条，办结时长包含审批后的执行环节。</p>
    <div className="hx-numbers">
      <div><small>办理中</small><strong>{value.active}</strong></div>
      <div><small>节点超时</small><strong className={value.overdue ? "hx-overdue" : undefined}>{value.overdue}</strong></div>
      <div><small>已办结</small><strong>{value.completed}</strong></div>
      <div><small>平均办结时长</small><strong>{hours == null ? "暂无数据" : hours.toFixed(1) + " 小时"}</strong></div>
    </div>
    {budget && <div className="hx-budget">
      <h3>预算执行</h3>
      <dl>
        <div><dt>总额</dt><dd>{money(budget.total_cents)}</dd></div>
        <div><dt>预占</dt><dd>{money(budget.reserved_cents)}</dd></div>
        <div><dt>已用</dt><dd>{money(budget.spent_cents)}</dd></div>
      </dl>
      {budget.total_cents > 0 && <meter aria-label="预算使用进度" min={0} max={budget.total_cents} value={budget.spent_cents} />}
    </div>}
    {!!value.total && <div className="hx-columns">
      {!!value.kinds.length && <section><h3>业务办结数 / 提交数</h3>
        {value.kinds.map((group) => <div key={group.kind} className="hx-bar">
          <span>{titleOf(group.kind)}</span>
          <meter aria-label={titleOf(group.kind)} min={0} max={group.total} value={group.completed} />
          <b>{group.completed} / {group.total}</b>
        </div>)}
      </section>}
      {!!value.departments.length && <section><h3>部门在办数 / 提交数</h3>
        {value.departments.map((group) => <div key={group.name} className="hx-bar">
          <span>{group.name}</span>
          <meter aria-label={group.name} min={0} max={group.total} value={group.active} />
          <b>{group.active} / {group.total}</b>
        </div>)}
      </section>}
    </div>}
    {!value.total && <p>暂无已提交单据。</p>}
  </section>;
}
