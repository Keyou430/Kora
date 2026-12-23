import { useCallback, useEffect, useRef, useState } from "react";
import type { OfficeService, OfficeRequest } from "../api/services/officeService";
import { titleOf } from "./businessTypes";
import { useOfficeQuery, states, dateLabel } from "./officeHooks";
import { OperationsMetrics } from "./OperationsMetrics";
import { OfficeIcon } from "./OfficeIcon";
import { Feedback } from "./officeUi";
type Props = { service: OfficeService };

function ProgressRows({ items }: { items: OfficeRequest[] }) {
  return (
    <>
      {items.map((row) => (
        <div className="hx-row" key={row.id}>
          <a href={"/office?requestId=" + row.id}>
            {row.applicant_name} · {titleOf(row.kind)}
          </a>
          <small>{dateLabel(row.completed_at ?? row.submitted_at ?? row.created_at)}</small>
          <span className="hx-tag" data-status={row.status}>{states[row.status]}</span>
        </div>
      ))}
    </>
  );
}

export function Progress({ service, scope }: Props & {scope: "mine" | "handled"}) {
  const { value, error, reload } = useOfficeQuery(
    useCallback(() => service.requests(scope, 0), [service, scope]),
  );
  if (!value) return <Feedback error={error} reload={reload}/>;
  return (
    <div className="hx-preview">
      {value.items.length ? <ProgressRows items={value.items.slice(0, 5)}/> :
        <p className="hx-empty"><OfficeIcon id="office"/>{scope === "mine" ? "暂无个人申请" : "暂无已办理记录"}</p>}
      <a className="hx-all" href={"/office?scope=" + scope}>查看全部记录 <OfficeIcon id="arrow"/></a>
    </div>
  );
}
export function SearchBox({ service }: Props) {
  const [q, setQuery] = useState("");
  const [term, search] = useState("");
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    function focusSearch(event: KeyboardEvent) {
      if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== "k" ||
          event.altKey || event.isComposing || document.querySelector("dialog[open]")) return;
      event.preventDefault();
      input.current?.focus();
      input.current?.select();
    }
    function dismissOutside(event: PointerEvent) {
      if (!input.current?.closest(".hx-search")?.contains(event.target as Node)) search("");
    }
    window.addEventListener("keydown", focusSearch);
    document.addEventListener("pointerdown", dismissOutside);
    return () => {
      window.removeEventListener("keydown", focusSearch);
      document.removeEventListener("pointerdown", dismissOutside);
    };
  }, []);
  const data = useOfficeQuery(
    useCallback(
      () => (term ? service.search(term) : Promise.resolve({ items: [] })),
      [term, service],
    ),
    false,
  );
  return (
    <div
      className="hx-search"
      onBlur={event => { if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) search(""); }}
      onKeyDown={(e) => {
        if (e.key === "Escape") { e.preventDefault(); search(""); input.current?.focus(); }
      }}
    >
      <form
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          search(q.trim());
          data.reload();
        }}
      >
        <OfficeIcon id="search"/>
        <input
          ref={input}
          type="search"
          aria-keyshortcuts="Control+k Meta+k"
          value={q}
          onChange={(e) => {
            setQuery(e.target.value);
            search("");
          }}
          placeholder="搜索申请编号或申请人"
          aria-label="搜索申请"
          maxLength={64}
        />
        {!q.trim() ? <kbd>Ctrl K</kbd> : <button type="submit">搜索</button>}
      </form>
      {term && (
        <section className="hx-card">
          <div className="hx-title">
            <b>匹配的申请 · 最多 20 条</b>
            <button onClick={() => search("")}>关闭</button>
          </div>
          {!data.value ? (
            <Feedback error={data.error} reload={data.reload} />
          ) : data.value.items.length ? (
            <ProgressRows items={data.value.items} />
          ) : (
            <p>未找到可查看的申请</p>
          )}
        </section>
      )}
    </div>
  );
}
export function InsightsPage({ service }: Props) {
  const { value, error, reload } = useOfficeQuery(useCallback(() => service.insights(), [service]));
  if (!value) return <Feedback error={error} reload={reload} />;
  const admin = value.scope === "organization";
  const status = { pending: "等待投递", failed: "投递失败", skipped: "已跳过", sent: "投递成功" };
  return (
    <div className="hx-stack hx-insights">
      <OperationsMetrics service={service} />
      <section className="hx-card">
        <div className="hx-title">
          <h2>{admin ? "组织办事概览" : "我的办事概览"}</h2>
          <button onClick={reload}>刷新</button>
        </div>
        <p>
          {admin ? "当前公司 · 全部已提交申请，不含草稿" : "当前公司 · 仅本人发起的申请，含草稿"}
        </p>
        <div className="hx-numbers">
          {[
            ["申请总数", value.total],
            ...[...(admin ? [] : ["draft"]), "processing", "approved", "rejected"].map((s) => [
              states[s],
              value.statuses[s] ?? 0,
            ]),
          ].map(([title, n]) => (
            <div key={title}>
              <small>{title}</small>
              <strong>{n}</strong>
            </div>
          ))}
        </div>
      </section>
      <div className="hx-columns">
        <div className="hx-stack">
          <section className="hx-card">
            <h2>按业务类型</h2>
            {!value.total && <p>暂无申请</p>}
            {Object.entries(value.kinds)
              .sort((a, b) => b[1] - a[1])
              .map(([key, n]) => (
                <div key={key} className="hx-bar">
                  <span>{titleOf(key)}</span>
                  <meter aria-label={titleOf(key) + "申请占比"} min="0" max={value.total || 1} value={n} />
                  <b>{n}</b>
                </div>
              ))}
          </section>
          {admin && (
            <section className="hx-card">
              <h2>按提交时所属部门</h2>
              {!value.departments.length && <p>暂无部门数据</p>}
              {value.departments.map((d, i) => (
                <div key={i} className="hx-bar">
                  <span>{d.name}</span>
                  <meter aria-label={d.name + "申请占比"} min="0" max={value.total || 1} value={d.total} />
                  <b>{d.total}</b>
                </div>
              ))}
            </section>
          )}
        </div>
        <div className="hx-stack">
          {admin && (
            <section className="hx-card">
              <h2>外部通知</h2>
              {!Object.keys(value.delivery).length && <p>暂无投递记录</p>}
              {Object.entries(value.delivery).map(([key, n]) => (
                <div className="hx-title" key={key}>
                  <span>{status[key as keyof typeof status] ?? key}</span>
                  <b>{n}</b>
                </div>
              ))}
            </section>
          )}
          <section className="hx-card">
            <h2>业务明细</h2>
            <a href="/services?tab=expense">费用预算 ›</a>
            <a href="/services?tab=repair">报修工单 ›</a>
            <a href="/services?tab=asset">资产借还 ›</a>
            <a href="/services">个人考勤 ›</a>
          </section>
        </div>
      </div>
    </div>
  );
}
