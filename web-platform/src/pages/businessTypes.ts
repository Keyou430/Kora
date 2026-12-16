export const templates = {
  leave: "请假申请",
  vacancy: "招聘需求",
  candidate: "应聘申请",
  training: "培训报名",
  care: "关怀活动",
  purchase: "采购申请",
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
  if (kind === "data_export") return "明细导出申请";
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
  scope: "导出范围", records: "单据数量",
  title: "事项名称", instructor: "培训讲师", interview_at: "面试时间", interview_location: "面试地点",
  slots: "招聘人数", profile: "应聘简介", vacancy_id: "招聘需求编号", candidate_id: "录用记录",
  checked_in_at: "签到时间", score: "考核成绩", assessment: "考核评价",
  item: "采购物品", quantity: "采购数量", unit: "计量单位", supplier: "询价供应商",
  price_cents: "询价单价", total_cents: "采购总额", order_number: "采购订单",
  order_note: "下单说明", receipt: "验收说明", received_at: "入库时间",
  deadline: "截止日期",
  feedback: "办理反馈",
  archived_at: "归档时间",
  summary: "试用期总结",
  handover: "离职交接说明",
  target_position: "目标部门与岗位",
  registered_at: "登记时间",
  employment: "用工状态",
  document: "文件名称",
  date: "业务日期",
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
function scopeLabel(filter: string) {
  const separator = filter.indexOf("=");
  if (separator < 0) return filter;
  const key = filter.slice(0, separator);
  const value = filter.slice(separator + 1);
  if (key === "kind" && Object.hasOwn(templates, value)) return titleOf(value);
  if (key === "stage" && Object.hasOwn(stages, value)) return stages[value];
  if (key === "number") return "编号 " + value;
  if (key === "linked_to") return "关联单据 #" + value;
  return filter;
}

export function displayField(key: string, value: string | number) {
  if (key === "scope") return String(value).split("、").map(scopeLabel).join("、");
  if (key === "employment") {
    const types: Record<string, string> = { probation: "试用期", active: "在职", departed: "已离职" };
    return types[value] ?? value;
  }
  if (key.endsWith("_at"))
    return new Date(value).toLocaleString("zh-CN", { timeZone: "Asia/Shanghai" });
  if (key.endsWith("_cents")) return money(Number(value));
  if (key === "work_status") return ticketStates[value] ?? value;
  if (key === "action") return value === "in" ? "上班" : "下班";
  return value;
}

export const stages: Record<string, string> = {
  draft: "草稿", processing: "审批中", executing: "办理中", completed: "已办结", rejected: "已驳回",
};

export function saveCsv(blob: Blob, filename: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
