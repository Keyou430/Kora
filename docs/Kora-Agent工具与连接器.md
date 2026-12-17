# Kora Agent 工具授权和标准连接器

## 本地运行

沿用 [权限与子系统接入](Kora-权限与子系统接入.md) 的 Python 3.12、PostgreSQL、pgvector 及环境变量配置。使用独立开发库，在 backend 执行 `python -m alembic upgrade head`、`python seed.py`、`python -m alembic check`。已有组织升级前请核对授权矩阵，初始化会同步默认角色。当前版本 `20261216_0034` 增加连接器状态及业务记录表。已有同步状态时禁止直接降级。

本地接口服务可按接入手册启动。Web 端进入 `/systems`，打开对应工作台，在“管理同步”中粘贴 JSON、预览并确认替换。普通成员只能查看授权记录。系统间同步也可以直接使用下面的 HTTP 接口。所有请求使用当前组织的 Access Token，凭据从环境读取。

## Agent 工具约束

平台自有工具统一调用 `backend/app/services/agent_tools.py`。调用者身份和组织来自 FastAPI 依赖，拒绝未知工具及 DENY。基础权限为 `chat:use`。额外要求如下。

| 操作 | 所需权限 | 资源限制 |
| --- | --- | --- |
| 知识检索、设置知识范围 | knowledge:read | 仍执行条目共享和可见性规则，可随时关闭检索 |
| 协作链接预览及读取 | knowledge:read | 原有链接策略及飞书资源授权继续生效 |
| 记忆、技能 | memory:read、skills:read 分别校验 | 无权时跳过对应上下文 |
| 定时任务草稿 | pipeline:write | 请求立即执行意图时另需 pipeline:run，仍需用户在原流程中确认 |
| 上游运行单次放行 | chat:route | 仅本人的当前运行，拒绝操作保留 |
| 工作台摘要 | systems:read、systems:access 和对应领域权限 | 入口启用，按工作台各数据源分别过滤 |

在办公导航的“会话”（`/chat`）中输入 `/工作台 crm` 或 `/工作台 finance`。明确的单行指令由平台直接回复，不调用模型，不写入上游会话历史。工作项、项目、知识按当前展示量计数，各自最多 250 条。OA、督办、人事、财务还可返回[授权业务单据总数](验收/Kora-V1-M2.md)，含本人草稿，不受 5 条预览上限影响。没有办公权限时省略单据数。记录明细、外部账号和成员映射均不会发送给模型。办公辅助不解析该指令。授权判定使用 `agent.tool.authorize` 审计，记录工具名、会话和结果，自动记忆及技能按原上下文策略筛选。

仅覆盖平台拥有的调用点。上游模型服务的内部执行没有逐工具回调，生产接入时应限制上游持有的业务凭据。撤权后会阻止新的知识检索并隐藏引用元数据，历史对话正文仍由原会话服务保存。

## 连接器契约

首版采用管理员推送全量快照。16 个系统共用一套契约。内置工作项、项目、知识仍按原资源规则读取，新增的同步记录单独展示。当前没有启动厂商定时拉取、实时推送或外部单点登录。

- `GET /api/systems/{code}/connector` 返回当前组织该系统的版本号和总记录数。未同步时两项均为 0。
- `PUT /api/systems/{code}/connector` 校验快照并原子替换。以上两个接口均需 systems:manage、系统读取和访问权限以及领域权限。
- `GET /api/systems/{code}/workspace` 的 records 数组只包含当前范围内的 external_id、title、status，按编号排序。个人仅看本人，部门按有效任职匹配，组织管理员受当前组织约束。失效成员的记录不展示。

示例为虚构数据。请将 membership_id 换成当前组织有效内部成员编号，不能使用用户编号替代。

```json
{
  "version": 1,
  "identities": [{"subject": "sales-A", "membership_id": 42}],
  "records": [
    {"external_id": "opportunity-17", "subject": "sales-A", "title": "年度续签", "status": "跟进中"}
  ]
}
```

每次最多 500 条记录和 500 项一一对应的成员映射。外部键支持 ASCII 字母、数字、点、下划线、冒号及短横线，首字符为字母或数字，最长 96 字符。映射只用于当次解析，下一版需重新提供。同步按组织和系统独立递增。旧版本或同版本不同内容返回 409，相同规范化报文重试返回 replayed=true，不重写数据和审计。数组顺序属于报文内容。不同版本并发冲突后请先读取状态，核对后再提交。

全量替换会删除上一版未出现的记录。先在来源系统保留旧快照，回滚时以更高版本重新提交。清空需要显式传入 `{"version":2,"identities":[],"records":[],"clear":true}`。关闭入口保留原记录。拒绝未知字段、越组织或失效成员、重复键和未映射记录。成功同步以 connector.sync 记录版本和数量。

## 回归验证

- 在独立测试目录运行 `python -m pytest -q tests/test_agent_connectors.py tests/test_systems.py tests/test_access_policy.py tests/test_chat_knowledge_context.py`。测试构造两个组织、两个部门，验证权限回收、跨组织与跨成员、未知工具、停用入口、清空确认、重复同步和回退保护。
- PostgreSQL 并发复验可同时提交同版本、不同标题的两个快照。预期一个 200、一个 409，查询工作台及审计仅保留成功版本。
- 在 web-platform 执行 `npm test`、`npm run test:coverage -- --maxWorkers=3`、`npm run lint` 和 `npm run build`。
