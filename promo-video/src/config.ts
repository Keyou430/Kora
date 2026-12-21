// 所有时间以 30 fps 为基准。end 是该幕结束的绝对秒数，at 是该幕内的局部帧。
export const video = {width: 1920, height: 1080, fps: 30, overlap: 12} as const;
export const colors = {
  blue: '#2458da', ink: '#182339', muted: '#5b687f', line: '#e3e8f0',
  paper: '#ffffff', mist: '#f6f8fb', soft: '#edf3ff', good: '#0c715c',
  goodBg: '#e2f7ef', amber: '#ad5708', warm: '#fff2dc', red: '#b32e2e',
  logo: ['#214df7', '#326aff', '#639cff'], navy: '#071634', sky: '#94bfff',
  iris: '#6357cd', aqua: '#18a596', ice: '#d9e7ff',
};
export const brand = {word: '衡序', product: '企业智能协同平台', title: '一起把事办成',
  cta: '带上你们的业务，现场走一遍。', sample: '示例数据',
  font: '"Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif'};
export type Cue = {f: number; x: number; y: number; label: string; hoverOnly: boolean};
// 桌面顶栏和侧栏位于内容区原点上方、左侧，坐标为负。镜头与指针沿用同一坐标系。
const at = (f: number, x: number, y: number, label: string, hoverOnly = false): Cue =>
  ({f, x, y, label, hoverOnly});
export type Shot = {id: number; end: number; layout: 'cover' | 'desk' | 'side' | 'stage' | 'ink';
  group: string; name: string; headline: string; callout: string; views: string[]; cues: Cue[]};
