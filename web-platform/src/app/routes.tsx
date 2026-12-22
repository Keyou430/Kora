export type RouteStatus =
  | "loading"
  | "empty"
  | "error"
  | "forbidden"
  | "conflict"
  | "success";

export type AppRoute = {
  id: string;
  label: string;
  path: string;
  permissions: string[];
  status: "react-ready";
  statuses: RouteStatus[];
};

const standardStatuses: RouteStatus[] = [
  "loading",
  "empty",
  "error",
  "forbidden",
  "conflict",
  "success",
];

export const appRoutes: AppRoute[] = [
  {
    id: "portal",
    label: "企业门户",
    path: "/portal",
    permissions: ["portal:read"],
    status: "react-ready",
    statuses: standardStatuses,
  },
  {
    id: "organization",
    label: "组织架构",
    path: "/organization",
    permissions: ["org:read"],
    status: "react-ready",
    statuses: standardStatuses,
  },
  {
    id: "users",
    label: "用户管理",
    path: "/users",
    permissions: ["users:read"],
    status: "react-ready",
    statuses: standardStatuses,
  },
  {
    id: "invitations",
    label: "邀请管理",
    path: "/invitations",
    permissions: ["members:invite"],
    status: "react-ready",
    statuses: standardStatuses,
  },
  {
    id: "knowledge",
    label: "知识库",
    path: "/knowledge",
    permissions: ["knowledge:read"],
    status: "react-ready",
    statuses: standardStatuses,
  },
  {
    id: "chat",
    label: "会话",
    path: "/chat",
    permissions: ["chat:use"],
    status: "react-ready",
    statuses: standardStatuses,
  },
  {
    id: "pipeline",
    label: "Pipeline",
    path: "/pipeline",
    permissions: ["work_items:read"],
    status: "react-ready",
    statuses: standardStatuses,
  },
  {
    id: "hermes",
    label: "Hermes Profiles",
    path: "/hermes",
    permissions: ["agent:admin"],
    status: "react-ready",
    statuses: standardStatuses,
  },
  {id:"office",label:"办事大厅",path:"/office",permissions:["office:apply"],status:"react-ready",statuses:standardStatuses},
  {id:"systems",label:"子系统入口",path:"/systems",permissions:["systems:read","systems:access"],status:"react-ready",statuses:standardStatuses},
  {id:"access",label:"授权管理",path:"/access",permissions:["roles:read"],status:"react-ready",statuses:standardStatuses},
  {id:"inbox",label:"待办中心",path:"/inbox",permissions:["office:apply"],status:"react-ready",statuses:standardStatuses},
  {id:"messages",label:"消息中心",path:"/messages",permissions:["office:apply"],status:"react-ready",statuses:standardStatuses},
  ...[["services","业务台账","office:apply"],["projects","项目协作","projects:read"],["calendar","日程提醒","reminders:read"],["library","知识文档","knowledge:read"],["assistant","智能助手","chat:use"],["insights","数据概览","office:apply"]].map(([id,label,permission]):AppRoute=>({id,label,path:"/"+id,permissions:[permission],status:"react-ready",statuses:standardStatuses})),
];

export const officeRoutes = new Set(["portal","office","inbox","messages","organization","services","projects","calendar","library","assistant","chat","insights","systems","access"]);

// 已发出的旧链接只映射到现有办公功能，未知地址仍显示找回入口。
const aliases = new Map([
  ["/", "/portal"], ["/index.html", "/portal"], ["/dashboard", "/portal"],
  ["/workspace", "/portal"], ["/organization/structure", "/organization"], ["/knowledge/ai", "/assistant"],
  ["/reminders", "/calendar"], ["/work-items", "/projects"],
]);

export function resolveRoute(pathname: string): AppRoute | undefined {
  const path = pathname.replace(/\/+$/, "") || "/";
  const target = aliases.get(path) ?? path;
  return appRoutes.find((route) => route.path === target);
}
