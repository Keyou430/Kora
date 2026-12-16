import { lazy, Suspense, useCallback, useState } from "react";
import type { CenterFilters, CenterRow, OfficeService } from "../api/services/officeService";
import { templates, titleOf } from "./businessTypes";
import { dateLabel, useCommand, useOfficeQuery } from "./officeHooks";
import { Feedback, Pager } from "./officeUi";

const Learning = lazy(async () => ({ default: (await import("./PeopleRecords")).Learning }));
const PeopleRecords = lazy(async () => ({ default: (await import("./PeopleRecords")).PeopleRecords }));
const StockLedger = lazy(async () => ({ default: (await import("./StockLedger")).StockLedger }));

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
      {row.can_view && <div className="hx-actions">
        <a href={"/office?requestId=" + row.id}>查看详情</a>
        <a href={"/services?tab=center&linked=" + row.id}>关联单据</a>
      </div>}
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

function saveCsv(blob: Blob, filename: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function Report({ service, filters }: Readonly<{ service: OfficeService; filters: CenterFilters }>) {
  const [group, setGroup] = useState("kind");
  const [since, setSince] = useState("");
  const [until, setUntil] = useState("");
  const cmd = useCommand();
  const query = useCallback(() => ({ ...filters, group, since: since || undefined, until: until || undefined }),
    [filters, group, since, until]);
  const { value, error, reload } = useOfficeQuery(useCallback(() => service.report(query()), [service, query]));
  return <section className="hx-step">
    <h3>已提交单据统计</h3>
    <p>沿用当前列表筛选条件，按北京时间统计。</p>
    <div className="hx-actions">
      <select aria-label="报表分组" value={group} onChange={(e) => setGroup(e.target.value)}>
        <option value="kind">业务类型</option><option value="stage">办理进度</option>
      </select>
      <label>起始日期<input type="date" value={since} onChange={(e) => setSince(e.target.value)} /></label>
      <label>截止日期<input type="date" value={until} onChange={(e) => setUntil(e.target.value)} /></label>
      <button disabled={!value?.items.length || cmd.pending} onClick={() => void cmd.run(async () =>
        saveCsv(await service.exportReport(query()), "业务统计.csv"))}>导出汇总</button>
    </div>
    {cmd.error && <p role="alert">{cmd.error}</p>}
    {value ? value.items.map((r) => <div key={r.key} className="hx-title">
      <span>{group === "kind" ? titleOf(r.key) : stages[r.key]}</span><strong>{r.count} 单</strong>
    </div>) : <Feedback error={error} reload={reload} />}
    {value?.items.length === 0 && <p>当前条件没有已提交单据。</p>}
  </section>;
}

type Props = Readonly<{ service: OfficeService; group: CenterTab; admin?: boolean }>;
export function BusinessCenter({ service, group, admin }: Props) {
  const kinds = groups[group];
  const linked = Number(new URLSearchParams(location.search).get("linked"));
  const [report, setReport] = useState(false);
  const [filters, setFilters] = useState<CenterFilters>({
    kind: group === "center" ? "" : kinds[0], linked_to: linked > 0 ? linked : undefined,
  });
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
    saveCsv(await service.exportCenter(filters), "业务单据.csv");
  }
  return <div className="hx-stack">
    {filters.linked_to && <div className="hx-title">
      <strong>关联单据 · #{filters.linked_to}</strong><a href="/services?tab=center">返回全部单据</a>
    </div>}
    {group !== "center" && <div className="hx-actions">
      {kinds.map((kind) => <a className="hx-primary" key={kind} href={"/office?new=" + kind}>
        ＋ {titleOf(kind)}
      </a>)}
    </div>}
    <Suspense fallback={<p>正在读取业务档案…</p>}>
    {group === "training" && <Learning service={service} admin={admin} />}
    {group === "recruit" && <PeopleRecords service={service} kind="candidate" />}
    {group === "training" && <PeopleRecords service={service} kind="training" />}
    </Suspense>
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
    {group === "center" && <div>
      <button aria-expanded={report} onClick={() => setReport(!report)}>{report ? "收起报表" : "自定义报表"}</button>
      {report && <Report service={service} filters={filters} />}
    </div>}
    {value ? <>
      <small>当前可见 {value.total} 条</small>
      <CenterRows rows={value.items} />
      <Pager offset={offset} total={value.total} change={setOffset} />
    </> : <Feedback error={error} reload={reload} />}
    {group === "purchase" && admin && <Suspense fallback={<p>正在读取库存…</p>}><StockLedger service={service} /><Inventory service={service} /></Suspense>}
  </div>;
}
