# 衡序统一办公首版实施计划

> 供工程团队逐项执行。采用 `executing-plans` 逐项实施，任务以复选框跟踪。本文仅安排实施，不代表代码已落地。

**目标**　一个员工在一个组织内提交请假，主管在统一待办办理，双方在同一门户查看结果与历史。

**架构**　从 APS 固定提交 `60b0347` 派生目标工程。HR `23598ef` 提供字段、流程和测试参考。审批步骤为业务决定的唯一依据，首页与列表共用查询服务。

**技术栈**　FastAPI、异步 SQLAlchemy、Alembic、PostgreSQL、React、TypeScript、Vite、pytest、Vitest。沿用目标工程的依赖锁定版本。

**设计依据**　[衡序企业智能协同平台整合方案](../../衡序企业智能协同平台-整合方案.md)。V1.1 及以后独立排期，不阻塞首版。

## 全局约束

- 下文文件路径相对于未来 APS 派生工程。标注“新增”的文件均为计划产物。当前工作区只有方案文档。
- 先保留上游提交、原始数据库及附件备份，验证恢复。新迁移沿 APS 单一 Alembic 历史追加。使用独立测试库，禁止在业务库运行测试和演练。
- 试点配置显式关闭单用户模式，真实组织身份从后端获取。内部用户使用本人有效成员身份，不能以客户端传入的组织或角色作为授权依据。
- 日期为组织本地自然日，系统时间戳按 UTC 保存。首版不支持半天假。组织时区未配置时试点采用 Asia/Shanghai。
- 写操作统一使用 `Idempotency-Key`。一条命令的业务结果、审计、消息及去重记录一次提交。并发与唯一约束测试使用 PostgreSQL。
- 每个任务先写断言，确认测试因缺少目标行为失败，再实现并复测。命令分别在 `backend` 或 `web-platform` 中执行。每项绿色后单独审阅差异，建议使用列出的中文提交信息。

## 五个重点复核场景

| 场景 | 预期行为 | 任务 |
|---|---|---|
| 同一人在两个公司都有身份，旧页面响应晚到 | 新公司页面绝不渲染旧公司的数据 | 1、6 |
| 主管缺失、循环或等于申请人 | 提交失败且草稿仍在，无审批步骤或误发通知 | 2 |
| 两个窗口同时通过和驳回，或浏览器重发相同请求 | 决定只落一次，同键同内容重放可获取首次结果 | 3 |
| 第二级审批人停用 | 进入异常队列，可追溯改派，不跳过审批 | 4 |
| 普通任务、提醒、审批的数字 ID 相同 | 三条记录分别显示，完成任务不改变审批 | 5 |

## 1. 建立真实多人登录环境

修改 `deploy/compose.yaml`、`backend/app/seed.py`、`backend/app/routers/portal.py`。新增 `backend/tests/test_office_identity.py`，使用既有 `backend/tests/conftest.py` 的异步客户端。复用 `backend/app/auth/dependencies.py` 的 `OrganizationContext`。

- [ ] 新增 `test_multiorg_context`。准备甲、乙两个组织，员工在甲为普通成员，在乙为主管。断言未登录访问 `/api/auth/me` 返回 401，切换后成员 ID 变化，访客没有办公权限。验证生产配置下演示账号不会获得演示公告。
- [ ] 运行 `python -m pytest tests/test_office_identity.py -q`。先确认旧配置或旧演示分支无法通过相应断言。
- [ ] API 服务显式传入 `SINGLE_USER_MODE=false`，试点环境关闭演示内容。新建环境的初始化数据增加 `office:apply`、`office:review`、`office:reassign` 权限，存量库由任务 2 迁移。前两项供内部员工、经理使用，实际审批强制核对当前步骤。改派只给授权管理员。沿用现有登录及组织切换接口。
- [ ] 在验收环境执行 `docker compose -f deploy/compose.yaml exec api printenv SINGLE_USER_MODE`，预期输出 false。复跑身份用例及 `python -m pytest tests/test_single_user_mode.py tests/test_organization_authz.py -q`，保留明确启用单用户模式的原测试。
- [ ] 建议提交 `feat(platform): 配置多组织办公身份与权限`。

## 2. 建立申请与审批人快照

新增 `backend/app/models/office.py`、`backend/app/schemas/office.py`、`backend/app/services/office_requests.py`、`backend/app/services/office_commands.py`、`backend/app/routers/office.py` 和 `backend/tests/test_office_requests.py`。修改 `backend/app/models/__init__.py` 和 `backend/app/main.py`。计划迁移文件为 `backend/migrations/versions/20261213_0026_office.py`，实施前核对实际 head。

