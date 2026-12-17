import { useEffect, useRef, useState, type ReactNode } from 'react'
import { X, Check, ArrowRight, ChevronRight, Clock3 } from 'lucide-react'
import { type RequestRow, type Agenda, current, day, kinds, route, fields, numberOf, people } from './model'
import './upstream/status-badge.js'
import { Glyph } from './Artwork'

export function Dialog({
  title,
  close,
  children,
}: {
  title: string
  close: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const d = ref.current!
    d.showModal()
    return () => d.close()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={close}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && !event.defaultPrevented) {
          event.preventDefault()
          close()
        }
      }}
      onClick={(e) => {
        if (e.target === ref.current) close()
      }}
    >
      <div className="dialogBody">
        <div className="between">
          <h2>{title}</h2>
          <button aria-label="关闭" className="icon" onClick={close}>
            <X size={19} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  )
}
export function Status({ r }: { r: RequestRow }) {
  const code = { 审批中: 'processing', 草稿: 'inactive', 已通过: 'passed', 已驳回: 'deny' }[r.state]
  const badge = (
    window as unknown as {
      App: { components: { statusBadge: { render: (s: string, size: string, label: string) => string } } }
    }
  ).App.components.statusBadge
  return <span dangerouslySetInnerHTML={{ __html: badge.render(code, 'small', r.state) }} />
}
type People = ReturnType<typeof people>
export function Apply({
  kind,
  original,
  staff,
  me,
  onSave,
}: {
  kind: number
  original?: RequestRow
  staff: People
  me: number
  onSave: (r: RequestRow, draft: boolean) => void
}) {
  const [value, setValue] = useState(original?.value ?? (kind === 0 ? '年假' : ''))
  const [from, setFrom] = useState(original?.from ?? day()),
    [to, setTo] = useState(original?.to ?? day())
  const [reason, setReason] = useState(original?.reason ?? ''),
    [double, setDouble] = useState(original?.chain.length === 2)
  const [error, setError] = useState('')
  const chain = route(me, double),
    range = kind === 0 || kind === 2
  function send(draft: boolean) {
    if (!value.trim() || !from || (range && !to)) return setError('请填写必填信息')
    if (range && to < from) return setError('结束日期不能早于开始日期')
    if (kind === 1 && !/^(?!0+(?:\.0+)?$)\d{1,9}(?:\.\d{1,2})?$/.test(value))
      return setError('请填写大于零的金额，最多两位小数')
    if (!draft && !reason.trim()) return setError('请填写申请事由')
    const edit = original?.state === '草稿'
    onSave(
      {
        id: edit ? original.id : 0,
        kind,
        author: me,
        value: value.trim(),
        from,
        to: range ? to : from,
        reason: reason.trim(),
        state: draft ? '草稿' : '审批中',
        at: '',
        chain,
        history: [],
        previous: edit ? original.previous : original?.id,
      },
      draft,
    )
  }
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        send(false)
      }}
    >
      <div className="subline">
        {staff[me].name}　/　{staff[me].dept}
      </div>
      <label>
        {fields[kind]}
        {kind === 0 ? (
          <select value={value} onChange={(e) => setValue(e.target.value)}>
            {['年假', '事假', '病假', '调休'].map((i) => (
              <option key={i}>{i}</option>
            ))}
          </select>
        ) : (
          <input
            type={kind === 5 ? 'time' : 'text'}
            maxLength={60}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder={'填写' + fields[kind]}
          />
        )}
      </label>
      <div className="dateFields">
        <label>
          {range ? '开始日期' : '申请日期'}
          <input
            type="date"
            value={from}
            onChange={(e) => {
              setFrom(e.target.value)
              if (e.target.value > to) setTo(e.target.value)
            }}
          />
        </label>
        {range && (
          <label>
            结束日期
            <input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
          </label>
        )}
      </div>
      <label>
        申请事由
        <textarea
          maxLength={500}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          placeholder="请填写事由，演示请勿录入真实信息"
        />
      </label>
      <div className="between">
        <b>审批流程</b>
        {me === 1 && (
          <label className="checkline">
            <input type="checkbox" checked={double} onChange={(e) => setDouble(e.target.checked)} />
            演示两级审批
          </label>
        )}
      </div>
      <p className="chain">
        {staff[me].name}
        {chain.map((id) => (
          <span key={id}>
            <ArrowRight size={15} />
            {staff[id].name} · {staff[id].role}
          </span>
        ))}
      </p>
      {error && <p role="alert">{error}</p>}
      <footer>
        <button type="button" className="secondary" onClick={() => send(true)}>
          保存草稿
        </button>
        <button type="submit" className="primary">提交申请</button>
      </footer>
    </form>
  )
}
export function Detail({
  r,
  staff,
  me,
  decide,
  again,
}: {
  r: RequestRow
  staff: People
  me: number
  decide: (pass: boolean, note: string) => void
  again: () => void
}) {
  const [note, setNote] = useState(''),
    [error, setError] = useState(false)
  const can = current(r) === me && r.author !== me
  return (
    <>
      <div className="detailTitle">
        <Glyph kind={r.kind} />
        <b>
          {staff[r.author].name}的{kinds[r.kind]}
        </b>
        <Status r={r} />
      </div>
      <dl>
        <dt>申请编号</dt>
        <dd>{numberOf(r)}</dd>
        {r.previous && (
          <>
            <dt>原申请</dt>
            <dd>#{r.previous}</dd>
          </>
        )}
        <dt>{fields[r.kind]}</dt>
        <dd>{r.value}</dd>
        <dt>日期</dt>
        <dd>
          {r.from}
          {r.to !== r.from ? ' 至 ' + r.to : ''}
        </dd>
        <dt>申请事由</dt>
        <dd>{r.reason}</dd>
      </dl>
      <h3>审批记录</h3>
      <div className="trail">
        <p>
          <Check />
          {staff[r.author].name} · 发起申请<small>{r.at}</small>
        </p>
        {r.chain.map((id, i) => {
          const item = r.history[i]
          return (
            <div key={id}>
              <p className={item ? (item.pass ? '' : 'denied') : current(r) === id ? 'active' : 'waiting'}>
                {item ? item.pass ? <Check /> : <X /> : <Clock3 />}
                {staff[id].name} ·{' '}
                {item
                  ? item.pass
                    ? '已通过'
                    : '已驳回'
                  : current(r) === id
                    ? '待审批'
                    : r.state === '已驳回'
                      ? '已跳过'
                      : '等待中'}
                <small>{item?.at}</small>
              </p>
              {item?.note && <div className="note">{item.note}</div>}
            </div>
          )
        })}
      </div>
      {can && (
        <>
          <label>
            审批意见
            <textarea
              placeholder="通过可选填，驳回时必填"
              maxLength={500}
              value={note}
              onChange={(e) => {
                setNote(e.target.value)
                setError(false)
              }}
            />
          </label>
          {error && <p role="alert">驳回时请填写审批意见</p>}
          <footer>
            <button
              className="secondary danger"
              onClick={() => (note.trim() ? decide(false, note) : setError(true))}
            >
              驳回
            </button>
            <button className="primary" onClick={() => decide(true, note)}>
              审批通过
            </button>
          </footer>
        </>
      )}
      {r.author === me && r.state === '已驳回' && (
        <footer>
          <button className="primary" onClick={again}>
            修改后重提
            <ChevronRight size={16} />
          </button>
        </footer>
      )}
    </>
  )
}
export function AddEvent({
  date,
  add,
}: {
  date: string
  add: (v: Omit<Agenda, 'id' | 'done' | 'owner'>) => void
}) {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        const d = new FormData(e.currentTarget)
        add({
          title: String(d.get('title')).trim(),
          date: String(d.get('date')),
          start: String(d.get('time')),
          place: String(d.get('place')).trim(),
        })
      }}
    >
      <label>
        日程名称
        <input name="title" maxLength={55} required pattern=".*\S.*" placeholder="会议、任务或提醒" />
      </label>
      <div className="dateFields">
        <label>
          日期
          <input name="date" type="date" defaultValue={date} required />
        </label>
        <label>
          时间
          <input name="time" type="time" defaultValue="10:00" required />
        </label>
      </div>
      <label>
        地点
        <input name="place" maxLength={50} placeholder="可选填" />
      </label>
      <footer>
        <button type="submit" className="primary">保存日程</button>
      </footer>
    </form>
  )
}
