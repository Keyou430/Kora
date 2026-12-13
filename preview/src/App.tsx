import { useEffect, useState, useRef, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import {
  LayoutDashboard,
  Inbox,
  Files,
  CalendarDays,
  Users,
  BookOpen,
  Settings2,
  LayoutGrid,
  Megaphone,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Plus,
  Search,
  Bell,
  PanelLeft,
  Check,
  Building2,
  MapPin,
  ArrowRight,
  CircleCheck,
  Clock3,
  SlidersHorizontal,
  Mail,
  Undo2,
} from 'lucide-react'
import { Brand, Glyph, Portrait, Skyline } from './Artwork'
import { Apply, Detail, Dialog, Status, AddEvent } from './Forms'
import {
  companies,
  kinds,
  people,
  current,
  day,
  md,
  offset,
  notices,
  week,
  load,
  save,
  reset,
  portal,
  decide,
  time,
  numberOf,
  type RequestRow,
} from './model'
import Handbook from './Handbook'

const nav = [
  ['工作台', LayoutDashboard],
  ['待办中心', Inbox],
  ['我的申请', Files],
  ['日程安排', CalendarDays],
  ['办事大厅', LayoutGrid],
  ['组织通讯录', Users],
  ['企业公告', Megaphone],
  ['消息中心', Mail],
  ['技术文档', BookOpen],
  ['演示设置', Settings2],
] as const
const now = new Date(),
  today = day()
const hello =
  now.getHours() < 6
    ? '夜深了'
    : now.getHours() < 12
      ? '上午好'
      : now.getHours() < 14
        ? '中午好'
        : now.getHours() < 18
          ? '下午好'
          : '晚上好'
type Modal =
  | 'account'
  | 'org'
  | 'create'
  | 'apply'
  | 'detail'
  | 'event'
  | 'schedule'
  | 'notice'
  | 'search'
  | 'reset'
  | 'person'
  | 'filter'
  | null
function App() {
  const [org, setOrg] = useState(0),
    [me, setMe] = useState(0),
    [stores, setStores] = useState(() => companies.map((_, i) => load(i)))
  const [page, setPage] = useState(0),
    [slim, setSlim] = useState(false),
    [mobile, setMobile] = useState(false)
  const [modal, setModal] = useState<Modal>(null),
    [selection, select] = useState(0),
    [kind, setKind] = useState(0)
  const [date, setDate] = useState(today),
    [tab, setTab] = useState(0),
    [filter, setFilter] = useState(0),
    [query, setQuery] = useState('')
  const [toast, setToast] = useState(''),
    timer = useRef<number>(0)
  const db = stores[org],
    staff = people(org),
    view = portal(org, me),
    user = staff[me]
  const tasks = db.tasks
    .filter((t) => t.owner === me)
    .sort((a, b) => (a.date + a.start).localeCompare(b.date + b.start))
  const open = tasks.filter((t) => !t.done && t.date === today)
  const messages = db.messages.filter((m) => m.owner === me),
    unread = messages.filter((m) => !m.read).length
  const mine = db.requests.filter((r) => r.author === me)
  const handled = db.requests.filter((r) => r.history.some((h) => h.person === me))
  const pending = db.requests.filter((r) => current(r) === me)
  const count = pending.length + open.length,
    req = db.requests.find((r) => r.id === selection)
  const event = tasks.find((t) => t.id === selection)
  const monday = offset(-((new Date(date + 'T12:00:00').getDay() + 6) % 7), date)
  const close = () => {
    setModal(null)
    setQuery('')
  }
  function notify(text: string) {
    setToast(text)
    clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setToast(''), 3000)
  }
  function commit(next: typeof db, msg = '') {
    setStores(stores.map((s, i) => (i === org ? next : s)))
    if (!save(org, next)) notify('浏览器无法保存，本次更改仅当前页面有效')
    else if (msg) notify(msg)
  }
  function go(n: number) {
    close()
    setMobile(false)
    setPage(n)
    setTab(0)
    setFilter(0)
    setQuery('')
    window.scrollTo(0, 0)
  }
  function show(type: Modal, id = 0) {
    setQuery('')
    select(id)
    setModal(type)
  }
  function detail(r: RequestRow) {
    if (r.state === '草稿') {
      setKind(r.kind)
      show('apply', r.id)
    } else show('detail', r.id)
  }
  function apply(i: number) {
    setKind(i)
    show('apply')
  }
  function switchTo(o: number, id: number) {
    setOrg(o)
    setMe(id)
    setDate(today)
    select(0)
    go(0)
    notify('已切换至' + companies[o] + ' · ' + people(o)[id].name)
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.key === 'Escape') setMobile(false)
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        if (!document.querySelector('dialog[open]')) show('search')
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [])
  function submit(r: RequestRow, draft: boolean) {
    const next = structuredClone(db)
    if (!r.id) r.id = ++next.seq
    r.at = day() + ' ' + time()
    next.requests = [r, ...next.requests.filter((i) => i.id !== r.id)]
    if (!draft)
      next.messages.unshift({
        owner: r.chain[0],
        ref: r.id,
        text: user.name + ' 提交了' + kinds[r.kind],
        read: false,
      })
    commit(next, draft ? '草稿已保存' : '已提交至' + staff[r.chain[0]].name + '审批')
    go(2)
  }
  function markRead(index?: number) {
    const next = structuredClone(db)
    next.messages.forEach((m, i) => {
      if (m.owner === me && (index === undefined || index === i)) m.read = true
    })
    commit(next)
  }
  function entry(n: number) {
    const [label, I] = nav[n],
      badge = n === 1 ? count : n === 7 ? unread : 0
    return (
      <button
        key={n}
        title={label}
        className={'navItem ' + (n === page ? 'chosen' : '')}
        onClick={() => go(n)}
      >
        <I size={19} />
        <span>{label}</span>
        {badge > 0 && <em>{badge}</em>}
      </button>
    )
  }
  function more(n: number) {
    return (
      <button className="link" onClick={() => go(n)}>
        查看全部
        <ChevronRight size={14} />
      </button>
    )
  }
  function head(title: string, extra?: ReactNode) {
    return (
      <div className="between sectionHead">
        <h2>{title}</h2>
        {extra}
      </div>
    )
  }
  function empty(text: string) {
    return (
      <div className="empty">
        <CircleCheck size={28} />
        {text}
      </div>
    )
  }
  function tabs(labels: string[]) {
    return (
      <div className="tabs">
        {labels.map((x, i) => (
          <button key={i} className={tab === i ? 'selected' : ''} onClick={() => setTab(i)}>
            {x}
          </button>
        ))}
      </div>
    )
  }
  const shortcuts = (
    <div className="shortcuts">
      {view.quickLinks.map((item, i) => (
        <button key={i} onClick={() => apply(i)}>
          <Glyph large kind={i} />
          {item.title}
        </button>
      ))}
    </div>
  )
  const createButton = (
    <button className="primary" onClick={() => show('create')}>
      <Plus size={18} />
      发起申请
    </button>
  )
  function requestButton(r: RequestRow, inbox = false) {
    return (
      <button className="row" key={'r' + r.id} onClick={() => detail(r)}>
        <Glyph kind={r.kind} />
        <span className="grow">
          <b>
            {staff[r.author].name}的{kinds[r.kind]}
          </b>
          <small>
            {r.kind === 1
              ? '¥ ' + Number(r.value).toLocaleString('zh-CN', { minimumFractionDigits: 2 })
              : r.value}
            {r.kind === 0 || r.kind === 2 ? '　' + md(r.from) + ' – ' + md(r.to) : ''}
          </small>
        </span>
        {inbox ? <span className="tag review">待审批</span> : <Status r={r} />}
        <time>{r.at.slice(0, 10) === today ? r.at.slice(11) : md(r.at)}</time>
        <ChevronRight size={16} />
      </button>
    )
  }
  function inbox() {
    const approvals = filter ? pending.filter((r) => r.kind === filter - 1) : pending
    const work = filter ? [] : open
    const rows = [
      ...(tab === 0 || tab === 1 ? approvals.map((r) => requestButton(r, true)) : []),
      ...(tab === 0 || tab === 2
        ? work.map((t) => (
            <button className="row" key={'t' + t.id} onClick={() => show('event', t.id)}>
              <Glyph kind={6} />
              <span className="grow">
                <b>{t.title}</b>
                <small>{t.place || '个人日程'}</small>
              </span>
              <span className="tag task">日程提醒</span>
              <time>{t.start}</time>
              <ChevronRight size={16} />
            </button>
          ))
        : []),
      ...(tab === 3 ? handled.map((r) => requestButton(r)) : []),
    ]
    return (
      <section className="card inbox">
        {head(page === 0 ? '我的待办' : '待办中心', page === 0 ? more(1) : createButton)}
        <div className="between tabBar">
          {tabs([
            '全部 ' + (approvals.length + work.length),
            '待审批 ' + approvals.length,
            '日程提醒 ' + work.length,
            ...(page === 1 ? ['已办理 ' + handled.length] : []),
          ])}
          {tab !== 3 && (
            <button className={'link ' + (filter ? 'blue' : '')} onClick={() => show('filter')}>
              <SlidersHorizontal size={15} />
              {filter ? kinds[filter - 1] : '筛选'}
            </button>
          )}
        </div>
        {rows.length ? (page === 0 ? rows.slice(0, 5) : rows) : empty('暂无相关事项')}
      </section>
    )
  }
  function schedule() {
    const agenda = tasks.filter((t) => t.date === date)
    return (
      <section className="card schedule">
        {head(
          '我的日程',
          <button className="icon" title="新增日程" onClick={() => show('schedule')}>
            <Plus size={18} />
          </button>,
        )}
        <div className="between month">
          <b>
            {date.slice(0, 4)}年{Number(date.slice(5, 7))}月
          </b>
          <div className="flex">
            <button aria-label="上一周" onClick={() => setDate(offset(-7, date))}>
              <ChevronLeft size={16} />
            </button>
            <button onClick={() => setDate(today)}>今天</button>
            <button aria-label="下一周" onClick={() => setDate(offset(7, date))}>
              <ChevronRight size={16} />
            </button>
          </div>
        </div>
        <div className="week">
          {Array.from('一二三四五六日').map((w, i) => {
            const d = offset(i, monday)
            return (
              <button key={w} className={d === date ? 'picked' : ''} onClick={() => setDate(d)}>
                {w}
                <b>{Number(d.slice(8))}</b>
                {tasks.some((t) => t.date === d && !t.done) && <i />}
              </button>
            )
          })}
        </div>
        <div className="events">
          {agenda.length
            ? agenda.map((t, i) => (
                <button
                  className={'event c' + (i % 3) + (t.done ? ' done' : '')}
                  key={t.id}
                  onClick={() => show('event', t.id)}
                >
                  <time>{t.start}</time>
                  <span>{t.title}</span>
                  {t.done && <Check size={15} />}
                </button>
              ))
            : empty('当天暂无日程')}
        </div>
      </section>
    )
  }
  function bulletin() {
    return (
      <section className="card notices">
        {head('企业公告', page === 0 ? more(6) : null)}
        {view.announcements.map((title, i) => (
          <button key={i} onClick={() => show('notice', i)}>
            {i === 0 ? <em>置顶</em> : <i />}
            <span>{title}</span>
            <time>{md(offset(-i))}</time>
          </button>
        ))}
      </section>
    )
  }
  const companyPicker = companies.map((c, i) => (
    <button className="row" key={c} onClick={() => switchTo(i, me)}>
      <Building2 size={19} />
      {c}
      {org === i && <Check size={18} />}
    </button>
  ))
  const profiles = staff.slice(0, 3).map((p, i) => (
    <button key={i} className="row" onClick={() => switchTo(org, i)}>
      <Portrait id={i} />
      <span className="grow">
        <b>{p.name}</b>
        <small>
          {p.dept} · {p.role}
        </small>
      </span>
      {i === me && <Check size={18} />}
    </button>
  ))
  const matches = (v: string) => v.toLowerCase().includes(query.trim().toLowerCase())
  const contacts = staff
    .map((p, i) =>
      matches(p.name + p.dept + p.role) ? (
        <button className="row" key={'p' + i} onClick={() => show('person', i)}>
          <span className="initial">{p.name[0]}</span>
          <span className="grow">
            <b>{p.name}</b>
            <small>
              {p.dept} · {p.role}
            </small>
          </span>
          <ChevronRight size={15} />
        </button>
      ) : null,
    )
    .filter(Boolean)
  function searchInput(placeholder: string) {
    return (
      <div className="query">
        <Search size={17} />
        <input
          autoFocus
          placeholder={placeholder}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>
    )
  }
  function content() {
    switch (page) {
      case 0:
        return (
          <>
            <section className="hero">
              <Skyline />
              <div>
                <h1>
                  {hello}，{view.currentUserName}
                </h1>
                <p>
                  今天有 <strong>{count}</strong> 项待办事项，其中 <strong>{pending.length}</strong>{' '}
                  项需要审批
                </p>
                {createButton}
              </div>
            </section>
            <div className="dashboard">
              <div className="stack">
                <section className="card quick">
                  {head(
                    '快捷申请',
                    <button className="link" onClick={() => go(4)}>
                      办事大厅
                      <ChevronRight size={14} />
                    </button>,
                  )}
                  {shortcuts}
                </section>
                {inbox()}
              </div>
              <div className="stack">
                {schedule()}
                {bulletin()}
              </div>
            </div>
          </>
        )
      case 1:
        return inbox()
      case 2: {
        const list = mine.filter((r) => !tab || r.state === ['', '审批中', '已通过', '已驳回', '草稿'][tab])
        return (
          <section className="card">
            {head('我的申请', createButton)}
            {tabs(['全部', '审批中', '已通过', '已驳回', '草稿'])}
            {list.length ? list.map((r) => requestButton(r)) : empty('暂无相关申请')}
          </section>
        )
      }
      case 3:
        return (
          <div className="dashboard">
            <section className="card">
              {head(
                '日程安排',
                <button className="primary" onClick={() => show('schedule')}>
                  <Plus size={16} />
                  新增日程
                </button>,
              )}
              {tasks.length
                ? tasks.map((t) => (
                    <button className="row" key={t.id} onClick={() => show('event', t.id)}>
                      <Clock3 size={18} />
                      <span className="grow">
                        <b>{t.title}</b>
                        <small>
                          {t.date}　{t.start}　{t.place}
                        </small>
                      </span>
                      {t.done ? '已完成' : '查看'}
                    </button>
                  ))
                : empty('暂无日程')}
            </section>
            {schedule()}
          </div>
        )
      case 4:
        return (
          <div className="stack">
            <section className="card quick">
              {head('办事大厅')}
              {shortcuts}
            </section>
            <section className="card">
              {head('最近申请', more(2))}
              {mine.length ? mine.slice(0, 5).map((r) => requestButton(r)) : empty('还没有发起申请')}
            </section>
          </div>
        )
      case 5:
        return (
          <section className="card">
            {head('组织通讯录')}
            {searchInput('搜索姓名、部门或岗位')}
            {contacts.length ? contacts : empty('找不到相关人员')}
          </section>
        )
      case 6:
        return bulletin()
      case 7:
        return (
          <section className="card">
            {head(
              '消息中心',
              <button className="link" disabled={!unread} onClick={() => markRead()}>
                全部已读
              </button>,
            )}
            {messages.length
              ? messages.map((m, i) => (
                  <button
                    key={i}
                    className="row"
                    onClick={() => {
                      markRead(db.messages.indexOf(m))
                      m.ref ? show('detail', m.ref) : show('notice')
                    }}
                  >
                    <Mail size={19} />
                    <span className="grow">{m.text}</span>
                    {m.read ? '已读' : <span className="tag task">未读</span>}
                  </button>
                ))
              : empty('暂无消息')}
          </section>
        )
      case 8:
        return <Handbook />
      default:
        return (
          <div className="dashboard">
            <section className="card">
              {head('切换演示身份')}
              <p className="subline">
                使用林岚等员工身份提交申请，再切换到对应主管办理。所有资料仅供演示。
              </p>
              {profiles}
            </section>
            <section className="card">
              {head('切换公司')}
              {companyPicker}
              <button className="secondary" onClick={() => show('reset')}>
                <Undo2 size={16} />
                重置本公司数据
              </button>
            </section>
          </div>
        )
    }
  }
  function popup() {
    let title = '',
      child: ReactNode = null
    switch (modal) {
      case 'account':
        title = '切换演示身份'
        child = (
          <>
            {profiles}
            <button className="link" onClick={() => go(9)}>
              演示设置
              <ArrowRight size={15} />
            </button>
          </>
        )
        break
      case 'org':
        title = '切换公司'
        child = companyPicker
        break
      case 'create':
        title = '发起申请'
        child = shortcuts
        break
      case 'apply':
        title = kinds[kind]
        child = <Apply me={me} staff={staff} kind={kind} original={req} onSave={submit} />
        break
      case 'detail':
        if (!req) return null
        title = '申请详情'
        child = (
          <Detail
            me={me}
            r={req}
            staff={staff}
            again={() => {
              setKind(req.kind)
              show('apply', req.id)
            }}
            decide={(pass, note) => {
              const next = structuredClone(db)
              if (decide(next, req.id, me, pass, note)) commit(next, pass ? '审批通过' : '申请已驳回')
              else notify('当前单据无法办理')
              close()
            }}
          />
        )
        break
      case 'schedule':
        title = '新增日程'
        child = (
          <AddEvent
            date={date}
            add={(v) => {
              const next = structuredClone(db)
              next.tasks.push({ ...v, id: ++next.seq, owner: me, done: false })
              setDate(v.date)
              commit(next, '日程已保存')
              close()
            }}
          />
        )
        break
      case 'event':
        if (!event) return null
        title = '日程详情'
        child = (
          <>
            <h3>{event.title}</h3>
            <p className="flex">
              <Clock3 size={16} />
              {event.date}　{event.start}
            </p>
            <p className="flex">
              <MapPin size={16} />
              {event.place || '未设置地点'}
            </p>
            <footer>
              <button
                className="primary"
                onClick={() => {
                  const next = structuredClone(db)
                  next.tasks.find((t) => t.id === selection)!.done = !event.done
                  commit(next, event.done ? '已恢复日程' : '已完成日程')
                  close()
                }}
              >
                {event.done ? '恢复日程' : '标记完成'}
              </button>
            </footer>
          </>
        )
        break
      case 'notice':
        title = '企业公告'
        child = (
          <>
            <h3>{notices[selection][0]}</h3>
            <small>
              {notices[selection][1]}　{offset(-selection)}
            </small>
            <p className="copy">{notices[selection][2]}</p>
          </>
        )
        break
      case 'person':
        title = '人员资料'
        child = (
          <>
            <h3>{staff[selection].name}</h3>
            <p>
              {companies[org]} · {staff[selection].dept} · {staff[selection].role}
            </p>
          </>
        )
        break
      case 'filter':
        title = '筛选待办'
        child = ['全部类型', ...kinds].map((s, i) => (
          <button
            key={i}
            className="row"
            onClick={() => {
              setTab(0)
              setFilter(i)
              close()
            }}
          >
            {s}
            {filter === i && <Check size={18} />}
          </button>
        ))
        break
      case 'reset':
        title = '重置本公司数据'
        child = (
          <>
            <p>将清除“{companies[org]}”内所有演示操作，恢复初始样例。此操作无法撤销。</p>
            <footer>
              <button className="secondary" onClick={close}>
                取消
              </button>
              <button
                className="primary"
                onClick={() => {
                  commit(reset(org), '已重置')
                  setDate(today)
                  go(0)
                }}
              >
                确认重置
              </button>
            </footer>
          </>
        )
        break
      case 'search': {
        title = '全局搜索'
        const hits = [
          ...kinds.map((x, i) =>
            matches(x) ? (
              <button key={x} className="row" onClick={() => apply(i)}>
                <Glyph kind={i} />
                {x}
              </button>
            ) : null,
          ),
          ...nav.map(([label, I], i) =>
            matches(label) ? (
              <button className="row" key={label} onClick={() => go(i)}>
                <I size={18} />
                {label}
              </button>
            ) : null,
          ),
          ...[...pending, ...mine, ...handled]
            .filter((r) => matches(staff[r.author].name + kinds[r.kind] + numberOf(r) + r.value))
            .map((r) => requestButton(r)),
          ...tasks
            .filter((t) => matches(t.title))
            .map((t) => (
              <button className="row" key={'s' + t.id} onClick={() => show('event', t.id)}>
                <Clock3 size={17} />
                {t.title}
              </button>
            )),
          ...contacts,
        ].filter(Boolean)
        child = (
          <>
            {searchInput('搜索应用、事项或人员')}
            <div className="hits">{hits.length ? hits : empty('无匹配结果')}</div>
          </>
        )
        break
      }
      default:
        return null
    }
    return (
      <Dialog key={modal} title={title} close={close}>
        {child}
      </Dialog>
    )
  }
  return (
    <div className={'shell ' + (slim ? 'slim ' : '') + (mobile ? 'mobile' : '')}>
      {mobile && <button aria-label="收起菜单" className="shade" onClick={() => setMobile(false)} />}
      <aside>
        <button className="logoBtn" onClick={() => go(0)}>
          <Brand />
        </button>
        <div className="group">
          <small>个人空间</small>
          {[0, 1, 2, 3].map(entry)}
        </div>
        <div className="group">
          <small>企业服务</small>
          {[4, 5, 6, 7].map(entry)}
        </div>
        <div className="bottom">
          {[8, 9].map(entry)}
          <div className="version">
            <i />
            本地演示　V1.0
          </div>
        </div>
      </aside>
      <div className="frame">
        <header>
          <button
            className="icon toggle"
            aria-label="展开或折叠菜单"
            onClick={() => (window.innerWidth <= 820 ? setMobile(!mobile) : setSlim(!slim))}
          >
            <PanelLeft size={19} />
          </button>
          <button className="company" onClick={() => show('org')}>
            {view.companyName}
            <ChevronDown size={15} />
          </button>
          <div className="spacer" />
          <button className="search" aria-label="搜索" onClick={() => show('search')}>
            <Search size={17} />
            <span>搜索应用、事项或人员</span>
            <kbd>Ctrl K</kbd>
          </button>
          <button className="icon bell" aria-label="消息通知" onClick={() => go(7)}>
            <Bell size={20} />
            {unread > 0 && <i />}
          </button>
          <button className="profile" aria-label="切换演示身份" onClick={() => show('account')}>
            <Portrait id={me} />
            <b>{user.name}</b>
            <ChevronDown size={14} />
          </button>
        </header>
        <main>
          {page === 0 && (
            <div className="today between">
              <h2>工作台</h2>
              <span>
                {now.getFullYear()}年{now.getMonth() + 1}月{now.getDate()}日　星期{week[now.getDay()]}
              </span>
            </div>
          )}
          {content()}
        </main>
      </div>
      {popup()}
      {toast && (
        <div role="status" className="toast">
          {toast}
        </div>
      )}
    </div>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
