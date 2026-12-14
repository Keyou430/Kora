import type { ApiClient } from "../client";
import type { OrganizationMembershipListResponse } from "./authService";
import { appendQuery } from "./serviceUtils";

export type List<T> = { items: T[]; total: number };
export type Leave = { leave_type: string; start_date: string; end_date: string; reason: string };
export type Fields = Record<string, string | number>;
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
  source_type: "approval" | "work_item" | "reminder";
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
  request_id: number;
};
export type Blocked = {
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
type Ticket=Pick<OfficeRequest,"id"|"fields"|"allowed_actions"|"status">;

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
      const value = await client.request<T>("/office" + path, {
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
    organizations: () => client.request<OrganizationMembershipListResponse>("/auth/organizations"),
    readAll:()=>write("/messages/read-all",{}),
    search:(q:string)=>get<Items<OfficeRequest>>(appendQuery("/search",{q})),
    insights:()=>get<Insights>("/insights"),
    createBusiness:(kind:string,reason:string,fields:Fields,previous_id?:number)=>write<OfficeRequest>("/requests",{kind,reason,fields,previous_id}),
    editBusiness:(row:OfficeRequest,reason:string,fields:Fields)=>write<OfficeRequest>("/requests/"+row.id,{version:row.version,reason,fields},"PATCH"),
    assets:()=>get<Items<Asset>>("/business/assets"),
    ledger:()=>get<Items<Budget>>("/business/ledger"),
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
    submit: (row: OfficeRequest) =>
      write<OfficeRequest>("/requests/" + row.id + "/submit", { version: row.version }),
    decide: (row: OfficeRequest, action: string, comment: string) =>
      write<OfficeRequest>("/requests/" + row.id + "/decisions", {
        version: row.version,
        step_id: row.current_step_id,
        action,
        comment,
      }),
    exceptions: (offset: number) =>
      get<List<Blocked>>(
        "/requests?scope=exceptions&offset=" + offset,
      ),
    reassign: (row: Blocked, reviewer_id: number, reason: string) =>
      write("/requests/" + row.id + "/reassign", {
        version: row.version,
        step_id: row.step_id,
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
