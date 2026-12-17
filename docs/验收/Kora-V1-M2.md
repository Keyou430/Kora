# Kora V1.0 M2 四领域对账

通过 `/systems?code=系统编码` 打开工作台，或向本地助手发送 `/工作台 系统编码`。系统页单独展示业务中心授权范围内的单据，按单据 ID 倒序预览最近 5 条。统计覆盖全部可见阶段，含本人草稿。工作项、项目、知识及连接器记录独立展示，不计入该总数。

| 领域 | 编码 | 合成样本 | 业务中心与 Agent 总数 | 入口预览 |
| --- | --- | --- | ---: | ---: |
| OA | `oa` | 通用申请、补签、请假、用印 | 4 | 4 |
| 督办 | `supervision` | 督办 | 1 | 1 |
| 人事 | `hr` | 入职、转正、调岗、离职、证明 | 5 | 5 |
| 财务 | `finance` | 报销 | 6 | 5 |

采用 [系统服务](../../backend/app/services/system_workspace.py) 的固定类型白名单和 [业务中心](../../backend/app/services/office_center.py) 的授权查询。符合条件的内部成员在原有工作台响应中得到可选的 `office_requests`，其中 `total` 在分页前计算，`items` 沿用业务中心摘要。系统权限或组织开关不允许时拒绝访问。可以打开领域但没有办公权限时省略该字段。无记录时显示空列表。详情始终由原单接口重新鉴权。

定向回归通过 28 项后端、30 项前端测试。验证了五角色、跨组织、撤权、仅摘要权限、关闭入口、空列表、5 条与 6 条边界、督办办理与办结，以及同名项目、采购和招聘单不误计。其余 12 个入口继续使用原有能力。Agent 只返回数量，不发送单据正文或编号。

在独立测试副本的 `backend` 目录运行 `python -m pytest -q tests/test_systems.py tests/test_agent_connectors.py tests/test_office_ai_scope.py tests/test_access_checks.py tests/test_office_p2.py::test_center_scope_and_export`。在 `web-platform` 目录运行 `npx vitest run src/pages/SystemsAccessPage.test.tsx src/api/services/systemsAccessService.test.ts src/pages/BusinessCenter.test.tsx --maxWorkers=2`。
