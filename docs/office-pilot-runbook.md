# 衡序统一办公 · 部门试点操作手册

本册用于企业内部试点。先验证独立环境，再由运维与部门负责人共同决定是否开放。APS 基线为 `60b0347`，HR `23598ef` 只提供流程与字段参考。采用 APS 身份体系。现有八类申请共用审批和站内消息。[统一集成与验收](Kora-统一集成与验收.md) 说明新接口、业务边界和本地验证方法。半天假、跨系统登录和历史导入未纳入本轮。外部通知默认关闭，未执行实际发送。

## 1. 发布准备

1. 记录候选提交、前端资源摘要、现网镜像摘要、数据库版本和切换时间。冻结变更，备份数据库、附件卷 `backend_uploads` 与部署配置。在空的隔离库验证能恢复后再继续。备份与密钥分开保管。
2. 使用独立试点实例及数据库，只配置获准的组织和人员。默认角色权限在全库生效，当前没有按组织开放的独立开关。未获批准的组织不得共用这个实例。每次启动 API 会执行迁移和 `seed.py`，需预先比对自定义角色授权。
3. 在仓库的 `deploy` 目录使用 Docker Engine 和 Compose v2。首次配置执行 `cp -n .env.example .env`。用环境管理工具填写下表，避免将环境文件、备份或真实请假内容提交到 Git。

| 项目 | 试点设置 |
|---|---|
| APP_ENV、SINGLE_USER_MODE | 使用 container。Compose 的 api 已设 false，直接运行 Python 时也要显式关闭单用户模式 |
| POSTGRES_DB、POSTGRES_USER、POSTGRES_PASSWORD | 独立数据库，使用可放入连接 URL 的随机口令。Compose 提供带 pgvector 的数据库 |
| JWT_SECRET_KEY、ADMIN_PASSWORD、RAG_QUERY_AUDIT_HMAC_KEY | 分别生成随机值，替换模板所有默认值。已存在用户的密码通过账号管理维护 |
| OFFICE_APPROVAL_LEVELS | 组织管理中保存的层级优先，未保存时读取环境配置，缺省一级。在启动环境导出 `export OFFICE_APPROVAL_LEVELS='{"12":2}'` 表示组织 12 两级。按实际组织编号替换 |
| RAG_EMBEDDING_ENABLED、FEATURE_EXTERNAL_GUESTS | 此次 container 试点均为 false，无需启用 Hermes。上游 staging 和 production 配置另有强制要求 |

```sh
# 在 deploy 执行。启动前确认连接目标和备份
docker compose --env-file .env config --quiet
sh scripts/up.sh
docker compose exec api printenv SINGLE_USER_MODE
docker compose exec api python -c 'from app.config import get_settings as s; print(s().office_approval_levels)'
docker compose exec api python -m alembic heads
docker compose exec api python -m alembic current
curl -fsS http://127.0.0.1:8080/ready
```

预期多人配置输出 false，审批层数需逐公司在组织管理页面核对，命令仅显示环境默认值，唯一 head 和 current 均为 `20261216_0034`，就绪响应 HTTP 200。自定义端口时同步修改地址。失败就停止开放。员工使用 `/portal`，根路径保留旧门户。维护成员、角色、部门、岗位、直属主管和审批层级请进入 `/organization`。审批层级仅作用于之后提交的申请。切换公司的依据是有效成员身份。一级审批配置员工的直属主管，二级还需配置该主管的主管。审批人员必须在同组织、有效、内部且具备 `office:review`。普通用户和经理具有申请与审批权限，能否操作还取决于当前步骤。管理员通过组织管理中的异常队列改派。

## 公共流程与本地复验

### 管理员办理指南

1. 在 `/organization` 展开流程模板配置。只有当前组织具备 `org:admin` 权限的管理员可以维护模板。选择业务类型，再选全公司或具体部门。部门版本优先。主管和上级主管取自发起人在本公司的汇报关系。
2. 对照业务必经动作配置节点。按序办理需要明确成员顺序。全员审批中任一人驳回即结束。或签按第一份有效决定结束，任一人执行要先领取。三人两票达到两票通过，剩余票数不足时驳回。抄送只有摘要。金额按分比较，边界包含本数。
3. 试算实际发起人和金额。确认默认路径、处理人、返工目标和时限。保存草稿不会更改线上版本。提交草稿和发布分别校验草稿摘要与已发布版本，冲突时先保留本地修改并核对最新版本。发布后从新申请核对路径。停用阻止本范围新单走旧规则。回退请复制曾发布的有效版本，试算并重新发布。
4. 员工从 `/inbox` 或业务页进入。异常队列只显示改派所需摘要。管理员同时具备 `office:reassign` 才能按原节点资格改派未办任务。无合格替代人员时先修复成员、部门或汇报关系。超时催办不产生表决。
5. 报告办理人需有 `pipeline:read`、`decisions:read`、`decisions:decide`，项目办理人需有 `projects:read`、`work_items:write`，并保留办公入口的 `office:apply`。模板不授予整个私有项目的读取权。用印通过仅表示审批通过，待签和签章回执分别核验。