export const story: Shot[] = [
  { id: 1, end: 6, layout: 'cover', group: '', name: '开场 · 四个岗位',
    headline: "", callout: '', views: [],
    cues: [] },
  { id: 2, end: 14, layout: 'desk', group: '个人办公', name: '工作台与多公司',
    headline: "切到哪家公司，就看哪边的事。", callout: '各公司事项分开看', views: ["工作台","工作台","工作台","工作台"],
    cues: [at(39, 137, -40, '切换公司'), at(109, 303, 177, '我发起的'), at(167, 950, -40, '搜索申请')] },
  { id: 3, end: 22, layout: 'desk', group: '个人办公', name: '办事大厅与考勤',
    headline: "18 类申请，按要办的事来找。", callout: '打卡补签都有记录', views: ["办事大厅","办事大厅","办事大厅","业务台账"],
    cues: [at(52, 1045, 62, '搜索申请类型'), at(104, 250, 257, '考勤补签'), at(162, 1063, 543, '提交申请')] },
  { id: 4, end: 30, layout: 'side', group: '个人办公', name: '待办与消息回执',
    headline: "审批有结果，\n通知有回执。", callout: '谁已读一目了然', views: ["待办中心","审批详情","消息中心","阅读回执"],
    cues: [at(43, 1050, 237, '去审批'), at(97, 1060, 535, '通过'), at(161, 1054, 394, '查看回执')] },
  { id: 5, end: 38, layout: 'side', group: '团队协作', name: '任务与日程提醒',
    headline: "给要紧的事，\n留个提醒。", callout: '把跟进放进日程', views: ["项目协作","日程提醒","待办中心","待办中心"],
    cues: [at(53, 917, 481, '创建站内督办提醒'), at(105, 955, 459, '待办中心'), at(164, 1052, 367, '完成')] },
  { id: 6, end: 47, layout: 'stage', group: '团队协作', name: '项目协作与交接',
    headline: "谁交付，谁接收，谁验收。", callout: '交接责任看得清', views: ["项目协作","交付人","接收人","验收人","项目协作"],
    cues: [at(43, 640, 530, '发起项目交接'), at(94, 252, 510, '交付任务'), at(145, 641, 510, '确认交接'), at(203, 1029, 510, '通过验收')] },
  { id: 7, end: 55, layout: 'desk', group: '团队协作', name: '督办与验收',
    headline: "交代下去的事，看到办完。", callout: '督办一直跟到验收', views: ["业务台账","办事大厅","办事大厅","办事大厅","业务台账"],
    cues: [at(38, 1085, 244, '查看办理详情'), at(85, 1010, 491, '催办反馈'), at(137, 1004, 531, '提交督办反馈'), at(184, 1058, 530, '通过验收')] },
  { id: 8, end: 64, layout: 'ink', group: '知识与助手', name: '知识检索与制度问答',
    headline: "找到答案，也能核对出处。", callout: '制度回答有出处', views: ["知识文档","知识文档","智能助手","智能助手"],
    cues: [at(52, 1036, 176, '检索并获取引用'), at(112, 1005, 521, '智能助手'), at(176, 942, 187, 'AI 回答并显示制度来源')] },
  { id: 9, end: 73, layout: 'desk', group: '知识与助手', name: '智能办理与办公简报',
    headline: "先看待办，再把申请补完整。", callout: '缺什么就补什么', views: ["智能助手","智能助手","智能助手"],
    cues: [at(94, 1056, 441, '查询或预览'), at(166, 1044, 441, '补充信息'), at(234, 1030, 545, '确认提交申请', true)] },
  { id: 10, end: 82, layout: 'side', group: '知识与助手', name: '报告生成与人工复核',
    headline: "先确认任务，\n再核对全文。", callout: '报告由人来把关', views: ["智能助手","智能助手","智能助手","待办中心","报告复核"],
    cues: [at(48, 924, 480, '生成报告任务草稿'), at(100, 939, 491, '确认创建报告任务'), at(152, 949, 480, '运行并生成报告'), at(208, 1060, 343, '去复核')] },
  { id: 11, end: 91, layout: 'desk', group: '人力资源', name: '招聘、面试与录用',
    headline: "从用人需求，跟到录用决定。", callout: '招聘过程有记录', views: ["业务台账","办事大厅","办事大厅","办事大厅","办事大厅"],
    cues: [at(57, 1040, 369, '审批中'), at(115, 914, 518, '保存并通知应聘人'), at(177, 1061, 529, '通过'), at(222, 1061, 529, '通过')] },
  { id: 12, end: 99, layout: 'side', group: '人力资源', name: '人事入转调离',
    headline: "从录用到入职，\n沿用同一份依据。", callout: '每次变动都有据可查', views: ["应聘申请","入职登记","人事登记","人事变动"],
    cues: [at(46, 906, 470, '办理入职登记'), at(102, 983, 494, '提交申请'), at(162, 961, 502, '确认人事登记')] },
  { id: 13, end: 107, layout: 'stage', group: '人力资源', name: '培训与员工关怀',
    headline: "培训有档案，关怀有回应。", callout: '活动反馈有记录', views: ["培训管理","培训报名","培训签到","培训档案","关怀活动","关怀活动"],
    cues: [at(35, 983, 472, '报名本期'), at(78, 1007, 493, '提交申请'), at(121, 1007, 480, '确认签到'), at(164, 1019, 498, '关怀活动'), at(205, 1002, 498, '提交反馈')] },
  { id: 14, end: 115, layout: 'desk', group: '行政服务', name: '报修工单',
    headline: "报修后，能看到处理结果。", callout: '维修结果可评价', views: ["业务台账","业务台账","业务台账","业务台账"],
    cues: [at(50, 1067, 439, '派工'), at(111, 1036, 512, '完成维修'), at(172, 1031, 517, '提交评价')] },
  { id: 15, end: 122, layout: 'side', group: '行政服务', name: '资产借用与归还',
    headline: "设备借出去，\n也要收得回来。", callout: '借还去向看得清', views: ["资产发放","签收资产","归还资产","归还验收","资产借还"],
    cues: [at(36, 958, 489, '确认发放'), at(76, 958, 489, '签收资产'), at(119, 958, 489, '提交归还'), at(159, 958, 489, '确认归还')] },
  { id: 16, end: 131, layout: 'stage', group: '采购与财务', name: '采购、入库与调拨',
    headline: "8 箱入库，调走 2 箱，账上仍是 8 箱。", callout: '调拨前后总量一致', views: ["采购申请","采购申请","采购申请","采购入库","采购入库"],
    cues: [at(39, 1018, 491, '记录询价'), at(78, 1018, 491, '确认下单'), at(118, 1018, 491, '验收入库'), at(181, 984, 509, '确认调拨')] },
  { id: 17, end: 139, layout: 'side', group: '采购与财务', name: '费用报销与预算',
    headline: "在审预占，\n核准后转入已用。", callout: '每笔费用能核对', views: ["智能助手","智能助手","费用预算","报销明细"],
    cues: [at(44, 1015, 471, '查询或预览'), at(109, 968, 523, '确认提交申请'), at(166, 1005, 480, '报销明细')] },
  { id: 18, end: 147, layout: 'desk', group: '组织与权限', name: '组织架构与授权',
    headline: "按角色设置，把可见范围划清楚。", callout: '权限按职责划分', views: ["组织管理","授权管理","授权管理","数据概览"],
    cues: [at(48, -111, 604, '授权管理'), at(105, 640, 284, '部门'), at(159, 1007, 522, '保存角色权限')] },
  { id: 19, end: 156, layout: 'ink', group: '流程引擎', name: '流程设计、试算与会签',
    headline: "发布前试算，法务和行政并行复核。", callout: '会签通过再流转', views: ["流程模板","试算路径","法务复核","行政复核","用印申请"],
    cues: [at(45, 1015, 503, '试算路径'), at(100, 1015, 503, '发布模板'), at(153, 642, 211, '通过'), at(210, 642, 524, '通过')] },
  { id: 20, end: 163, layout: 'desk', group: '流程引擎', name: '流程监控与委托',
    headline: "哪一步超时，谁能接手？", callout: '超时事项有人接手', views: ["业务台账","业务台账","业务台账","业务台账"],
    cues: [at(40, 1056, 64, '只看超时'), at(82, 1020, 348, '委托给模板代理人'), at(149, 1031, 503, '确认委托')] },
  { id: 21, end: 172, layout: 'desk', group: '业务入口', name: '子系统入口与会话',
    headline: "同一个身份，两处看到同一个数量。", callout: '按权限查看业务量', views: ["子系统入口","子系统入口","会话","会话"],
    cues: [at(71, 799, 136, '打开工作台'), at(139, -111, 469, '会话'), at(202, 1064, 517, '发送')] },
  { id: 22, end: 179, layout: 'desk', group: '运营分析', name: '数据概览与运营分析',
    headline: "还有多少单在办？多少单已超时？", callout: '在办超时一眼看清', views: ["数据概览","业务台账"],
    cues: [at(145, 1096, 59, '查看可见单据')] },
  { id: 23, end: 186, layout: 'side', group: '运营分析', name: '业务台账与报表导出',
    headline: "汇总可导出，\n含事由须审批。", callout: '汇总明细分开管', views: ["全部单据","自定义报表","自定义报表","申请明细导出"],
    cues: [at(45, 977, 497, '自定义报表'), at(99, 1012, 513, '导出汇总'), at(147, 324, 520, '申请明细导出'), at(188, 980, 513, '提交导出审批', true)] },
  { id: 24, end: 192, layout: 'cover', group: '', name: '品牌定格',
    headline: "衡序 · 企业智能协同平台", callout: '', views: [],
    cues: [] },
];
// 每个非末幕多保留一段尾帧给 TransitionSeries 叠化，不挤占下一幕的时间。
export const timeline = story.map((shot, i) => {
  const start = (story[i - 1]?.end ?? 0) * video.fps;
  const frames = shot.end * video.fps - start;
  return {...shot, start, frames, duration: frames + (i === story.length - 1 ? 0 : video.overlap)};
});
export type Scene = (typeof timeline)[number];
export const durationInFrames = story[story.length - 1].end * video.fps;
export const motion = {move: 25, hover: 6, response: 4, ripple: 17, release: 20, zoom: 1.115,
  cursorStart: {x: 1140, y: 590}, cursorEnd: {x: 1180, y: 565}};
