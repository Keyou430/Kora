# Kora V1.0 M1 阻塞问题修复与验收

基线为 `feat/kora-workflow` 的 `b9e7666` 加本次工作区改动。仅使用本机隔离库和合成身份，未启动前端服务、Docker、外部通知或业务部署。以下结果限于 M1，M3 全量测试、双 Sonar 和容量复验未执行。

## 复现与修复

| 复现场景 | 修复前 | 修复后 |
| --- | --- | --- |
| 主管打开待办后，管理员只撤销 `office:apply`，保留 `office:review` | 详情被拒绝，旧审批链和固定模板仍返回 200 并通过 | 两种流程均返回 403，单据版本不变，管理员可在异常队列找到失效任务 |
| 主管领取报修后，员工的主管发生变更。原主管以相同请求键重试领取 | 详情已返回 404，重试仍返回 200 和旧正文 | 重试返回 404，无正文，单据版本不变。有权限时同键重试仍成功 |

[办公路由](../../backend/app/routers/office.py)的审批与面试安排共用双权限检查。[候选人查询](../../backend/app/services/office_flow.py)同步限制新分派及在途任务的办理资格。[节点办理](../../backend/app/services/office_handover.py)重放领取结果时复用原单的实时可见范围，避免返回失效快照。

## 实测结果

| 检查 | 结果 |
| --- | --- |
| [新增回归测试](../../backend/tests/test_office_m1.py) | 修复前 3 失败、2 通过。修复后 5 项全部通过，已计入下行 |
| 后端 | 主流程与权限 68 项、组织隔离和入口 9 项，共 77 项通过。授权声明检查通过 |
| 防重与回滚 | 同键重试只生成一次办理审计和一次结果消息。旧版本重复决定返回 409。PostgreSQL 并发通过与驳回只有一方成功，模拟消息写入失败时审批回滚 |
| 权限与模板 | 未分派人不可办理，跨公司不能读取原单、待办或消息，未声明范围返回 403，员工不能指定模板外的办理人 |
| 前端 | TypeScript 编译、Vite 构建通过。工作台、办事大厅、待办页共 10 项测试通过 |
| Chrome 1440 像素 | 员工检索通用申请，主管在审批抽屉通过 `HX20261217-b4c0243e8e68`，待办清空，已办与本人结果一致 |
| Chrome 390 像素 | 员工提交通用申请，主管填写意见驳回 `HX20261217-eb06d3e015fc`，待办清空，已办与本人结果一致 |

浏览器通过进程内 ASGI 请求访问应用，两个场景均无页面异常和 API 错误。普通审批点击已实测。组合键和非审批链接仅核对了 [InboxPage](../../web-platform/src/pages/InboxPage.tsx) 的点击分支。日志与截图位于仓库外同级目录 `../.build/kora-m1-check/`，未纳入版本控制。

## 16 个入口的实际范围

依据 [系统目录与办理链接](../../backend/app/services/system_workspace.py) 和 [入口测试](../../backend/tests/test_systems.py)。所有入口均受当前组织开关、`systems:read`、`systems:access` 及下表领域权限限制。快捷办理链接另需 `office:apply`。现有工作台按关键词聚合授权工作项、项目、知识，按系统编码读取已导入的连接器记录。表中列出可跳转的内部页面，不代表已接通厂商系统或按原生单据实时汇总。

| 编码 | 领域 | 领域权限 | 现有入口与限制 |
| --- | --- | --- | --- |
| `oa` | OA | `office:apply` | 办事大厅，18 类申请共用入口 |
| `supervision` | 督办 | `work_items:read` | 我的待办、督办跟踪 |
| `hr` | 人事 | `org:read` | 组织管理、人事变动 |
| `recruit` | 招聘 | `projects:read` | 项目协作、招聘管理 |
| `training` | 培训 | `knowledge:read` | 知识文档、培训管理 |
| `care` | 员工关怀 | `knowledge:read` | 知识文档、关怀活动 |
| `crm` | CRM | `projects:read` | 项目协作，未提供独立销售台账 |
| `erp` | ERP | `work_items:read` | 我的待办、采购与入库 |
| `ticket` | 售后工单 | `work_items:read` | 我的待办，未提供独立售后台账 |
| `supply-chain` | 供应链生产 | `projects:read` | 项目协作、采购与入库 |
| `finance` | 财务 | `office:apply` | 办事大厅、报销明细、业务台账，无真实付款 |
| `fixed-assets` | 固定资产 | `office:apply` | 办事大厅、业务台账，可办资产借用 |
| `property` | 厂区物业 | `office:apply` | 办事大厅、业务台账，未提供独立物业台账 |
| `repair` | 报修 | `office:apply` | 办事大厅、业务台账，可办报修 |
| `data-hub` | 数据中台 | `portal:read` | 工作台、数据概览 |
| `party` | 党建风控 | `knowledge:read` | 知识文档，未提供独立风控审批台账 |

## 复验方式

按[本地验证手册](../office-pilot-runbook.md)准备独立测试副本和环境变量，保留目录结构。在 `backend` 下执行以下命令。并发用例需设置指向隔离 PostgreSQL 测试库的 `OFFICE_TEST_POSTGRES_URL`，缺失时会跳过。

```powershell
python scripts/check_access.py
python -m pytest -q -ra tests/test_office_m1.py tests/test_office_decisions.py tests/test_office_flow_handover.py tests/test_access_policy.py tests/test_office_reassignment.py tests/test_office_inbox.py tests/test_office_joint_review.py tests/test_office_flow_rules.py tests/test_office_requests.py tests/test_office_p4.py tests/test_office_identity.py tests/test_access_checks.py
python -m pytest -q -ra tests/test_office_pilot.py tests/test_systems.py tests/test_office_p2.py::test_company_switch_never_exposes_preview_export_or_metrics
```

在 `web-platform` 下执行 `npm run build` 和 `npx vitest run src/pages/OfficePage.test.tsx src/pages/InboxPage.test.tsx src/pages/PortalPage.test.tsx --maxWorkers=2`。浏览器复验使用管理员发布的通用申请单主管模板，分别在两个宽度按上表复演，核对同一单号和状态。
