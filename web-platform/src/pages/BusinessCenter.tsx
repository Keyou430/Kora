import { useCallback, useState } from "react";
import type { CenterFilters, CenterRow, OfficeService } from "../api/services/officeService";
import { templates, titleOf } from "./businessTypes";
import { dateLabel, useCommand, useOfficeQuery } from "./officeHooks";
import { Feedback, Pager } from "./officeUi";

const stages: Record<string, string> = {
  draft: "草稿", processing: "审批中", executing: "办理中", completed: "已办结", rejected: "已驳回",
};
const groups = {
  center: Object.keys(templates), recruit: ["vacancy", "candidate"], training: ["training"],
  care: ["care"], purchase: ["purchase"],
};
export type CenterTab = keyof typeof groups;

export function CenterRows({ rows }: Readonly<{ rows: CenterRow[] }>) {
  if (!rows.length) return <p>当前条件下没有可见单据。</p>;
  return rows.map((row) => (
    <article className="hx-step" key={row.id}>
      <div className="hx-title">
        <strong>{titleOf(row.kind)}</strong>
        <span className="hx-tag">{stages[row.stage]}</span>
      </div>
      <div className="hx-title">
        <span>{row.number}</span>
        <small>{row.submitted_at ? dateLabel(row.submitted_at) : "尚未提交"}</small>
      </div>
      {row.related_id && <small>关联申请 #{row.related_id}</small>}
      {row.can_view && <a href={"/office?requestId=" + row.id}>查看详情</a>}
    </article>
  ));
}

function Inventory({ service }: Readonly<{ service: OfficeService }>) {
  const { value, error, reload } = useOfficeQuery(useCallback(() => service.inventory(), [service]));
  if (!value) return <Feedback error={error} reload={reload} />;
  return <section>
    <h3>累计验收入库</h3>
    {!value.items.length && <p>暂无已验收采购单。</p>}
    {value.items.map((row) => <div className="hx-title" key={JSON.stringify([row.item, row.unit])}>
      <span>{row.item}</span><strong>{row.quantity} {row.unit}</strong>
    </div>)}
  </section>;
}

type Props = Readonly<{ service: OfficeService; group: CenterTab; admin?: boolean }>;
export function BusinessCenter({ service, group, admin }: Props) {
  const kinds = groups[group];
  const [filters, setFilters] = useState<CenterFilters>({ kind: group === "center" ? "" : kinds[0] });
  const [number, setNumber] = useState("");
  const [offset, setOffset] = useState(0);
  const cmd = useCommand();
  const { value, error, reload } = useOfficeQuery(
    useCallback(() => service.center({ ...filters, offset }), [service, filters, offset]),
  );
  function update(change: CenterFilters) {
    setOffset(0);
    setFilters({ ...filters, ...change });
  }
  async function download() {
    const blob = await service.exportCenter(filters);
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "业务单据.csv";
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
  return <div className="hx-stack">
    {group !== "center" && <div className="hx-actions">
      {kinds.map((kind) => <a className="hx-primary" key={kind} href={"/office?new=" + kind}>
        ＋ {titleOf(kind)}
      </a>)}
    </div>}
    <form className="hx-actions" onSubmit={(event) => { event.preventDefault(); update({ number: number.trim() }); }}>
      {kinds.length > 1 && <select aria-label="业务类型" value={filters.kind}
        onChange={(event) => update({ kind: event.target.value })}>
        {group === "center" && <option value="">全部业务</option>}
        {kinds.map((kind) => <option key={kind} value={kind}>{titleOf(kind)}</option>)}
      </select>}
      <select aria-label="办理进度" value={filters.stage ?? ""}
        onChange={(event) => update({ stage: event.target.value })}>
        <option value="">全部进度</option>
        {Object.entries(stages).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
      </select>
      <input aria-label="业务编号" placeholder="搜索业务编号" maxLength={32}
        value={number} onChange={(event) => setNumber(event.target.value)} />
      <button type="submit">查询</button>
      <button type="button" disabled={cmd.pending || !value?.total} onClick={() => void cmd.run(download)}>导出 CSV</button>
    </form>
    {cmd.error && <p role="alert">{cmd.error}</p>}
    {value ? <>
      <small>当前可见 {value.total} 条</small>
      <CenterRows rows={value.items} />
      <Pager offset={offset} total={value.total} change={setOffset} />
    </> : <Feedback error={error} reload={reload} />}
    {group === "purchase" && admin && <Inventory service={service} />}
  </div>;
}
