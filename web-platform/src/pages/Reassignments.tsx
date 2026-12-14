import { useCallback, useState } from "react";
import type { OfficeService } from "../api/services/officeService";
import { useCommand, useOfficeQuery } from "./officeHooks";
import { Feedback, Pager } from "./officeUi";

export function Reassignments({ service }: { service: OfficeService }) {
  const [offset, page] = useState(0);
  const { value, error, reload } = useOfficeQuery(
    useCallback(() => service.exceptions(offset), [service, offset]),
  );
  const cmd = useCommand();
  return (
    <section className="hx-card">
      <h2>异常审批改派</h2>
      {cmd.error && <p role="alert">{cmd.error}</p>}
      {!value ? (
        <Feedback error={error} reload={reload} />
      ) : (
        <>
          {!value.items.length && <p>暂无异常审批</p>}
          {value.items.map((r) => (
            <form
              className="hx-form"
              key={r.node_task_id ? "flow"+r.node_task_id : r.id}
              onSubmit={(e) => {
                e.preventDefault();
                const fields = new FormData(e.currentTarget);
                void cmd.run(async () => {
                  await service.reassign(
                    r,
                    Number(fields.get("person")),
                    String(fields.get("reason")),
                  );
                  reload();
                }, reload);
              }}
            >
              <b>
                {r.number} · 第 {r.step_order} 步 · 原负责人 {r.reviewer_name}
              </b>
              <label>
                新负责人
                <select name="person" required defaultValue="">
                  <option value="">请选择成员</option>
                  {r.candidates.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name} (#{c.id})
                    </option>
                  ))}
                </select>
              </label>
              <label>
                改派原因
                <input name="reason" required maxLength={300} />
              </label>
              {!r.candidates.length && <p>暂无合格负责人，请联系组织管理员补充审批人员。</p>}
              <button type="submit" disabled={cmd.pending || !r.candidates.length}>确认改派</button>
            </form>
          ))}
          <Pager offset={offset} total={value.total} change={page} />
        </>
      )}
    </section>
  );
}
