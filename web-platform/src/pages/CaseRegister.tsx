import { useCallback, useState } from "react";
import type { OfficeService, RegisterGroup } from "../api/services/officeService";
import { titleOf } from "./businessTypes";
import { dateLabel, useOfficeQuery } from "./officeHooks";
import { Feedback } from "./officeUi";

const stages = { all: "全部进度", active: "办理中", archived: "已归档", rejected: "已驳回" };
const personnel = ["onboard", "regularize", "transfer", "offboard"];

export function CaseRegister({ service, group }: Readonly<{
  service: OfficeService; group: RegisterGroup;
}>) {
  const [offset, setOffset] = useState(0);
  const [stage, setStage] = useState("all");
  const { value, error, reload } = useOfficeQuery(
    useCallback(() => service.registerPage(group, stage, offset), [service, group, offset, stage]),
  );
  const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Shanghai" }).format(new Date());
  return (
    <section aria-label={group === "personnel" ? "人事变动记录" : "督办跟踪记录"}>
      {group === "personnel" && (
        <div className="hx-actions">
          {personnel.map((kind) => <a key={kind} href={"/office?new=" + kind}>{titleOf(kind)}</a>)}
        </div>
      )}
      <div className="hx-title">
        <label><span>办理进度</span>
          <select value={stage} onChange={(e) => { setStage(e.target.value); setOffset(0); }}>
            {Object.entries(stages).map(([key, label]) =>
              <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
        <small>可见记录 {value?.total ?? 0} 条</small>
      </div>
      {!value ? <Feedback error={error} reload={reload} /> : (
        <>
          {!value.items.length && <p>当前进度下暂无记录</p>}
          {value.items.map((row) => (
            <article className="hx-step" key={row.id}>
              <div className="hx-title">
                <b>{row.kind === "supervision" ? row.title : titleOf(row.kind)}</b>
                <span className="hx-tag">{row.current ?? stages[row.stage]}</span>
              </div>
              <p>{row.number}　{row.applicant_name}　{group === "personnel" && row.title}</p>
              {row.deadline && <p>截止 {row.deadline}
                {row.stage === "active" && row.deadline < today && <strong>　已逾期</strong>}
              </p>}
              {row.feedback && <p>办理反馈　{row.feedback}</p>}
              {row.completed_at && <p>归档时间　{dateLabel(row.completed_at)}</p>}
              {row.can_view && <a href={"/office?requestId=" + row.id}>查看办理详情</a>}
            </article>
          ))}
          {value.total > 30 && <div className="hx-actions">
            <button disabled={!offset} onClick={() => setOffset(offset - 30)}>上一页</button>
            <button disabled={offset + 30 >= value.total} onClick={() => setOffset(offset + 30)}>下一页</button>
          </div>}
        </>
      )}
    </section>
  );
}
