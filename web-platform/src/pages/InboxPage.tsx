import { useCallback, useState } from "react";
import type { OfficeService } from "../api/services/officeService";
import { dateLabel, useCommand, useOfficeQuery } from "./officeHooks";
import { Feedback } from "./officeUi";

const labels = {flow:"待办理",project:"项目交接",report:"报告复核", approval: "待审批", work_item: "工作项", reminder: "提醒" };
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
  return (
    <section className="hx-card">
      <div className="hx-title">
        <h2>
          {compact ? "我的待办" : "待办中心"} {value?.total}
        </h2>
        {compact ? (
          <a href="/inbox">查看全部 ›</a>
        ) : (
          <><a href="/office?scope=handled">已办理</a><select
            aria-label="筛选来源"
            value={source}
            onChange={(e) => {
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
          </select></>
        )}
      </div>
      {cmd.error && <p role="alert">{cmd.error}</p>}
      {!value ? (
        <Feedback error={error} reload={reload} />
      ) : !value.items.length ? (
        <p>暂无待办</p>
      ) : (
        value.items.map((row) => (
          <div className="hx-row" key={row.source_type + row.source_id}>
            <span className={"hx-tag " + row.source_type}>{labels[row.source_type]}</span>
            {["approval","flow","project","report"].includes(row.source_type) ? (
              <a href={row.href}>{row.title}</a>
            ) : (
              <b>{row.title}</b>
            )}
            <small>{dateLabel(row.at)}</small>
            {["approval","flow","project","report"].includes(row.source_type) ? (
              <a href={row.href}>办理 ›</a>
            ) : (
              row.allowed_actions.includes("complete") && (
                <button
                  disabled={cmd.pending}
                  onClick={() =>
                    cmd.run(async () => {
                      await service.complete(row);
                      move([]);
                      window.dispatchEvent(new Event("office:changed"));
                    }, reload)
                  }
                >
                  完成
                </button>
              )
            )}
          </div>
        ))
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
