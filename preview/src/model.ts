import { createOrganizationCache } from './upstream/cache'
import { mapPortal } from './upstream/portal'
export const companies = ['恒远集团总部', '华南分公司']
export const day = (d = new Date()) =>
  [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join(
    '-',
  )
export function offset(n: number, key = day()) {
  const d = new Date(key + 'T12:00:00')
  d.setDate(d.getDate() + n)
  return day(d)
}
export const md = (v: string) => v.slice(5, 10).replace('-', '/')
export const week = '日一二三四五六'
export const kinds = ['请假申请', '费用报销', '出差申请', '物品领用', '用印申请', '补签申请']
export const fields = ['假期类型', '报销金额（元）', '出差地点', '物品名称及数量', '文件名称', '补签时刻']
export const notices = [
  [
    '关于年度绩效评估安排的通知',
    '人力资源部',
    '请各部门本周五前完成员工自评和主管初评，部门负责人统一核对后交至人力资源部。',
  ],
  [
    '办公网络维护及服务调整公告',
    '信息技术部',
    '本周六 20:00 至 22:00 进行办公网络维护，请提前保存工作文件。',
  ],
  ['新版差旅费用报销标准发布', '财务部', '本月起提交差旅报销时，请按出差地点分类，并附行程单及费用明细。'],
  ['员工健康体检预约通知', '行政部', '本年度健康体检分两批进行，请向部门联络人登记时间。'],
]
export const users = [
  ['陈屿', '运营管理部', '部门主管'],
  ['林岚', '运营管理部', '运营专员'],
  ['周明远', '总经办', '分管总监'],
  ['张晨', '运营管理部', '业务专员'],
  ['顾言', '运营管理部', '项目经理'],
  ['苏晴', '运营管理部', '运营专员'],
]
export const people = (org: number) =>
  users.map(([name, dept, role], i) => ({
    name: org ? ['杨帆', '何悦', '宋宁', '邵桐', '丁怡', '刘畅'][i] : name,
    dept,
    role,
  }))
export type Status = '草稿' | '审批中' | '已通过' | '已驳回'
export type RequestRow = {
  id: number
  kind: number
  author: number
  value: string
  from: string
  to: string
  reason: string
  state: Status
  at: string
  chain: number[]
  history: { person: number; pass: boolean; note: string; at: string }[]
  previous?: number
}
export interface Agenda {
  id: number
  owner: number
  title: string
  date: string
  start: string
  place: string
  done: boolean
}
type Message = { owner: number; text: string; read: boolean; ref?: number }
export type Office = { seq: number; requests: RequestRow[]; tasks: Agenda[]; messages: Message[] }
export const time = () => new Date().toTimeString().slice(0, 5)
export const current = (r: RequestRow) => (r.state === '审批中' ? r.chain[r.history.length] : undefined)
export const numberOf = (r: RequestRow) => 'HX' + r.at.slice(0, 10).replaceAll('-', '') + '-' + r.id
export function route(author: number, double: boolean) {
  if (author === 2) return [0]
  return author === 0 ? [2] : double ? [0, 2] : [0]
}
function seed(org: number): Office {
  const requests: RequestRow[] = [
    [1, 0, '年假', '处理个人事务，工作已交接', '10:26'],
    [3, 1, '1280.00', '客户交流会交通与住宿费用', '10:08'],
    [4, 2, org ? '深圳' : '杭州', '参加区域合作伙伴交流会', '09:42'],
    [5, 4, '供应商合作协议', '年度框架协议盖章', '09:18'],
    [0, 3, '无线键盘 × 2', '运营部工位设备更新', '08:40'],
  ].map(([author, kind, value, reason, t], i) => ({
    id: 105 - i,
    author: Number(author),
    kind: Number(kind),
    value: String(value),
    reason: String(reason),
    at: day() + ' ' + t,
    from: offset(1),
    to: offset(2),
    chain: route(Number(author), false),
    state: '审批中',
    history: [],
  }))
  const tasks: Agenda[] = [
    ['09:30', '运营部门周例会', '3F · 会议室 A', 0],
    ['14:00', '新产品方案评审', '5F · 会议室 B', 0],
    ['16:30', '项目进度同步', '线上会议', 0],
    ['10:00', '供应商沟通会', '线上会议', 1],
    ['15:00', '业务复盘会', '3F · 会议室 A', 2],
    ['11:00', '团队工作回顾', '线上会议', -1],
  ].map(([start, title, place, n], i) => ({
    id: i + 1,
    owner: 0,
    title: String(title),
    place: String(place),
    date: offset(Number(n)),
    start: String(start),
    done: false,
  }))
  return {
    seq: 105,
    requests,
    tasks,
    messages: [
      { owner: 0, text: people(org)[1].name + ' 提交了请假申请', read: false, ref: 105 },
      { owner: 0, text: '年度绩效评估安排已发布', read: false },
    ],
  }
}
const cache = createOrganizationCache()
export function portal(org: number, who: number) {
  const parts = ['portal', who]
  const hit = cache.get<ReturnType<typeof mapPortal>>(org, parts)
  if (hit) return hit
  const data = mapPortal({
    company: { name: companies[org] },
    currentUser: people(org)[who],
    announcements: notices.map(([title]) => ({ title })),
    quickLinks: kinds.map((title, i) => ({ title, id: String(i) })),
  })
  cache.set(org, parts, data)
  return data
}
const storageKey = (org: number) => 'hengxu:demo:v1:' + org
export function load(org: number): Office {
  try {
    const saved = localStorage.getItem(storageKey(org))
    if (saved) return JSON.parse(saved)
  } catch {}
  return seed(org)
}
export function save(org: number, data: Office) {
  try {
    localStorage.setItem(storageKey(org), JSON.stringify(data))
    return true
  } catch {
    return false
  }
}
export function reset(org: number) {
  cache.invalidateOrganization(org)
  return seed(org)
}
// 只允许当前步骤决定。重复操作不会再次推进或写入第二条结果。
export function decide(db: Office, id: number, actor: number, pass: boolean, note: string) {
  const r = db.requests.find((item) => item.id === id)
  if (!r || r.author === actor || current(r) !== actor || (!pass && !note.trim())) return false
  r.history.push({ person: actor, note: note.trim(), pass, at: day() + ' ' + time() })
  if (!pass) r.state = '已驳回'
  else if (r.history.length === r.chain.length) r.state = '已通过'
  const next = current(r)
  db.messages.unshift({
    owner: next ?? r.author,
    read: false,
    ref: id,
    text: kinds[r.kind] + (next === undefined ? r.state : '待你审批'),
  })
  return true
}
