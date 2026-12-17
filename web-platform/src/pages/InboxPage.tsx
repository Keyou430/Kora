import { useCallback, useState, type MouseEvent } from "react";
import type { OfficeService } from "../api/services/officeService";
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
  );
  const cmd = useCommand();
  const [review, setReview] = useState<number>();
  const [notice, setNotice] = useState("");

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
    <section className={compact ? "hx-preview" : "hx-card hx-inbox"}>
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
      {notice && <p className="hx-success" role="status">{notice}</p>}
      {cmd.error && <p role="alert">{cmd.error}</p>}
      {!value ? (
        <Feedback error={error} reload={reload} />
      ) : !value.items.length ? (
        <p className="hx-empty"><OfficeIcon id="done"/>{source ? "该分类暂无待办" : "暂无待办"}</p>
      ) : (
        value.items.map(row => {
          const open = row.source_type === "approval" ? openReview : undefined;
          const action = actions[row.source_type];
          return (
            <div className="hx-row hx-task" key={row.source_type + row.source_id}>
              <div className="hx-task-body">
                {action ? <a href={row.href} onClick={open}>{row.title}</a> : <b>{row.title}</b>}
                <div>
                  <span className={"hx-tag " + row.source_type}>{labels[row.source_type]}</span>
                  <small>{dateLabel(row.at)}</small>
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
