export const templates = {
  leave: "请假申请",
  supervision: "督办任务",
  onboard: "入职登记",
  regularize: "转正申请",
  transfer: "调岗申请",
  offboard: "离职申请",
  certificate: "人事证明",
  attendance: "考勤补签",
  general: "通用申请",
  seal: "用印申请",
  repair: "报修工单",
  asset: "资产借用",
  expense: "费用报销",
};
export type BusinessKind = Exclude<keyof typeof templates, "leave">;
export function isBusiness(kind: string): kind is BusinessKind {
  return kind !== "leave" && Object.hasOwn(templates, kind);
}
export function titleOf(kind: string) {
  return isBusiness(kind) ? templates[kind] : templates.leave;
}
// 金额从十进制字符串直接拆为元、分，避免二进制浮点四舍五入错误。
export function cents(amount: string) {
  if (!/^\d{1,8}(?:\.\d{1,2})?$/.test(amount)) return null;
  const [yuan, fen = ""] = amount.split(".");
  const value = Number(yuan) * 100 + Number(fen.padEnd(2, "0"));
  return value > 0 && value <= 2147483647 ? value : null;
}
export const money = (n: number) =>
  "¥" + (n / 100).toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const ticketStates: Record<string, string> = {
  waiting: "待派工",
  dispatched: "已派工",
  completed: "待评价",
  rated: "已评价",
};
export const labels: Record<string, string> = {
  title: "督办事项",
  deadline: "截止日期",
  feedback: "办理反馈",
  archived_at: "归档时间",
  summary: "试用期总结",
  handover: "离职交接说明",
  target_position: "目标部门与岗位",
  registered_at: "登记时间",
  employment: "用工状态",
  document: "文件名称",
  date: "补签日期",
  action: "打卡类型",
  clock_time: "打卡时间",
  category: "类别",
  purpose: "用途",
  description: "故障描述",
  asset_id: "资产编号",
  amount_cents: "报销金额",
  work_status: "工单进度",
  resolution: "处理结果",
  rating: "评分",
  rating_comment: "评价",
  assignee_id: "经办成员",
};
export function displayField(key: string, value: string | number) {
  if (key === "employment") {
    const types: Record<string, string> = { probation: "试用期", active: "在职", departed: "已离职" };
    return types[value] ?? value;
  }
  if (key === "registered_at" || key === "archived_at")
    return new Date(value).toLocaleString("zh-CN", { timeZone: "Asia/Shanghai" });
  if (key === "amount_cents") return money(Number(value));
  if (key === "work_status") return ticketStates[value] ?? value;
  if (key === "action") return value === "in" ? "上班" : "下班";
  return value;
}