### 新增多人业务的接入约定

| 环节 | 必须实现的约束 |
|---|---|
| 定义 | 在 `schemas/office_flow.py` 注册业务、动作、必经顺序及允许的返工目标。在 `services/office_flow.py` 定义当前组织的角色、部门、权限及自审约束。 |
| 发起 | 使用 `chosen` 解析服务端业务数据。办公申请通过 `/api/office/requests/{id}/route` 预览并回传路径摘要。业务记录和 `flow_actions.start` 在同一事务绑定组织、业务、记录和产物版本。 |
| 执行 | 先锁业务记录，再锁实例。使用身份、节点任务编号、版本和幂等键校验请求。调用 `apply` 复核资格、当前轮次和动作。只有业务必经节点完成才更新业务状态、台账或生成下一版。 |
| 可见性 | 在列表、待办、搜索、消息和旧接口执行同样的组织与成员检查。复用 `FlowTimeline` 和 `TaskControls`。失效节点进入异常改派，撤回已过期的通知。 |
| 验收 | 覆盖旧入口、跨组织、人员失效、并发、重复请求、返工旧轮次、版本替换及终审副作用。保留旧单快照，暂停写入后再考虑恢复。 |

### 隔离验证

- 后端目录使用独立虚拟环境和本机 PostgreSQL。通过环境提供 `DATABASE_URL`、`JWT_SECRET_KEY`、`RAG_QUERY_AUDIT_HMAC_KEY`、`ADMIN_PASSWORD`，关闭单用户模式、外部通知与模型。并发测试另设独立 `OFFICE_TEST_POSTGRES_URL`。仅在隔离库执行迁移。检查 `python -m alembic heads` 和 `python -m alembic current`。
- 从 `backend` 运行 `python -m app.workers.office_notifications --dry-run` 只读汇总渠道和跳过原因。实发需要分别核验飞书、钉钉、邮件授权与收件确认。
- 压测另建本机空库，库名为 `kora_office_benchmark` 或带小写字母数字后缀的 `kora_office_benchmark_名称`。设置对应 `PGHOST`、`PGPORT`、`PGUSER`、`PGPASSWORD`、`KORA_BENCH_DB` 和不少于 30 分钟的测试令牌有效期。执行 `python scripts/benchmark_office.py --profile pilot --seed 42 --template --report office-perf.json`。每次换新库。省略 `--template` 可测旧流程。脚本以进程内 ASGI 调用真实接口，耗时不含外部网络。
- 上述 `--template` 只让新增申请按固定模板办理，原有 1 万条待办保留旧审批步骤。要观察存量全部使用模板的压力，在另一空库执行 `python scripts/benchmark_office.py --profile pilot --seed 42 --template --template-backlog --concurrencies 60 --report office-template60.json`。该场景把存量单据分配给同一主管下的 497 名合成员工，按已发布的请假模板生成流程实例与任务，不重复创建审批步骤。
- `DATABASE_POOL_SIZE` 可选，设为正整数时限制单个 PostgreSQL 应用进程的连接数，禁用额外溢出连接。留空请直接移除该变量，沿用 SQLAlchemy 默认行为。SQLite 不使用此配置。所有进程的上限之和需为迁移、监测、后台作业及其他应用留出连接余量。更改后需重新启动对应测试进程。
- 复测 30 并发时先不设置连接池变量，使用 `--concurrencies 30` 和单独的报告路径。再换新空库，只在本次测试进程设置 `DATABASE_POOL_SIZE=30`，按相同参数运行。报告中的 `pool_size` 为常驻池大小，默认情况下还可能有临时连接。30 只用于本机对照，实际环境必须按进程数和连接预算重新测算。
- 复验多进程时先取消单进程变量 `DATABASE_POOL_SIZE`，设置 `DATABASE_CONNECTION_BUDGET=15`。从 `backend` 运行 `python scripts/benchmark_office.py --seed 42 --template --template-backlog --processes 5 --concurrencies 60 --report office-process60.json`。另建空库，用相同参数增加 `--mixed-backlog` 并修改报告名。每轮默认预热 60 秒、计时 300 秒。四种申请各保留 2500 条，`approved_by_kind` 包括预热，接口指标只计正式窗口。短测另加 `--projects 0 --warmup-seconds 8 --duration-seconds 30`，不得当成长测。
- 脚本把 `--processes` 写入子进程的 `WEB_CONCURRENCY`。普通应用使用总预算时，`WEB_CONCURRENCY` 必须与实际进程数一致，避免再用不一致的启动参数覆盖。单进程上限为总预算除以进程数向下取整，溢出连接为零。独立监测连接、后台进程及其他应用实例须另计。两种连接变量都不设时保留原有默认行为。恢复旧配置时取消总预算并恢复原进程数和原单进程池设置。
- `pool_peak` 是监测连接在本库采样到的其他客户端峰值，`mean_idle_in_transaction` 是已开启事务但等待客户端的平均连接数。每个请求所有借出至归还区间累计后计算 `connection_hold_p95_ms`，与 SQL 时间重叠。多进程只报告全库锁采样，单接口的 `observed_lock_waits` 留空。不要把空值计作零次等待。
- 按上一轮单进程复验口径，使用两个全新空库，在同一主机上顺序运行 `--template --template-backlog --seed 42 --concurrencies 30` 和 `--template --template-backlog --seed 42 --concurrencies 60`，两轮都给测试进程设置 `DATABASE_POOL_SIZE=30`。每轮保持默认预热 60 秒、计时 300 秒。先核对 `timing_samples` 等于该接口的请求数，再看延迟。
- `pre_checkout_p95_ms` 从请求发出计到第一次取得数据库连接，包含路由和排队。`sql_p95_ms` 为单次请求中各游标执行的累计墙钟时间，包含驱动等待和协程恢复。`other_p95_ms` 为每次请求扣除前两段的剩余时间。三段分别取分位数，不可直接相加。`loop_lag_p95_ms` 用 50 毫秒定时器观测调度延迟。`app_cpu_seconds` 包含同进程的压测客户端，不含独立的 PostgreSQL 进程。
- 在 `backend` 使用专用的 `OFFICE_TEST_POSTGRES_URL` 运行 `python -m pytest -q -ra tests/test_office_scale.py tests/test_office_inbox.py tests/test_office_requests.py tests/test_office_joint_review.py tests/test_office_benchmark.py`。规模回归在独立模式下创建合成组织和部门，检查模板选路、在途版本、分页与跨公司权限。未提供测试库时 PostgreSQL 用例会跳过，跳过不能计为通过。
- 比较耗时前先检查每个接口的 `error_rate`、各步骤的请求数以及报告末尾的核对字段。模板积压场景应保留 `active_tasks=10000` 和 `remaining_inbox=10000`，新增的 `unfinished_new_requests` 与 `new_active_tasks` 均为 0。只看到中间进度文件或命令异常退出时不能认定通过。
- 浏览器演练需已安装 Chrome、Playwright 和前端构建文件。将后端与其 tests 目录加入 `PYTHONPATH`。每个视口分别创建名为 `pilot_drill` 加独立后缀的空库，配置 `DATABASE_URL` 并升级到 head。设置 `CHROME_PATH`、`KORA_DRILL_OUTPUT` 和 `TEST_WIDTH` 为 390 或 1440，执行 `python tests/office_browser_drill.py`。两个视口都应打印 `PASS flow`。
- 备份恢复以 `pg_dump -Fc` 和 `pg_restore --exit-on-error` 创建新副本，核对申请、步骤、模板、实例、成员任务、消息、项目关联、决定和预算。新旧表结构比较时仅排除新增字段。相同版本按全字段排序计算摘要。存在新流程记录时禁止用降级删除实例。

