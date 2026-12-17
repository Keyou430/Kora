# Kora 权限与子系统接入

## 本地启动与升级

在隔离的开发库使用 Python 3.12、PostgreSQL 和 pgvector。按 [本地验证手册](office-pilot-runbook.md#隔离验证) 安装依赖，配置独立数据库和密钥，不要把密钥写入仓库。

1. 进入 `backend`，设置 `DATABASE_URL`、`ADMIN_PASSWORD`、`JWT_SECRET_KEY` 和 `RAG_QUERY_AUDIT_HMAC_KEY`。多人模式为默认值。已有环境请核对并覆盖 `SINGLE_USER_MODE=false`、`ACCESS_TOKEN_EXPIRE_MINUTES=15` 和 `REFRESH_TOKEN_EXPIRE_DAYS=7`。环境变量优先于应用默认值。旧令牌沿用签发时的到期时间。
2. 运行 `python -m alembic upgrade head` 和 `python seed.py`。权限迁移增加三张组织级配置表，连接器迁移增加版本和记录两张表，初始化脚本补齐角色、权限码和默认关联。已有角色的基础关联会按标准矩阵同步，升级前先保存并核对自定义授权。组织级覆盖项独立保存，重复初始化不会清除覆盖项。
3. 使用 `python -m alembic current` 确认版本为 `20261216_0034`，运行 `python -m alembic check` 检查模型差异。回退前迁出组织授权、分配明细和系统开关。存在配置时降级会被阻止，避免意外恢复默认授权。
4. 后端本地命令为 `python -m uvicorn app.main:app --host 127.0.0.1`，前端在 `web-platform` 执行 `npm ci` 后按现有开发流程访问 `/portal`。本次没有启动前端服务或使用真实业务数据。

## 授权边界

先校验 JWT、当前用户和组织成员身份，再检查功能权限及数据范围。权限按当前请求重新解析，不把角色授权固化到 Token。令牌刷新时旧 Refresh Token 作废。角色停用业务访问后仍能确认身份或切换至其他有权访问的组织。

| 角色 | 默认范围 | 管理能力 |
| --- | --- | --- |
| admin | 本组织 | 在当前组织修改经理和员工权限、范围、流程及系统开关 |
| org_admin | 本组织 | 查看权限矩阵，维护本组织普通成员、流程和入口，不能授予管理员身份 |
| manager | 当前有效部门 | 读取本部门成员和获准业务数据。未任职或部门停用时没有部门数据 |
| user | 本人 | 本人数据、明确授权的资源及分派到本人的任务 |
| guest | 本人 | 受限的访客授权，无系统入口管理权限 |

平台管理员也受当前组织约束。部门按任职所在部门精确匹配，不自动扩展到上级、子部门或其他分公司。个人和部门限制适用于成员清单、人员详情、组织人员及任职、审计、知识运营等成员归属数据。组织结构名称属于共享目录。个人任务继续执行本人条件，审批依赖节点资格，项目依赖成员关系，知识依赖所有权、明确共享或组织内可见性。调整为组织范围不会代替这些资源授权。选择 `DENY` 后拒绝业务请求。

在 `/access` 选择当前组织的角色，调整可分配权限和范围。GET `/api/access/matrix` 返回角色、权限和版本。PUT `/api/access/matrix/{role}` 要求完整权限码集合、范围和当前版本。版本冲突返回 409，应刷新后重新核对。固定权限不能增删，管理员和访客不能在线改写。成功变更在同一事务内记录审计。权限变动后，已打开页面应刷新导航。

## 新业务接入

- 在 `backend/app/auth/route_scope.py` 按 HTTP 方法和精确路径模板声明资源类别。禁止使用目录通配符。所有业务路由必须依赖当前组织上下文，功能操作使用 `require_permission`。漏声明或漏组织授权时请求会在进入处理函数之前收到 403，并产生拒绝日志。
- 在查询阶段应用 `backend/app/auth/data_scope.py` 的 `member_filter` 或 `actor_filter`，同时限制组织与归属成员。列表与总数共用条件，详情和写入前也要验证范围。无声明的路由不能访问，声明本身不会自动推断业务表的归属字段。
- 专属资源仍需调用对应授权仓库。办理人候选查询复用 `membership_permission`，避免给已撤权成员分派流程。新增路由需补正向、无权限、跨组织、跨部门和错误参数测试。

## 子系统入口

`/systems` 统一提供 OA、督办、人事、招聘、培训、员工关怀、CRM、ERP、售后工单、供应链、财务、固定资产、物业、报修、数据中台和党建风控共 16 个领域入口。各入口使用平台现有获授权的数据按领域词聚合，未接外部厂商系统或外部单点登录。关键词匹配可能漏掉未包含领域词的记录。[标准连接器](Kora-Agent工具与连接器.md)导入的业务记录按系统编号查询，无需匹配关键词。

| 操作 | 接口 | 校验 |
| --- | --- | --- |
| 获取可用目录 | GET /api/systems | 组织开关和对应权限 |
| 打开并记录审计 | POST /api/systems/{code}/open | 再次校验权限与开关 |
| 读取领域工作台 | GET /api/systems/{code}/workspace | 按数据源分别检查业务权限和资源范围 |
| 配置入口 | GET /api/systems/manage、PUT /api/systems/{code} | 仅限获准管理员，开关限定当前组织 |

OA、督办、人事、财务工作台还按[固定单据类型](验收/Kora-V1-M2.md)查询业务中心，不依赖关键词。内部成员需同时具备 `office:apply` 和入口权限。可选字段 `office_requests` 返回授权总数和最近 5 条摘要。只有 `can_view` 为真才提供原单入口，读取原单时再次校验权限。

关闭入口只影响该领域的工作台，独立业务接口仍按各自的权限授权。要撤销业务访问，需要同时调整对应角色权限。

## 验证

- 后端在隔离目录配置专用 `OFFICE_TEST_POSTGRES_URL` 后运行 `python -m pytest -q -ra`。采集 SQLAlchemy 异步查询覆盖率时使用 `python -m coverage run --concurrency=greenlet --source=app,scripts,migrations -m pytest -q -ra`，再执行 `python -m coverage xml -o coverage.xml`。核心用例见 `test_access_policy.py`、`test_phase1_2_identity_permissions.py` 和 `test_systems.py`。
- 前端运行 `npm test`、`npm run test:coverage`、`npm run lint`、`npm run build`。在仓库根目录使用 `sonar-project.properties` 复扫，覆盖率报告路径须相对扫描根目录。
