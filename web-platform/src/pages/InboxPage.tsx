import { useCallback, useLayoutEffect, useRef, useState, type MouseEvent } from "react";
import type { Inbox, OfficeService } from "../api/services/officeService";
import { dateLabel, useCommand, useOfficeQuery } from "./officeHooks";
import { Feedback, OfficeDialog } from "./officeUi";
import { OfficeIcon } from "./OfficeIcon";
import { RequestDetail } from "./OfficePage";

const labels = {flow:"待办理",project:"项目交接",report:"报告复核", approval: "待审批", work_item: "工作项", reminder: "提醒" };
const actions: Record<string, string> = { approval: "去审批", project: "去交接", report: "去复核", flow: "去办理" };

export function InboxPage({
  service,
  compact = false,
}: {
  service: OfficeService;
  compact?: boolean;
}) {
  const [source, filter] = useState(""),
    [cursors, move] = useState<string[]>([]);
  const { value, error, reload } = useOfficeQuery(
    useCallback(
      () => service.inbox(source, cursors.at(-1), compact ? 5 : 30),
      [source, cursors, service, compact],
    ),
    true,
    useCallback((page: Inbox) => {
      // 只在新响应生效时回退一次，避免用旧空页连续跳过有记录的页面。
      if (!page.items.length && page.total > 0)
        move(current => current.length ? current.slice(0, -1) : current);
    }, []),
  );
  const cmd = useCommand();
  const [review, setReview] = useState<number>();
  const [notice, setNotice] = useState("");
  const list = useRef<HTMLElement>(null);
  const resume = useRef<{ previous: typeof value; index: number; scroll: number } | null>(null);

  // 审批成功后原行可能已移除。等新一页渲染后恢复原位置，避免焦点落回页面顶部。
  useLayoutEffect(() => {
    if (value && !value.items.length && value.total > 0) return;
    const target = resume.current;
    if (!target || !list.current || value === target.previous || (!value && !error)) return;
    resume.current = null;
    const items = Array.from(list.current.querySelectorAll<HTMLElement>(".hx-task"))
      .filter(row => getComputedStyle(row).display !== "none");
    const row = items[Math.min(target.index, items.length - 1)];
    const next = row?.querySelector<HTMLElement>("a, button") ?? list.current.querySelector<HTMLElement>("select, .hx-all, button");
    if (window.scrollY !== target.scroll) window.scrollTo(0, target.scroll);
    (next ?? list.current).focus({ preventScroll: true });
  }, [value, error]);

  // 只在普通点击审批单时就地办理。其他业务、组合键和新窗口继续走服务端提供的原链接。
  function openReview(event: MouseEvent<HTMLAnchorElement>) {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
    const match = /^\/office\?requestId=([1-9]\d*)$/.exec(event.currentTarget.getAttribute("href") ?? "");
    if (!match) return;
    event.preventDefault();
    setNotice("");
    setReview(Number(match[1]));
  }
  return (
    <section ref={list} tabIndex={-1} className={compact ? "hx-preview" : "hx-card hx-inbox"}>
      {!compact && <div className="hx-title">
          <h2>待办中心 <span className="hx-count">{value?.total}</span></h2>
          <a href="/office?scope=handled">已办理</a>
          <select
            aria-label="筛选来源"
            value={source}
            onChange={(e) => {
              setNotice("");
              filter(e.target.value);
              move([]);
            }}
          >
            <option value="">全部来源</option>
            {Object.entries(labels).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
      </div>}
      {notice && <output className="hx-success" role="status">{notice}</output>}
      {cmd.error && <p role="alert">{cmd.error}</p>}
      {value && error && <p role="alert">更新失败，以下为上次加载的待办。<button onClick={reload}>重试</button></p>}
      {!value ? (
        <Feedback error={error} reload={reload} />
      ) : !value.items.length && value.total > 0 ? <p role="status">正在返回有记录的页面…</p> : !value.items.length ? (
        <p className="hx-empty"><OfficeIcon id="done"/>{source ? "该分类暂无待办" : "暂无待办"}</p>
      ) : (
        value.items.map(row => {
          const open = row.source_type === "approval" ? openReview : undefined;
          const action = actions[row.source_type];
          return (
            <div className="hx-row hx-task" key={row.source_type + row.source_id}>
              <div className="hx-task-body">
                {row.allowed_actions.includes("view") ? <a href={row.href} onClick={open}>{row.title}</a> : <b>{row.title}</b>}
                <div>
                  <span className={"hx-tag " + row.source_type}>{labels[row.source_type]}</span>
                  <small>{row.source_type === "reminder" && "到期 "}<time dateTime={row.at}>{dateLabel(row.at)}</time></small>
                </div>
              </div>
              {action ? (
                <a className="hx-task-action" href={row.href} onClick={open}>{action}<OfficeIcon id="arrow"/></a>
              ) : row.allowed_actions.includes("complete") && (
                <button disabled={cmd.pending} onClick={() => cmd.run(async () => {
                  await service.complete(row);
                  move([]);
                  setNotice("任务已完成");
                  window.dispatchEvent(new Event("office:changed"));
                  reload();
                }, reload)}>完成</button>
              )}
            </div>
          );
        })
      )}
      {compact && <a className="hx-all" href="/inbox">查看全部待办{value?.total ? " (" + value.total + ")" : ""} <OfficeIcon id="arrow"/></a>}
      {review !== undefined && (
        <OfficeDialog drawer title="审批详情" onDismiss={() => setReview(undefined)}>
          <RequestDetail service={service} requestId={review} onDecided={message => {
            const index = value?.items.findIndex(row => row.source_type === "approval" && row.href === "/office?requestId=" + review) ?? 0;
            resume.current = { previous: value, index: Math.max(0, index), scroll: window.scrollY };
            setReview(current => current === review ? undefined : current);
            setNotice(message);
            reload();
          }}/>
        </OfficeDialog>
      )}
      {!compact && (
        <div className="hx-actions">
          {!!cursors.length && <button onClick={() => move(cursors.slice(0, -1))}>上一页</button>}
          {value?.next_cursor && (
            <button onClick={() => move([...cursors, value.next_cursor!])}>下一页</button>
          )}
        </div>
      )}
    </section>
  );
}