## 2. 上线前验证

后端在 `backend` 使用 Python 3.12 虚拟环境，安装 `python -m pip install -r requirements-dev.txt`。注入独立的 `OFFICE_TEST_POSTGRES_URL`，使用 `postgresql+asyncpg` 驱动。并发测试会创建及清理随机 schema。所有自动化只允许在独立测试环境执行。前端在 `web-platform` 使用与仓库工具链兼容的 Node.js 和 npm。

```sh
cd backend
python -m pytest tests/test_office_pilot.py -q
python -m pytest -q -ra
python -m alembic heads
cd ../web-platform
npm ci
npm test
npx vitest run
npm run lint
npm run build
```

先记录基线和候选版本的差异。测试跳过必须逐项说明，尤其不得把 PostgreSQL 并发跳过记为通过。人工走查使用两名独立登录者，在桌面和手机各执行一遍，并记录单号。

| 经办人 | 操作与判定 |
|---|---|
| 员工 | 同日请假可提交。反向日期应拒绝。缺失或循环主管应保留草稿，不能产生步骤及消息 |
| 主管 | 工作台和待办中心各显示同一张申请一次。已读消息不办结。双击与并发相反决定仅一个生效，冲突后核对版本 |
| 二级主管 | 仅在上一级通过后出现待办。驳回必须有意见。员工重提创建关联新单 |
| 跨公司成员 | 切换后列表与角标更新，旧单深链接不可见。检查旧请求迟到时仍不显示原公司内容 |
| 管理员 | 停用下一级后在异常队列核对编号，指定合格替代人并填原因。管理员看不到正文。审计保留原负责人和新负责人 |
| 运维 | 比对三类待办及消息，演练普通任务与审批同号。对照审批流水、审计、失败事务和恢复结果，记录目标并发与 P95 |