- [ ] 新增 `test_leave_dates_and_scope`，断言同日成功、逆序日期 422、他人草稿不可见。新增 `test_approval_chain_invalid`，覆盖无主管、自批、主管循环、跨公司和两级模板缺第二人，均为 409 且草稿版本不变。
- [ ] 运行 `python -m pytest tests/test_office_requests.py -q`，确认缺少接口或规则时失败。
- [ ] 按设计建立五张办公表及组织边界约束。用 `python -m alembic heads` 核对前置版本，固定基线应为 `20260831_0025`。创建唯一当前步骤索引、申请人列表索引、审批成员状态索引。为已有环境增加任务 1 的权限数据迁移。
- [ ] 实现 `async resolve_chain(db: AsyncSession, ctx: OrganizationContext, levels: int) -> list[int]`。从组织内 `OrganizationPlacement.manager_membership_id` 逐级读取，只允许一至两级，层数由组织的模板配置决定。默认一级。再实现草稿增改、本人列表、详情和提交接口。返回 `id`、`number`、`status`、`version`、`current_step_id` 和 `allowed_actions`。
- [ ] 提交时原子写入审批人快照、首个待办步骤、消息及审计。状态采用 `draft → processing → approved | rejected`。步骤状态为 `waiting / active / approved / rejected / skipped`。命令唯一键包含组织、成员、动作和请求键，摘要覆盖目标、版本和参数。
- [ ] 在空测试库和已有 APS 样本库分别运行 `python -m alembic upgrade head`，检查只有一个 head，重复升级无额外数据。复跑本项用例及任务 1 的既有用户权限用例。
- [ ] 建议提交 `feat(office): 建立请假申请与顺序审批快照`。

## 3. 实现审批决定与结果消息

新增 `backend/app/services/office_decisions.py`、`backend/app/services/office_messages.py` 和 `backend/tests/test_office_decisions.py`。扩展办公路由和类型，复用 `backend/app/services/audit.py` 中的 `record_audit`。

- [ ] 写 `test_two_step_decision`、`test_reject_and_resubmit`、`test_parallel_decision`、`test_message_failure_rolls_back`。断言一级通过仅激活第二级，空驳回原因返回 422，重提保留来源。并发不同决定仅一次成功，消息写入失败时步骤和审计都不提交。
- [ ] 运行 `python -m pytest tests/test_office_decisions.py -q`，先确认审批行为尚未实现。
- [ ] 实现 `async decide(db: AsyncSession, ctx: OrganizationContext, request_id: int, data: DecisionInput, key: str) -> RequestView`。在同一事务中验证成员、申请可见性及去重键，锁住申请后核验版本、步骤和办理人。对同键同参数返回已存结果，同键不同参数或过期版本返回 409。
- [ ] 更新步骤和申请，按流程写入下一人或申请人的消息。驳回终止后续步骤。实现 `GET /api/office/messages` 及本人已读操作，审计只记业务引用和动作，不复制请假原因。
- [ ] 使用独立 PostgreSQL 会话跑并发用例，复跑全部决定用例。预期一个生效的决定、一条对应审计、每接收人一条结果消息。相同请求重复到达返回首次版本。
- [ ] 建议提交 `feat(office): 实现审批决定与站内通知`。

## 4. 处理组织变更及改派

新增 `backend/app/services/office_reassignment.py`、`backend/tests/test_office_reassignment.py`，扩展办公路由。管理页在任务 6 接入。

- [ ] 新增 `test_inactive_second_reviewer` 和 `test_reassignment_preserves_history`。在第一人通过前停用第二人。预期第一步已办，第二步冻结，正常用户不能代办，管理员可查看异常而看不到请假原因。
- [ ] 运行 `python -m pytest tests/test_office_reassignment.py -q`，确认缺少异常处理时失败。
- [ ] 实现 `async reassign(db: AsyncSession, ctx: OrganizationContext, request_id: int, data: ReassignInput, key: str) -> RequestView`。异常判定为当前步骤成员已失效或失去办理权，保持申请为 `processing`。通过异常筛选查询，改派必须带原因，禁止本人自批或重复审批人。保存旧成员、新成员、操作者及步骤号。
- [ ] 复跑改派用例，核对旧处理人不能再决定，新处理人只获得一个活动步骤。对改派前后审计记录逐项比对。
- [ ] 建议提交 `feat(office): 支持异常审批改派与留痕`。

## 5. 聚合待办，保持业务状态独立

新增 `backend/app/services/office_inbox.py`、`backend/tests/test_office_inbox.py`。扩展办公路由，参考 `backend/app/routers/portal.py`、`work_items.py`、`reminders.py` 既有范围逻辑。旧门户接口保留兼容。

