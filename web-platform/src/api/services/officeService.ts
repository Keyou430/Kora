import type { FinanceLedgerResult } from "../../pages/financeTypes";
import { createOfficeSupplyService } from "./officeSupplyService";
import { createOfficeNotificationsService } from "./officeNotificationsService";
import type { ApiClient } from "../client";
import type { OrganizationMembershipListResponse } from "./authService";
import { appendQuery } from "./serviceUtils";

export type MonitoredTask = {
  id: number; kind: string; request_id: number; name: string; number?: string; version: number;
  assignee: string; due_at: string; late: boolean; deputy_id?: number; can_delegate: boolean;
};
export type Catalog = {
  items: { id: number; title: string; description: string }[];
  plans: { id: number; title: string; instructor: string; date: string; capacity: number; available: number }[];
};
export type PersonnelRecord = {
  id: number; name: string; title: string; number: string; status: string;
  onboard_position_id?: number; profile?: string; interview_at?: string; interview_location?: string; date?: string;
  score?: number | null; assessment?: string; checked_in_at?: string; instructor?: string;
};
export type StockBatch = {
  request_id: number; order: string; item: string; unit: string; available: number; supplier?: string | null; supplier_id?: number | null;
  received: number; returned: number; threshold: number; low: boolean;
};
export type Movement = {
  id: number; action: string; delta: number; balance: number; reason: string;
  threshold?: number; at: string; actor_id?: number;
};
export type ReportFilters = CenterFilters & { group: string; since?: string; until?: string };
export type CenterFilters = { linked_to?: number; number?: string; kind?: string; stage?: string; offset?: number };
export type CenterRow = {
  id: number; number: string; kind: string; stage: string; submitted_at: string | null;
  can_view: boolean; related_id: number | null;
};
type Metric = { active: number; total: number; completed: number };
export type BusinessMetrics = Metric & {
  scope: string; overdue: number; average_hours: number | null;
  departments: (Metric & { name: string })[];
  kinds: (Metric & { kind: string })[];
  budget: { total_cents: number; spent_cents: number; reserved_cents: number } | null;
};
export type OfficeProposal =
  | { intent: "briefing"; inbox: Inbox; stages: { key: string; count: number }[]; plans: Catalog["plans"] }
  | { intent: "clarify"; context_id: string; field: string; summary: string }
  | { intent: "apply"; form: { kind: string; reason: string; fields?: Fields; start_date?: string; end_date?: string; leave_type?: string }; preview_id: string; nodes: string[] }
  | ({ intent: "inbox" } & Inbox)
  | ({ intent: "progress" } & List<CenterRow>);
export type TaskFacts = { score?: number; price_cents?: number };
export type RegisterGroup = "personnel" | "supervision";
export type RegisterItem = {
  id: number; number: string; kind: string; title: string | null; applicant_name: string;
  current: string | null; stage: "archived" | "active" | "rejected"; completed_at: string | null;
  deadline: string | null; feedback: string | null; can_view: boolean;
};
export type List<T> = { items: T[]; total: number };
export type Leave = { leave_type: string; start_date: string; end_date: string; reason: string };
export type Fields = Record<string, string | number>;
export type Workflow={
  id:number;version:number;status:string;revision:number;cursor:number;node_task_id?:number|null;
  nodes:{name:string;action:string;mode:string;return_to?:string|null}[];
  tasks:{id:number;member_id:number;member_name?:string;mine:boolean;position:number;cycle:number;comment:string;state:string;action:string}[]
};
export type OfficeRequest = Partial<Leave> & {
  kind: string;
  reason: string;
  fields: Fields;
  id: number;
  number: string;
  version: number;
  status: string;
  applicant_name: string;
  previous_id: number | null;
  current_step_id: number | null;
  workflow?:Workflow|null;
  node_task_id?:number|null;
  allowed_actions: string[];
  created_at: string;
  submitted_at: string | null;
  completed_at: string | null;
  steps: {
    id: number;
    step_order: number;
    reviewer_name: string;
    status: string;
    comment: string | null;
    decided_at: string | null;
  }[];
};
export type InboxRow = {
  source_type: "approval" | "work_item" | "reminder" | "flow" | "project" | "report";
  source_id: number;
  title: string;
  at: string;
  href: string;
  allowed_actions: string[];
};
export type Inbox = List<InboxRow> & { next_cursor: string | null; counts: Record<string, number> };
export type Message = {
  actionable?: boolean;
  id: number;
  summary: string;
  created_at: string;
  read_at: string | null;
  request_id: number|null;
  href?:string|null;
};
export type Blocked = {
  kind?:string;
  run_id?:number;
  node_task_id?: number;
  candidates: { id: number; name: string }[];
  id: number;
  number: string;
  version: number;
  step_id: number;
  step_order: number;
  reviewer_name: string;
};

