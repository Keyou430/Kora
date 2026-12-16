import { useCallback, useState, type FormEvent } from "react";
import type { OfficeService, StockBatch } from "../api/services/officeService";
import { dateLabel, formText, useCommand, useOfficeQuery } from "./officeHooks";
import { Feedback } from "./officeUi";

const labels: Record<string, string> = {
  receive: "采购入库", issue: "领用出库", return: "供应商退货", count: "盘点校正", threshold: "设置预警线",
};

function Batch({ service, row, reload }: Readonly<{ service: OfficeService; row: StockBatch; reload: () => void }>) {
  const history = useOfficeQuery(useCallback(() => service.stockHistory(row.request_id), [service, row.request_id]));
  const [action, setAction] = useState("issue");
  const cmd = useCommand();
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void cmd.run(async () => {
      await service.moveStock({ request_id: row.request_id, action, expected: row.available,
        reason: formText(form, "reason"), quantity: Number(form.get("quantity")) });
      reload();
    });
  }
  return <div className="hx-step">
    <form className="hx-form" onSubmit={submit}>
      <label>库存操作<select value={action} onChange={(e) => setAction(e.target.value)}>
        {["issue", "return", "count", "threshold"].map((a) => <option key={a} value={a}>{labels[a]}</option>)}
      </select></label>
      <label>{action === "count" ? "实盘总量" : labels[action] + "数量"}
        <input name="quantity" type="number" min={["issue", "return"].includes(action) ? 1 : 0} max={1000000} required />
      </label>
      <label>操作说明<input name="reason" maxLength={300} required /></label>
      {cmd.error && <p role="alert">{cmd.error}</p>}
      <button type="submit" className="hx-primary" disabled={cmd.pending}>确认{labels[action]}</button>
    </form>
    <h4>批次流水</h4>
    {history.value ? history.value.items.map((event) => <p key={event.id}>
      {dateLabel(event.at)}　{labels[event.action]}　{event.delta > 0 && "+"}{event.delta}　结余 {event.balance}
      {event.action === "threshold" && "　预警线 " + event.threshold}　{event.reason}
    </p>) : <Feedback error={history.error} reload={history.reload} />}
  </div>;
}

export function StockLedger({ service }: Readonly<{ service: OfficeService }>) {
  const { value, error, reload } = useOfficeQuery(useCallback(() => service.stock(), [service]), false);
  const [id, setId] = useState<number>();
  if (!value) return <Feedback error={error} reload={reload} />;
  return <section className="hx-stack">
    <div className="hx-title"><h3>批次可用库存 · {value.items.filter((b) => b.low).length} 项预警</h3>
      <button onClick={reload}>刷新库存</button>
    </div>
    {value.items.map((b) => <article key={b.request_id}>
      <div className="hx-title">
        <strong>{b.item}　{b.available} {b.unit}</strong>
        <small>{b.order}　已退 {b.returned}　预警线 {b.threshold}</small>
        {b.low && <span className="hx-tag">库存不足</span>}
        <button aria-expanded={id === b.request_id} onClick={() => setId(id === b.request_id ? undefined : b.request_id)}>
          {id === b.request_id ? "收起" : "操作与流水"}
        </button>
      </div>
      {id === b.request_id && <Batch row={b} service={service} reload={reload} />}
    </article>)}
  </section>;
}