## 3. 切换与回退

记录切换时间 T0，核对新旧系统在办清单并为每单指定唯一办理系统。无历史源时记录未提供，禁止推断为零。若另有历史数据，暂停历史写入，先按来源、组织、原始员工编号和原单号核对。重名、缺组织、未结单或重复批次均单列，未结旧单保留原系统引用。未完成专项导入测试与批次审批前不得导入。

出现跨公司可见、重复决定或审计缺失时立即暂停入口及写请求。纯页面问题切回已验证的旧静态资源，保留新版数据库。旧页面无法处理新申请时保持暂停，恢复兼容页面后再办。数据问题保留 T0 后的完整备份与流水，禁止直接降级删除办公表。以下命令在已设置 PostgreSQL 客户端连接环境的管理机执行，数据库名由运维填写，恢复目标必须为空且与业务库物理隔离。

```sh
# T0 和暂停写入后各执行一次，使用不同文件名
pg_dump -Fc -d "${SOURCE_DB:?}" -f "${SNAPSHOT:?}"
# 切换到隔离恢复环境，再恢复到全新库
createdb "${RESTORE_DB:?}"
pg_restore --exit-on-error --no-owner -d "$RESTORE_DB" "$SNAPSHOT"
```

旧快照先在隔离库升级到相同结构，再分别对照 T0、暂停写入时及恢复后的结果。用后两者确认新增单据未丢失。按组织核对成员数量、附件数量及摘要。以下 SQL 按组织、单号和步骤比对，另按组织核对消息、命令及审计。不要在报告中复制请假正文。

```sql
SELECT r.organization_id, r.number, r.status, r.version, r.applicant_id,
       s.step_order, s.reviewer_id, s.status, s.decided_at
FROM office_requests r LEFT JOIN office_approval_steps s
 ON s.organization_id=r.organization_id AND s.request_id=r.id
ORDER BY r.organization_id,r.number,s.step_order;
SELECT organization_id, count(*) FROM office_messages GROUP BY 1;
SELECT organization_id, action, count(*) FROM office_commands GROUP BY 1,2;
SELECT organization_id, action, count(*) FROM audit_events
 WHERE action LIKE 'office.%' GROUP BY 1,2;
```

差异必须逐单说明。优先保留切换后已验证的新库。若需重建，先在隔离库核准每张新增及变更单据的移交方案，确认步骤、消息、编号和审计一致后才恢复唯一写入口。试点负责人连续五个工作日核对无关键差异，再审批扩面。

## 4. 业务签收记录

每个组织单独填写，以下空白项均为待验收。机器测试不代签。

| 记录 | 填写内容 |
|---|---|
| 候选版本 | 提交、镜像、迁移版本、组织、容器配置核验人及时间 |
| 业务走查 | 员工、主管、替代审批人、管理员、终端宽度、脱敏单号与办理轨迹 |
| 对账 | 来源数、目标数、差异数、附件摘要、未结单归属、处理人 |
| 回退 | T0、暂停时间、旧页面版本、恢复库编号、差异处置、恢复耗时 |
| 放行 | 部门负责人、运维、日期、结论、下一次复核时间 |