export type Insights = {
  scope:"organization"|"mine";total:number;statuses:Record<string,number>;
  kinds:Record<string,number>;departments:{name:string;total:number}[];delivery:Record<string,number>;
};
type Items<T>={items:T[]};
export type Asset={id:number;name:string;available:boolean;can_return:boolean;request_id?:number};
export type Budget={category:string;budget_cents:number;reserved_cents:number;spent_cents:number;available_cents:number};
type Clock={id:number;date:string;clock_time:string;action:string;source:string};
type Ticket={templated?:boolean}&Pick<OfficeRequest,"id"|"fields"|"allowed_actions"|"status">;

export function createOfficeService(client: ApiClient) {
  const get = <T>(path: string) => client.request<T>("/office" + path);
  // 网络故障时保留相同请求的键。确定结果后释放，下一次相同内容也可以独立提交。
  const pending = new Map<string, string>();
  async function write<T>(path: string, body: Record<string, unknown>, method = "POST") {
    const signature = JSON.stringify([path, body, method]);
    const key =
      pending.get(signature) ?? Array.from(crypto.getRandomValues(new Uint32Array(4))).join("-");
    pending.set(signature, key);
    try {
      const value = await client.request<T>(path.startsWith("/api/")?path:"/office" + path, {
        method,
        body,
        headers: { "Idempotency-Key": key },
      });
      pending.delete(signature);
      window.dispatchEvent(new Event("office:changed"));
      return value;
    } catch (error) {
      if (error instanceof Error && "status" in error && Number(error.status) < 500)
        pending.delete(signature);
      throw error;
    }
  }
  return {
    supply: createOfficeSupplyService(client),
    notifications: createOfficeNotificationsService(client),
    handover:(project:number,item:number,flow:Workflow,action:string,comment:string)=>write(`/api/projects/${project}/tasks/${item}/actions`,{action,comment,node_task_id:flow.node_task_id,version:flow.version}),
    organizations: () => client.request<OrganizationMembershipListResponse>("/auth/organizations"),
    readAll:()=>write("/messages/read-all",{}),
    search:(q:string)=>get<Items<OfficeRequest>>(appendQuery("/search",{q})),
    insights:()=>get<Insights>("/insights"),
    createBusiness:(kind:string,reason:string,fields:Fields,previous_id?:number)=>write<OfficeRequest>("/requests",{kind,reason,fields,previous_id}),
    editBusiness:(row:OfficeRequest,reason:string,fields:Fields)=>write<OfficeRequest>("/requests/"+row.id,{version:row.version,reason,fields},"PATCH"),
    assets:()=>get<Items<Asset>>("/business/assets"),
    ledger:()=>get<Items<Budget>>("/business/ledger"),
    center: (filters: CenterFilters) => get<List<CenterRow>>(appendQuery("/center", filters)),
    exportCenter: (filters: CenterFilters) =>
      client.request<Blob>(appendQuery("/office/center/export", filters), { responseType: "blob" }),
    report: (filters: ReportFilters) =>
      get<Items<{ key: string; count: number }>>(appendQuery("/reports", filters)),
    exportReport: (filters: ReportFilters) =>
      client.request<Blob>(appendQuery("/office/reports/export", filters), { responseType: "blob" }),
    metrics: () => get<BusinessMetrics>("/metrics"),
    inventory: () => get<Items<{item: string; unit: string; quantity: number}>>("/inventory"),
    monitor: (late: boolean, offset: number) =>
      get<List<MonitoredTask>>(appendQuery("/monitor", { late: String(late), offset })),
    delegate: (task: MonitoredTask, reason: string) => write("/requests/" + task.request_id + "/delegate",
      { version: task.version, task_id: task.id, reason }),
    courses: () => get<Catalog>("/courses"),
    addCourse: (body: Fields) => write<{ id: number }>("/courses", body),
    addPlan: (body: Fields) => write<{ id: number }>("/training-plans", body),
    records: (kind: "candidate" | "training", q: string, offset: number) =>
      get<List<PersonnelRecord>>(appendQuery("/records/" + kind, { q, offset })),
    interview: (row: OfficeRequest, at: string, location: string) =>
      write<{ id: number }>("/requests/" + row.id + "/interview", { version: row.version, at, location }),
    stock: () => get<Items<StockBatch>>("/stock"),
    stockHistory: (id: number) => get<Items<Movement>>("/stock/" + id + "/history"),
    moveStock: (body: Fields) => write<StockBatch>("/stock", body),
    vacancies: () => get<Items<{id: number; label: string}>>("/vacancies"),
    propose: (text: string, context_id?: string) => write<OfficeProposal>("/assistant/preview", { text, context_id }),
    confirmProposal: (preview_id: string, verified_cents?: number) =>
      write<OfficeRequest>("/assistant/confirm", { preview_id, confirmed: true, verified_cents }),
    requestExport: (filters: CenterFilters, reason: string) =>
      write<{ id: number }>("/exports", { filters, reason }),
    downloadExport: (id: number) =>
      client.request<Blob>("/office/exports/" + id + "/download", { method: "POST", responseType: "blob" }),
    financeLedger: (offset: number, limit: number) =>
      get<FinanceLedgerResult>(appendQuery("/business/finance-ledger", { offset, limit })),
    registerPage: (group: RegisterGroup, stage: string, offset: number) =>
      get<List<RegisterItem>>(appendQuery("/register", { group, stage, offset, limit: 30 })),
    personnelPositions: () => get<Items<{id: number; label: string}>>("/personnel/positions"),
    urge: (row: OfficeRequest) =>
      write<{notified: number}>(`/requests/${row.id}/urge`, { version: row.version }),
    attendance:()=>get<Items<Clock>>("/business/attendance/mine"),
    tickets:()=>get<Items<Ticket>>("/business/repair/requests"),
    assignees:()=>get<Items<{membership_id:number;name:string}>>("/business/repair/assignees"),
    business:(path:string,data:Record<string,unknown>)=>write("/business/"+path,data),
    requests: (scope: string, offset: number) =>
      get<List<OfficeRequest>>(appendQuery("/requests", { scope, offset })),
    detail: (id: number) => get<OfficeRequest>("/requests/" + id),
    create: (form: Leave, previous_id?: number) =>
      write<OfficeRequest>("/requests", { kind: "leave", ...form, previous_id }),
    edit: (row: OfficeRequest, form: Leave) =>
      write<OfficeRequest>("/requests/" + row.id, { ...form, version: row.version }, "PATCH"),
    route:(id:number)=>get<{nodes:Workflow["nodes"];route_token:string|null}>("/requests/"+id+"/route"),
    submit: (row: OfficeRequest,route_token?:string) =>
      write<OfficeRequest>("/requests/" + row.id + "/submit", { version: row.version,...(route_token?{route_token}:{}) }),
    execute:(row:OfficeRequest,action:string,comment:string,rating?:number,facts?:TaskFacts)=>write<OfficeRequest>("/requests/"+row.id+"/actions",{version:row.version,node_task_id:row.node_task_id,action,comment,rating,...facts}),
    decide: (row: OfficeRequest, action: string, comment: string) =>
      write<OfficeRequest>("/requests/" + row.id + "/decisions", {
        version: row.version,
        step_id: row.current_step_id,
        ...(row.node_task_id?{node_task_id:row.node_task_id}:{}),
        action,
        comment,
      }),
    exceptions: (offset: number) =>
      get<List<Blocked>>(
        "/requests?scope=exceptions&offset=" + offset,
      ),
    reassign: (row: Blocked, reviewer_id: number, reason: string) =>
      write(row.run_id && (row.kind==="project"||row.kind==="report")?`/flows/${row.run_id}/reassign`:"/requests/" + row.id + "/reassign", {
        version: row.version,
        step_id: row.step_id,
        ...(row.node_task_id?{node_task_id:row.node_task_id}:{}),
        reviewer_id,
        reason,
      }),
    inbox: (source = "", cursor = "", limit = 30) =>
      get<Inbox>(
        appendQuery("/inbox", { source: source || undefined, cursor: cursor || undefined, limit }),
      ),
    messages: (offset = 0, limit = 30) =>
      get<List<Message> & { unread: number }>(appendQuery("/messages", { offset, limit })),
    read: (id: number) => write("/messages/" + id + "/read", {}),
    complete: (item: InboxRow) => {
      if (item.source_type === "work_item")
        return client.request("/work-items/" + item.source_id + "/status", {
          method: "PATCH",
          body: { status: "completed" },
        });
      if (item.source_type === "reminder")
        return client.request("/reminders/" + item.source_id + "/complete", { method: "POST" });
      throw Error("审批须进入详情办理");
    },
  };
}
export type OfficeService = ReturnType<typeof createOfficeService>;
