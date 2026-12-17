import { useCallback, useState } from "react";
import type { MonitoredTask, OfficeService } from "../api/services/officeService";
import { dateLabel, useCommand, useOfficeQuery } from "./officeHooks";
import { Feedback, Pager } from "./officeUi";
import { titleOf } from "./businessTypes";

function Delegate({ task, service, reload }: Readonly<{
  task: MonitoredTask; service: OfficeService; reload: () => void;
}>) {
  const cmd = useCommand();
  const [reason, setReason] = useState("");
  async function transfer() {
    await service.delegate(task, reason.trim());
    reload();
  }
  return <details>
    <summary>委托给模板代理人 #{task.deputy_id}</summary>
    <div className="hx-actions">
      <input aria-label="委托原因" placeholder="请填写委托原因" value={reason} maxLength={300}
        onChange={(e) => setReason(e.target.value)} />
      <button onClick={() => void cmd.run(transfer)} disabled={!reason.trim() || cmd.pending}>确认委托</button>
    </div>
    {cmd.error && <p role="alert">{cmd.error}</p>}
  </details>;
}

export function FlowMonitor({ service }: Readonly<{ service: OfficeService }>) {
  const [late, setLate] = useState(false);
  const [offset, setOffset] = useState(0);
  const { value, error, reload } = useOfficeQuery(useCallback(() => service.monitor(late, offset), [service, late, offset]));
  const external: Record<string, string> = { project: "项目交接", report: "报告复核" };
  return <section className="hx-stack">
    <div className="hx-title">
      <h3>活动节点 · {value?.total ?? "—"}</h3>
      <label><input type="checkbox" checked={late} onChange={(e) => {
        setLate(e.target.checked);
        setOffset(0);
      }} />只看超时</label>
      <button onClick={reload}>刷新流程</button>
    </div>
    {value ? <>
      {!value.total && <p>当前范围没有活动节点。</p>}
      {value.items.map((t) => <article key={t.id} className="hx-step">
        <div className="hx-title">
          <strong>{external[t.kind] ?? titleOf(t.kind)} · {t.name}</strong>
          <span>{t.number ?? "#" + t.request_id}</span>
          <span className="hx-tag">{t.late ? "已超时" : "办理中"}</span>
        </div>
        <p>办理人　{t.assignee}　截止　{dateLabel(t.due_at)}</p>
        {t.can_delegate && <Delegate service={service} task={t} reload={reload} />}
      </article>)}
      <Pager offset={offset} total={value.total} change={setOffset} />
    </> : <Feedback error={error} reload={reload} />}
  </section>;
}
