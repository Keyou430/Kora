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

预期多人配置输出 false，审批层数需逐公司在组织管理页面核对，命令仅显示环境默认值，唯一 head 和 current 均为 `20261214_0029`，就绪响应 HTTP 200。自定义端口时同步修改地址。失败就停止开放。员工使用 `/portal`，根路径保留旧门户。维护成员、角色、部门、岗位、直属主管和审批层级请进入 `/organization`。审批层级仅作用于之后提交的申请。切换公司的依据是有效成员身份。一级审批配置员工的直属主管，二级还需配置该主管的主管。审批人员必须在同组织、有效、内部且具备 `office:review`。普通用户和经理具有申请与审批权限，能否操作还取决于当前步骤。管理员通过组织管理中的异常队列改派。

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