export const nav = ['工作台','待办中心','办事大厅','消息中心','业务台账','项目协作','日程提醒','数据概览','知识文档','智能助手','会话','组织管理','子系统入口','授权管理'];
export const catalog = [
 ['日常办公','请假申请','考勤补签','通用申请'], ['行政服务','用印申请','报修工单','资产借用'],
 ['财务采购','费用报销','采购申请'], ['人事管理','入职登记','转正申请','调岗申请','离职申请','人事证明'],
 ['人才发展','招聘需求','应聘申请','培训报名','关怀活动'], ['督办管理','督办任务'],
];
export const systems = ['OA','督办','HR 人事','招聘','培训','员工关怀','CRM','ERP','售后工单','供应链生产','财务','固定资产','厂区物业','报修','数据中台','党建风控'];
export const opening = [
 ['项目协作','项目谁接？','展台图纸交接','待接收','已验收'],
 ['人事变动','新人到岗了吗？','项目助理 · 林悦','待登记','已登记'],
 ['报修工单','投影修好了吗？','会议室投影无信号','待派工','已评价'],
 ['运营分析','多少单已超时？','本组织 · 节点超时','待查看','2 单有超时节点'],
];
export const examples = {
  company: ['衡序科技 · 总部', '衡序科技 · 华东分公司'], person: '林悦',
  task: '核对展会物料', project: '华东展会', handover: '展台图纸交接', audit: '展前物料清点',
  document: '资料借阅制度', question: '借阅资料要登记什么？',
  excerpt: '借阅人须登记姓名、资料名称、借阅日期及预计归还日期。', source: '知识条目 #12 · 第二章 · 借阅登记',
  answer: '请登记姓名、资料名称、借阅日期和预计归还日期。', model: '已配置模型 · 示例数据',
  leave: '申请年假 2027-05-06 2027-05-07', reason: '探亲', report: '展会筹备周报',
  reportText: '展台图纸已交付，物料清单已核对。下一步确认设备借用与现场布置安排。',
  candidate: '项目助理', jobNo: '#1028', device: '展会笔记本', repair: '会议室投影无信号',
  purchase: '打印纸', order: 'PO-HX20270426-…0826', expense: '申请报销 交通 52.50元 客户拜访',
  amount: '52.50', hrQuery: '/工作台 hr', training: '项目协作实务', care: '春日健步走',
  acting: '原审批人出差，由预设代理人办理', exportReason: '核对经办的采购明细',
};
// 同一个人不会同时充当申请人、审批人和管理员。角色切换时同步更新顶栏身份。
export const actors: Record<number, string[]> = {
  7: ['林悦','林悦','周航','林悦','林悦'], 11: ['周航','周航','周航','陈昕','陈昕'],
  14: ['李楠','周航','林悦','林悦'], 18: ['李楠','李楠','李楠','陈昕'],
  20: ['李楠','李楠','李楠','李楠'], 22: ['李楠','李楠'],
};
