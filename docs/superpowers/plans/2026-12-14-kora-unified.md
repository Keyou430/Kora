# Kora 统一业务集成 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 修复 12 月 14 日排查问题，交付同一身份、审批、待办与审计下的业务操作。排除 Docker、实际部署和对外发送。

**Architecture:** 在 4a558dd 的模块化单体上扩展。以组织身份和既有角色判定可见范围，以 OfficeRequest、ApprovalStep、OfficeCommand 为唯一审批和重放依据。正式界面复用 OfficeShell，原型仅供参考。

**Tech Stack:** Python 3.12、FastAPI、SQLAlchemy、Alembic、PostgreSQL、React、TypeScript、Vitest、Chrome。

## 交付顺序与接口

### Task 1 多人使用与五个缺陷
- [x] 先为多窗口更新、主管缺失、职位删除权限、改派资格及原主管恢复后的消息编写回归断言。原始故障见 12 月 14 日排查记录。
- [x] 修改 officeHooks.ts、OfficeShell.tsx、OfficePage.tsx、OrganizationPage.tsx。焦点恢复、页面重新可见、前台 30 秒刷新，保留审批意见和未提交输入。主管配置错误保留同一草稿可存可重试，真版本冲突禁止覆盖。职位管理按 org:admin 显示。
- [x] 修改 office_reassignment.py、office_messages.py、Reassignments.tsx、MessagesPage.tsx。按申请过滤候选人，失效任务保留历史但取消行动链接及未读提示，已读不改变审批。
- [x] 隔离测试库初始化 vector，Hermes 通过运行时解析本地路径消除机器依赖。对照迁移与原测试保护配置意图。

### Task 2 组织与人事管理
- [x] 复用 organization、users、audit 路由和客户端，补齐部门、岗位、人员档案、成员角色、启停、主管归属、权限可见性和审计检索。组织页面只向 org:admin 开放修改。先测员工只读、跨组织和版本冲突。
- [x] 新增 office_settings 路由及迁移 20261214_0027（前驱 20261213_0026），持久化按组织的一或二级审批配置。office_settings.approval_levels(db, org_id) 优先查库，缺省读环境变量。新单读取设置，既有步骤保持快照。验证管理员修改、普通用户拒绝、历史流程不变。
- [x] 管理 UI 提供可操作的维护入口并记录审计，校验同一组织下的主管链、重复和越权。

### Task 3 行政、考勤、资产、财务的统一后端
- [x] 用 tests/test_office_business.py 定义普通员工提交、主管办理、跨组织隔离、金额越界、预算不足及资产冲突等场景。
- [x] 迁移 20261214_0028 接续 0027，扩展业务明细及资源台账。扩展既有 requests 接口和 RequestView，kind 支持 certificate、attendance、general、seal、repair、asset、expense。按模板验证，申请人从上下文取值。办结前后、驳回重提、查询历史沿用原事务。保留请假兼容性。
- [x] 预算和资产只由管理员配置。费用按整数分记录，提交时锁定余额、终审转支出、驳回释放。资产同一时刻仅允许一个有效占用，驳回释放、办结允许归还。报修审核后派工、完成、评价。补签记录与本人打卡可查。
- [x] PostgreSQL 验证资源竞争，SQLite 验证权限、重放和回滚。财务只记账和对账，不发起付款或总账同步。

### Task 4 办事大厅、首页与统计
- [x] 在 officeService.ts、OfficePage.tsx、BusinessPage.tsx 复用服务与详情组件。分类表单、日期与金额校验、草稿编辑、重提及工单后续动作使用真实 API。已办、待办、消息都按类型显示。
- [x] 首页保留纸飞机、公司选择与登录，桌面侧栏和手机导航共用菜单。增加最近进度、快捷入口、事项搜索、已读操作、日程入口。区分待办、消息、草稿。
- [x] 新增组织内业务统计及部门维度，管理员看本组织汇总、其他人仅看本人。测试范围、缺数据、跨组织切换。禁止通过统计泄露申请原因。

### Task 5 项目、知识与 AI
- [x] WorkspaceTools.tsx 接入项目、任务、日程、督办及进度，优先使用现有 projects、work_items、reminders。测试项目不可见、创建、分派、完成和汇总。
- [x] 复用知识、会话与流水线服务，提供文档检索、带来源的制度问答、申请草稿与报告生成和审核入口。模型失败可转人工，不自动提交或代审。使用本地模拟服务验证失败与返回，不调用外部大模型。
- [x] 对各工具做权限分流、切组织清理及窄屏适配，不将旧门户样例视作真实数据。

### Task 6 外部通知与催办
- [x] 迁移 20261214_0029 接续 0028。按组织、消息和渠道建立持久化投递记录，配置来自环境。仅向经过组织及成员匹配的收件目标推送无正文通知，默认关闭。
- [x] 以独立命令处理飞书、钉钉、邮件和到期催办。提供失败重试、去重、停用与改派后跳过、状态核对。模拟三渠道发送及失败，绝不发送真实消息。
- [x] 保证外部提供方故障不回滚已完成的申请，测试同一事件重放、重复执行和跨组织。

### Task 7 收敛与交付
- [x] 在独立副本执行 python -m pytest -q -ra、python -m alembic heads、升级重跑、npm test、npx vitest run、npm run lint、npm run build。
- [x] 使用 Chrome 直接加载构建产物，经进程内 FastAPI 与隔离 PostgreSQL 办理，覆盖桌面与手机、多账号、异常改派、行政、财务、组织和统计。验证焦点刷新及无外部请求。禁止启动前端服务。
- [x] 更新 README、环境说明与验证记录，列出未接入、未实测及数据样本边界。仅本地提交，保留回退基线，不发布或部署。

## 交付记录

本轮开发、本地自动化测试和浏览器联调详见[统一集成与验收](../../Kora-统一集成与验收.md)。勾选仅对应计划内的开发及本地验证，外部模型与通知按模拟验证，未部署到真实环境。

## Review Focus

1. 切公司时迟到的详情或统计不能覆盖新页面，刷新不得清空正在输入的意见。
2. 身份停用再恢复后，旧通知不能重新成为可办事项。
3. 同一资产两人同时申请与同一预算并发，最多兑现可用额度。
4. 决定重放与通知失败不得重复扣款、调拨或泄露正文。
5. 模型、消息服务不可用及缺少配置时，人工业务仍可闭环。
