import { useCallback, useState, type FormEvent } from "react";
import type { Catalog, OfficeRequest, OfficeService } from "../api/services/officeService";
import { dateLabel, formText, states, useCommand, useOfficeQuery } from "./officeHooks";
import { Feedback, Pager } from "./officeUi";

type Props = Readonly<{ service: OfficeService }>;

export function InterviewSchedule({ service, row, reload }: Props & Readonly<{ row: OfficeRequest; reload: () => void }>) {
  const cmd = useCommand();
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void cmd.run(async () => {
      await service.interview(row, new Date(formText(data, "at")).toISOString(), formText(data, "location"));
      reload();
    });
  }
  return <details className="hx-step">
    <summary>安排或调整面试</summary>
    <form className="hx-form" onSubmit={submit}>
      <label>面试时间（本地）<input type="datetime-local" name="at" required /></label>
      <label>面试地点<input name="location" maxLength={120} required /></label>
      <button type="submit" disabled={cmd.pending}>保存并通知应聘人</button>
      {cmd.error && <p role="alert">{cmd.error}</p>}
    </form>
  </details>;
}

function CourseAdmin({ service, catalog, reload }: Props & Readonly<{ catalog: Catalog; reload: () => void }>) {
  const cmd = useCommand();
  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const text = (key: string) => formText(data, key);
    void cmd.run(async () => {
      if (data.has("course_id")) {
        await service.addPlan({ course_id: Number(text("course_id")), capacity: Number(text("capacity")),
          date: text("date"), instructor: text("instructor") });
      } else {
        await service.addCourse({ title: text("title"), description: text("description") });
      }
      reload();
    });
  }
  return <details>
    <summary>管理课程和开班计划</summary>
    <div className="hx-columns">
      <form className="hx-form" onSubmit={save}>
        <label>课程名称<input name="title" required maxLength={120} /></label>
        <label>课程简介<textarea name="description" required maxLength={500} /></label>
        <button type="submit" disabled={cmd.pending}>新增课程</button>
      </form>
      {catalog.items.length > 0 && <form className="hx-form" onSubmit={save}>
        <label>选择课程<select name="course_id">{catalog.items.map((c) =>
          <option key={c.id} value={c.id}>{c.title}</option>)}</select></label>
        <label>培训讲师<input name="instructor" required maxLength={80} /></label>
        <label>开班日期<input type="date" name="date" required /></label>
        <label>人数上限<input type="number" min={1} max={10000} name="capacity" required /></label>
        <button type="submit" disabled={cmd.pending}>发布计划</button>
      </form>}
    </div>
    {cmd.error && <p role="alert">{cmd.error}</p>}
  </details>;
}

export function Learning({ service, admin }: Props & Readonly<{ admin?: boolean }>) {
  const { value, error, reload } = useOfficeQuery(useCallback(() => service.courses(), [service]));
  if (!value) return <Feedback error={error} reload={reload} />;
  return <section className="hx-stack">
    <h3>课程库与开班计划</h3>
    {admin && <CourseAdmin service={service} catalog={value} reload={reload} />}
    {value.items.map((c) => <details key={c.id}><summary>{c.title}</summary><p>{c.description}</p></details>)}
    {!value.plans.length && <p>暂未发布开班计划，可以使用培训报名填写其他课程。</p>}
    {value.plans.map((plan) => {
      const params = new URLSearchParams({ new: "training", plan: String(plan.id), title: plan.title, date: plan.date });
      return <div className="hx-title" key={plan.id}>
        <strong>{plan.title}</strong>
        <small>{plan.date}　{plan.instructor}　剩余 {plan.available} / {plan.capacity}</small>
        {plan.available > 0 ? <a href={"/office?" + params}>报名本期</a> : <span>已满额</span>}
      </div>;
    })}
  </section>;
}

export function PeopleRecords({ service, kind }: Props & Readonly<{ kind: "candidate" | "training" }>) {
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const { value, error, reload } = useOfficeQuery(
    useCallback(() => service.records(kind, query, offset), [service, kind, query, offset]),
  );
  return <section className="hx-stack">
    <h3>{kind === "candidate" ? "人才库" : "培训档案"}</h3>
    <form className="hx-actions" onSubmit={(e) => {
      e.preventDefault();
      setOffset(0);
      setQuery(formText(new FormData(e.currentTarget), "q").trim());
    }}>
      <input name="q" aria-label="搜索档案" placeholder="姓名、业务编号、岗位或课程" maxLength={80} />
      <button type="submit">搜索档案</button>
    </form>
    {value ? <>
      {!value.total && <p>当前范围没有匹配档案。</p>}
      {value.items.map((r) => <article key={r.id} className="hx-step">
        <div className="hx-title"><strong>{r.name} · {r.title}</strong>
          <a href={"/office?requestId=" + r.id}>{r.number} · {states[r.status]}</a></div>
        {r.profile && <p>{r.profile}</p>}
        {r.interview_at && <p>面试　{dateLabel(r.interview_at)}　{r.interview_location}</p>}
        {kind === "candidate" && r.onboard_position_id && <a className="hx-primary" href={`/office?new=onboard&candidate=${r.id}&position=${r.onboard_position_id}`}>使用录用记录办理入职</a>}
        {r.date && <p>{r.date}　{r.instructor}　{r.checked_in_at ? "已签到 " + dateLabel(r.checked_in_at) : "未签到"}</p>}
        {kind === "training" && r.score != null && <p>考核成绩 {r.score} 分{r.assessment && "　评价　" + r.assessment}</p>}
      </article>)}
      <Pager offset={offset} total={value.total} change={setOffset} />
    </> : <Feedback error={error} reload={reload} />}
  </section>;
}
