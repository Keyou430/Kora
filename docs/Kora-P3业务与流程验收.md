# Kora P3 业务与流程验收

## 范围与入口

面向同一企业内的多组织办公。使用现有 JWT、组织成员权限与管理员固定模板，不增加权限码。公共流程仍以已发布版本为准。新增的业务接口在 `backend/app/auth/route_scope.py` 显式声明，路径前缀为 `/api/office`。

| 入口 | 业务规则 | 建议验收 |
|---|---|---|
| `/assistant` | 本地指令识别，支持请假、报销、通用事项。按当前组织和成员保存待补字段，补充和确认时都复核工具权限。 | 输入“申请报销”，依次补充“交通”“12.30元”“客户走访”。核对金额和路线，手动确认。更换组织后原会话不可续用。 |
| `/services?tab=purchase` | 库存以已完成验收的采购订单作为批次。组织管理员登记出库、供应商退货、盘点和预警线。 | 验收 8 箱，出库 5 箱后可用 3 箱。将实盘数量校正为 4 箱，退货 2 箱，预警线设为 2 箱，检查流水和预警。 |
| `/services?tab=recruit` | 人才库只列出本人或有原单详情权限的申请。面试节点的当前审批人可登记或调整面试时间与地点，发送站内通知。 | 按姓名、编号、岗位、履历关键词搜索。员工仅查看自己有权读取的记录，非面试节点不能修改安排。 |
| `/services?tab=training` | 管理员创建课程、讲师、开班日期与容量。员工使用计划报名，沿用审批、签到和考核。档案列出可见成绩与评价。 | 检查日期、重复报名、满员保护与驳回释放。保留不关联开班计划的原有自由报名入口，不能占用计划席位或修改课程。 |
| `/organization` | 采购审批支持数量下限，与原部门条件共同生效。保留至少一个无条件审批和所有后续必经动作。 | 管理员分别用低于和等于阈值的数量试算，员工提交按数据库中的实际数量重新选路。 |
| `/services?tab=monitor` | 本组织管理员查看活动节点、经办人、期限和超时摘要。具备改派权限的管理员可按模板指定的代理人办理单人审批委托，填写原因并记录审计。 | 检查委托前后待办和原办理人的读取权。管理视图不自动授予正文权限。 |
| `/services?tab=center` | 查看上下游关联单据，按编号、业务类型、进度和日期过滤已提交单据，选择按类型或进度汇总，导出 CSV。 | 源单和关联端都要通过详情权限检查。用不同成员核对同一筛选条件下的查询和导出。 |

## 数据与并发

- `POST /assistant/preview` 对未完成指令返回 `clarify`、`context_id` 和下一字段。补充内容与上下文合计最多 500 个字符。每轮成功后消费旧上下文。未确认预览和补充会话的有效期均为 10 分钟。本人下次预览和现有到期提醒任务都会清理过期内容。系统停用提醒任务且用户不再访问时，过期数据会延后清理。已确认记录只留申请引用用于幂等重放。
- `GET /stock` 返回逐批可用余额，`GET /stock/{request_id}/history` 返回批次流水。原累计验收接口保持原口径。写入 `POST /stock` 要求幂等键和说明，按原采购申请锁定批次后读取最新余额。盘点需要带原可用量，变化时返回 409。退货总数不得超过原始验收数量，余额不能为负。预警线按批次设置，未连接仓储或外部供应商。
- `GET /courses` 查询本组织课程和未过期开班计划。管理员使用 `POST /courses` 和 `POST /training-plans` 发布。关联报名时锁计划行，查询审批中与已审核记录。`GET /records/training` 和 `GET /records/candidate` 复用原单可见范围。面试安排使用 `POST /requests/{request_id}/interview`，时间必须包含时区并晚于当前时间。
- `GET /monitor` 只返回当前组织的节点摘要。`POST /requests/{request_id}/delegate` 仅接受版本、任务编号与原因。委托在当前流程实例内生效，不改变已发布模板。员工、多人会签和项目交接不能自行指定代理。超时升级沿用到期提醒任务，按任务和日期去重，升级接收人须保有管理员资格。超时不会自动通过、变更审批人或发送外部通知。
- `GET /reports` 和 `GET /reports/export` 共用可见范围与聚合。时间按北京时间自然日两端包含。报表只开放固定分组和筛选，不接受任意 SQL 或自定义脚本。关联单据按前序单、招聘需求或录用记录建立直接关系。

## 本地验证

按 [P1 环境准备](Kora-P1业务与权限验收.md#本地复验) 建立独立的 PostgreSQL 及 pgvector 迁移库与测试库。在后端目录执行 `python -m alembic upgrade head`、`python seed.py`、`python -m alembic check`。版本 `20261216_0035` 增加库存流水，`20261216_0036` 增加课程和开班计划。回退前必须备份和核对新增业务数据，禁止在有业务数据时直接降级删除新增表。

在隔离副本中清除初始化使用的 `ADMIN_PASSWORD` 和 `DATABASE_URL`，配置独立测试密钥及 `OFFICE_TEST_POSTGRES_URL`，运行以下命令。

```text
python scripts/check_access.py
python -m pytest -q -ra tests/test_office_p3.py tests/test_office_scale.py tests/test_access_checks.py tests/test_benchmark_office_extended.py
python -m pytest -q -ra
python scripts/benchmark_office_extended.py --count 24 --concurrency 60 --pool 15
```

基准工具只允许本机 `test_kora`，创建独立随机 schema，在结束时清理。需要已安装开发测试依赖。每轮交错提交招聘需求、应聘、培训、关怀、采购，另核对录用关联入职。每类流程 P95 包含多个顺序请求，单次请求的 P95 单独统计。取连接前时间包含路由、鉴权与排队，各分位数不可直接相加。测试内单进程的结果不能直接用于估算部署容量。

在前端目录执行 `npm run build`、`npx eslint src tests --max-warnings=0`、`npm test` 和 `npm run test:coverage -- --maxWorkers=2`。浏览器核验使用构建产物、进程内 ASGI 与合成数据。全程不连接生产服务。