- [ ] 新增 `test_same_id_distinct_sources`、`test_counts_match_pages` 和 `test_mark_read_does_not_approve`。准备来源 ID 相同的三类记录及超过一页的样本。断言已读不改审批，完成工作项后只减少一个个人待办。
- [ ] 运行 `python -m pytest tests/test_office_inbox.py -q`，确认尚无统一查询。
- [ ] 实现 `async list_inbox(db: AsyncSession, ctx: OrganizationContext, query: InboxQuery) -> InboxPage`。先按组织及当前成员分别筛选活动审批、未完成工作项、有效提醒，再按共同字段组合查询。审批使用步骤 ID。按时间倒序、来源类型、来源 ID 排序，游标包含三个值，计数与列表采用相同筛选范围。
- [ ] 返回 `items / total / counts / next_cursor`。每项含 `source_type / source_id / title / href / allowed_actions`。完成工作项使用既有专用接口，审批只能跳详情决定。复跑用例及 `python -m pytest tests/test_portal_dashboard.py tests/test_work_items.py -q`。
- [ ] 建议提交 `feat(inbox): 汇总审批与个人待办`。

## 6. 接入 React 门户与办事页面

新增 `web-platform/src/api/services/officeService.ts`、`src/pages/OfficePage.tsx`、`src/pages/InboxPage.tsx`、`src/pages/MessagesPage.tsx` 及同名测试。修改 `src/app/appRuntime.ts`、`src/app/routes.tsx`、`src/app/App.tsx` 和 `src/pages/PortalPage.tsx`。本项所有 `src` 路径均相对于 `web-platform`。

- [ ] 写 `OfficePage.test.tsx`、`InboxPage.test.tsx`、`MessagesPage.test.tsx`，在 `PortalPage.test.tsx` 中模拟甲公司请求晚于乙公司完成。断言旧数据不可见、反复点击只发一个决定、409 后保留意见、不显示审批勾选框。
- [ ] 运行 `npx vitest run src/pages/OfficePage.test.tsx src/pages/InboxPage.test.tsx src/pages/MessagesPage.test.tsx src/pages/PortalPage.test.tsx`，确认新入口或交互尚未实现。
- [ ] 用现有 API 客户端注入办公服务，接口类型按主方案。新增 `/office`、`/inbox`、`/messages` 为 React 路由，申请详情用 `/office?requestId={id}`。办公页包括草稿、我发起的、已办理、详情及时间线。新门户首页仅使用统一待办结果，避免叠加旧计数。
- [ ] 在 `src/pages/OrganizationPage.test.tsx` 先写管理员改派测试。修改 `src/pages/OrganizationPage.tsx`，通过办公服务查询异常申请编号、步骤、原负责人，并提交改派原因和新负责人。运行 `npx vitest run src/pages/OrganizationPage.test.tsx`，确认管理页不展示请假正文。
- [ ] 切换组织立即清空旧视图，缓存键包含组织和成员，忽略迟到响应。写入成功后刷新详情、列表、角标、消息。展示空态、无权限、网络失败和冲突提示。
- [ ] 复跑页面用例及 `npm run build`。由试点人员在已部署的验收环境以桌面和手机宽度各走一次流程，记录操作人与单号。
- [ ] 建议提交 `feat(web): 接入统一办事门户与待办中心`。

## 7. 验收与切换

新增 `docs/office-pilot-runbook.md`、`backend/tests/test_office_pilot.py`。如有既有数据，再新增 `backend/scripts/import_office_history.py` 与 `backend/tests/test_office_import.py`。发布前更新目标工程 `README.md` 的环境配置、多人启动及回退说明。

- [ ] 写 `test_pilot_end_to_end`，依次切换员工、主管、另一公司成员和管理员验证首版验收表。历史导入另测同名员工、缺失组织、重复批次、未结单及消息数量保持不变。
- [ ] 先针对新场景运行 `python -m pytest tests/test_office_pilot.py -q`，对发现的差异补回归用例。历史迁移默认仅生成核对报告，明确选定已核准批次后才能写入，未结旧单只记录原系统引用。
- [ ] 全部改动收敛后运行 `python -m pytest -q`、`python -m alembic heads`、`npm test`、`npx vitest run`、`npm run lint` 和 `npm run build`。预期无新增失败，迁移单 head。单列未运行或跳过的用例，关键场景必须有可复核的通过记录。
- [ ] 运维在隔离环境模拟切换后新增一张申请、回退页面、恢复备份并复核该单。演练通过后按主方案逐组织开放。由部门负责人签收样例单号、审批轨迹、总量对账和回退记录。
- [ ] 建议提交 `docs(office): 补齐部门试点验收与回退手册`。

**交付证据**　提交版本、数据库版本、测试结果、部署配置核验结果、脱敏单号、迁移差异表、恢复演练和业务签收记录应指向同一候选版本。
