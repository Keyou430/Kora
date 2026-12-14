import { useCallback, useState } from "react";
import type { OfficeService } from "../api/services/officeService";
import { dateLabel, useCommand, useOfficeQuery } from "./officeHooks";
import { Feedback, Pager } from "./officeUi";
export function MessagesPage({ service }: { service: OfficeService }) {
  const [offset, page] = useState(0);
  const { value, error, reload } = useOfficeQuery(
    useCallback(() => service.messages(offset), [service, offset]),
  );
  const cmd = useCommand();
  return (
    <section className="hx-card">
      <div className="hx-title"><h2>消息中心 · {value?.unread ?? 0} 条未读</h2>
      {!!value?.unread && <button disabled={cmd.pending} onClick={()=>cmd.run(async()=>{await service.readAll();page(0);reload()})}>全部已读</button>}
      </div>
      {cmd.error && <p role="alert">{cmd.error}</p>}
      {!value ? (
        <Feedback error={error} reload={reload} />
      ) : (
        <>
          {!value.items.length && <p>暂无消息</p>}
          {value.items.map((m) => (
            <div key={m.id} className="hx-row">
              {m.actionable === false ? <span>{m.summary}</span> : (
                <a href={m.href??"/office?requestId=" + m.request_id}>
                  {m.summary}{m.request_id!=null&&" · #"+m.request_id}
                </a>
              )}
              <small>{dateLabel(m.created_at)}</small>
              {m.read_at ? (
                <span>已读</span>
              ) : (
                <button
                  disabled={cmd.pending}
                  onClick={() =>
                    cmd.run(async () => {
                      await service.read(m.id);
                      reload();
                    })
                  }
                >
                  标为已读
                </button>
              )}
            </div>
          ))}
          <Pager offset={offset} total={value.total} change={page} />
        </>
      )}
    </section>
  );
}
