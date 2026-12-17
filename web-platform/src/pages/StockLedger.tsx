import { useCallback, useState, type FormEvent } from "react";
import type { OfficeService, StockBatch } from "../api/services/officeService";
import type { BatchLocationStock, StockLocation, StockTransfer, Supplier } from "../api/services/officeSupplyService";
import { dateLabel, formText, useCommand, useOfficeQuery } from "./officeHooks";
import { Feedback } from "./officeUi";

function SupplySetup({ service, locations, reloadLocations, transfers, suppliers, reloadSuppliers }: Readonly<{
  service: OfficeService; locations: StockLocation[]; reloadLocations: () => void;
  transfers: StockTransfer[]; suppliers: Supplier[]; reloadSuppliers: () => void;
}>) {
  const cmd = useCommand();
  function submit(event: FormEvent<HTMLFormElement>, kind: "supplier" | "location") {
    event.preventDefault();
    const target = event.currentTarget;
    const form = new FormData(target);
    void cmd.run(async () => {
      if (kind === "supplier") {
        await service.supply.addSupplier({ name: formText(form, "name"), contact_name: formText(form, "contact_name"),
          phone: formText(form, "phone"), email: formText(form, "email"), address: formText(form, "address") });
        reloadSuppliers();
      } else {
        await service.supply.addLocation({ code: formText(form, "code"), name: formText(form, "name"),
          unit_id: Number(form.get("unit_id")) || null });
        reloadLocations();
      }
      target.reset();
    });
  }
  return <details className="hx-step">
    <summary>供应商与库位管理</summary>
    <div className="hx-columns">
      <form className="hx-form" onSubmit={(e) => submit(e, "supplier")}>
        <h4>登记供应商</h4>
        <label>供应商名称<input name="name" required maxLength={120} /></label>
        <label>联系人<input name="contact_name" maxLength={80} /></label>
        <label>联系电话<input name="phone" maxLength={40} /></label>
        <label>联系邮箱<input name="email" type="email" maxLength={254} /></label>
        <label>地址<input name="address" maxLength={300} /></label>
        <button type="submit" disabled={cmd.pending}>保存供应商</button>
      </form>
      <form className="hx-form" onSubmit={(e) => submit(e, "location")}>
        <h4>新增组织库位</h4>
        <label>库位编码<input name="code" required maxLength={40} /></label>
        <label>库位名称<input name="name" required maxLength={120} /></label>
        <label>关联部门编号（可选）<input name="unit_id" type="number" min={1} /></label>
        <button type="submit" disabled={cmd.pending}>保存库位</button>
      </form>
    </div>
    {cmd.error && <p role="alert">{cmd.error}</p>}
    <h4>供应商目录</h4>
    {suppliers.map((row) => <p key={row.id}>{row.name}{row.contact_name && ` · ${row.contact_name}`} {row.phone}</p>)}
    <h4>当前组织库位</h4>
    {locations.map((row) => <p key={row.id}>{row.code} · {row.name}</p>)}
    <h4>最近库存调拨</h4>
    {transfers.map((row) => <p key={row.id}>批次 #{row.request_id} · {row.item} · {row.quantity} {row.unit} · {row.source_location_id} → {row.target_location_id} · {row.reason}</p>)}
    {!transfers.length && <p>暂无调拨记录</p>}
  </details>;
}

function TransferForm({ service, row, reloadTransfers, locations }: Readonly<{
  service: OfficeService; row: StockBatch; reloadTransfers: () => void; locations: StockLocation[];
}>) {
  const cmd = useCommand();
  const stock = useOfficeQuery(useCallback(() => service.supply.batchLocations(row.request_id),
    [service, row.request_id]), false);
  const [source, setSource] = useState<number>();
  const [target, setTarget] = useState<number>();
  const unassigned = source ? stock.value?.unassigned_available ?? 0 : 0;
  const available = stock.value?.initialized
    ? stock.value.items.find((location: BatchLocationStock) => location.location_id === source)?.available ?? 0
    : unassigned;
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const target = event.currentTarget;
    const form = new FormData(target);
    void cmd.run(async () => {
      await service.supply.transfer({ request_id: row.request_id,
        source_location_id: Number(form.get("source_location_id")),
        target_location_id: Number(form.get("target_location_id")),
        quantity: Number(form.get("quantity")), reason: formText(form, "reason") });
      target.reset();
      setSource(undefined);
      setTarget(undefined);
      stock.reload();
      reloadTransfers();
    });
  }
  return <form className="hx-form" onSubmit={submit}>
    <p>{stock.value?.needs_return
      ? "当前批次总库存低于其它库位账面数，只能调回至首次调出库位： " + (locations.find((l) => l.id === stock.value?.return_to_location_id)?.name ?? "首次调出库位")
      : `批次总可用 ${row.available}；当前调出库位可用 ${available}。首次调拨时会将所选库位设为原库位。`}</p>
    <label>调出库位<select name="source_location_id" required value={source ?? ""} onChange={(e) => setSource(Number(e.target.value) || undefined)}>
      <option value="">请选择</option>{locations.map((l) => {
        const quantity = !stock.value?.initialized ? stock.value?.unassigned_available ?? 0
          : stock.value?.items.find((entry) => entry.location_id === l.id)?.available ?? 0;
        const hint = !stock.value?.initialized ? "首次选定原库位" : `可用 ${quantity}`;
        const remoteOnly = stock.value?.needs_return && l.id === stock.value.return_to_location_id;
        return <option key={l.id} value={l.id} disabled={quantity < 1 || remoteOnly}>{l.name}（{hint}）</option>;
      })}</select></label>
    <label>调入库位<select name="target_location_id" required value={target ?? (stock.value?.needs_return ? stock.value.return_to_location_id ?? "" : "")} onChange={(e) => setTarget(Number(e.target.value) || undefined)}>
      {!stock.value?.needs_return && <option value="">请选择</option>}{locations.filter((l) => !stock.value?.needs_return || l.id === stock.value.return_to_location_id).map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</select></label>
    <label>调拨数量<input name="quantity" type="number" min={1} max={available} required /></label>
    <label>调拨说明<input name="reason" required maxLength={300} /></label>
    {cmd.error && <p role="alert">{cmd.error}</p>}
    <button type="submit" disabled={cmd.pending || locations.length < 2 || available < 1 || source === target}>确认调拨</button>
    {locations.length < 2 && <small>请先登记至少两个当前组织库位。</small>}
    {stock.error && <p role="alert">{stock.error}。请先将其它库位的库存调回首次调出库位。</p>}
  </form>;
}

function SupplierLink({ service, row, reload, suppliers }: Readonly<{ suppliers: Supplier[]; service: OfficeService; row: StockBatch; reload: () => void }>) {
  const cmd = useCommand();
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const supplierId = Number(new FormData(event.currentTarget).get("supplier_id"));
    void cmd.run(async () => {
      await service.supply.linkPurchaseSupplier(row.request_id, supplierId);
      reload();
    });
  }
  return <form className="hx-actions hx-supplier-link" onSubmit={submit}>
    <strong>关联供应商：{row.supplier ?? "未关联"}</strong>
    <select name="supplier_id" aria-label="选择供应商" required defaultValue=""><option value="">选择供应商</option>
      {suppliers.map((supplier) => <option key={supplier.id} value={supplier.id}>{supplier.name}</option>)}</select>
    <button type="submit" disabled={cmd.pending || !suppliers.length}>保存关联</button>
    {cmd.error && <p role="alert">{cmd.error}</p>}
  </form>;
}

const labels: Record<string, string> = {
  receive: "采购入库", issue: "领用出库", return: "供应商退货", count: "盘点校正", threshold: "设置预警线",
};

function Batch({ service, row, reload, reloadTransfers, locations, suppliers }: Readonly<{ suppliers: Supplier[]; service: OfficeService; row: StockBatch; reload: () => void; reloadTransfers: () => void; locations: StockLocation[] }>) {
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
    <h4>同组织库位调拨</h4>
    <SupplierLink suppliers={suppliers} service={service} row={row} reload={reload} />
    <TransferForm service={service} row={row} reloadTransfers={reloadTransfers} locations={locations} />
  </div>;
}

export function StockLedger({ service }: Readonly<{ service: OfficeService }>) {
  const { value, error, reload } = useOfficeQuery(useCallback(() => service.stock(), [service]), false);
  const locations = useOfficeQuery(useCallback(() => service.supply.locations(), [service]), false);
  const suppliers = useOfficeQuery(useCallback(() => service.supply.suppliers(), [service]), false);
  const transfers = useOfficeQuery(useCallback(() => service.supply.transfers(), [service]), false);
  const [id, setId] = useState<number>();
  if (!value) return <Feedback error={error} reload={reload} />;
  return <section className="hx-stack">
    {suppliers.error && <Feedback error={suppliers.error} reload={suppliers.reload} />}
    <SupplySetup suppliers={suppliers.value?.items ?? []} reloadSuppliers={suppliers.reload} service={service} locations={locations.value?.items ?? []} reloadLocations={locations.reload}
      transfers={transfers.value?.items ?? []} />
    {locations.error && <Feedback error={locations.error} reload={locations.reload} />}
    {transfers.error && <Feedback error={transfers.error} reload={transfers.reload} />}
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
      {id === b.request_id && <Batch suppliers={suppliers.value?.items ?? []} row={b} service={service} reload={reload} reloadTransfers={transfers.reload} locations={locations.value?.items ?? []} />}
    </article>)}
  </section>;
}
