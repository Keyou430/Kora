# Kora V1.0 本地候选版验收

**结论　M1 至 M3 本地必验项通过，未发现阻塞交付的缺陷。** 仅使用合成数据，未接入真实业务、外部通知或外部模型，未启动 Docker 或前端服务。唯一跳过项为需要真实 Web 服务凭据的冒烟测试。此结论限于[里程碑计划](../superpowers/plans/2026-12-17-kora-v1-milestones.md)规定的本地范围。

| 项目 | 验收依据 |
| --- | --- |
| 固定源码 | `feat/kora-workflow` 的 `3a005e80a0190b6902ec321e0373b85ba2a5840e`。后续验收文档单独提交 |
| 环境 | Windows、Python 3.12.3、PostgreSQL 16.2、pgvector、Chrome。浏览器使用独立 SQLite 合成库、静态构建文件和进程内 FastAPI，数据库迁移、并发用例和压测使用隔离 PostgreSQL |
| 证据归属 | 逐一核对验收副本和候选提交中的 371 个后端文件，统一换行后内容一致。后端目录 Git 对象为 `67256103a587a540d23291b6e00cf385b5a7b307`。前端修复后重新构建并执行前端全套测试、浏览器复验和两次扫描 |
| 迁移与权限 | 升级至 `20261216_0038`，模型无待生成变更。路由声明、组织依赖及 Agent 工具权限检查通过 |
| [测试记录](3a005e8/tests.txt) | 后端收集 805 项，通过 804 项，跳过 1 项。前端构建、ESLint、45 项 Node 测试和 67 个文件中的 313 项 Vitest 测试通过 |

## 办公与授权

[M1](Kora-V1-M1.md) 记录 18 类申请、16 个入口及审批撤权、重复领取等反例。[M2](Kora-V1-M2.md) 记录 OA、督办、人事、财务的授权白名单和分页边界。其余 12 个入口保留原有能力，未逐一接通第三方平台。

- [权限测试](../../backend/tests/test_access_policy.py) 验证 Access 有效期 900 秒、Refresh 有效期 604800 秒。首次刷新成功，复用旧令牌返回 401。权限矩阵为 5 个角色、53 项权限码，按组织、部门、本人限制数据。未声明范围的测试路由返回 403。
- [审批测试](../../backend/tests/test_office_m1.py) 验证管理员固定模板下的通过与驳回、打开后撤权和变更主管后重复领取。旧请求不能越权读取或形成额外决定。
- 首次全规则扫描在 `b1b1f3b` 发现公告 ID 可能被转换成相同的对象字符串。[新增回归用例](../../web-platform/src/pages/PortalPage.test.tsx) 在修复前失败，修复后门户 7 项全部通过。[门户](../../web-platform/src/pages/PortalPage.tsx) 保留数字和非空字符串 ID，异常或缺失时按公告位置生成备用标识。

## 浏览器与跨模块核对

员工从工作台检索并提交通用申请，主管在待办抽屉处理。每次均核对待办清空、已办只增加一条、员工重新加载后单号与结果一致。三个视口顺序共用同一组合成数据，因此 OA 每次增加一条。下表按 OA、督办、人事、财务排序。

| 宽度及截图 | 合成申请编号 | 处理结果 | Web、Agent 与业务中心一致的总数 |
| --- | --- | --- | --- |
| [1440 px](3a005e8/result-1440.png) | `HX20261217-a2b98caf8ace` | 通过 | 1、1、2、6 |
| [768 px](3a005e8/result-768.png) | `HX20261217-95882d559b9d` | 驳回 | 2、1、2、6 |
| [390 px](3a005e8/result-390.png) | `HX20261217-109ff37d1c0f` | 通过 | 3、1、2、6 |

[浏览器记录](3a005e8/browser.txt) 包含 12 组对账和跨模块单号。各工作台检查总数、最近 5 条以内的预览、首条详情及横向溢出，Agent 回复不含单号。[财务手机截图](3a005e8/finance-390.png) 显示 6 条授权单据只预览 5 条。页面异常和浏览器 API 错误均为零。

- 录用记录 `HX20261217-22d8d00bd830` 关联入职单 `HX20261217-534f8e84ad6e`。第二次引用同一录用记录提交入职返回 409。
- 采购单 `HX20261217-97df4c4bab8d` 验收入库 8 箱，调拨 2 箱后两库分别为 6 箱和 2 箱。使用相同请求键重试未重复扣减。

## Sonar 与容量

沿用 P4 的 `eb0927a` 增量基线。两个分析结果都绑定完整候选 SHA，增量覆盖率至少 80%，增量重复率最多 3%，新增问题必须为 0。

| 扫描记录 | 门禁 | 新增问题 | 增量覆盖率 | 增量重复率 | 全仓覆盖率 | 历史问题 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [完整规则](3a005e8/frozen-kora-full.json) | 通过 | 0 | 83.8% | 0.01473% | 59.7% | 1,566 |
| [默认规则](3a005e8/frozen-kora-local.json) | 通过 | 0 | 83.8% | 0.01473% | 59.7% | 21 |

两套规则的历史结果有重叠，不能相加。两者均包含相同的 5 项 Dockerfile 安全告警，涉及递归复制和默认运行用户，合计 3 项严重、2 项次要。Docker 在本轮范围外，部署前仍需复核。

[压测原始结果](3a005e8/bench.json) 采用 5 进程、100 并发、连接预算 15。6.866 秒内处理 1,150 次请求，招聘需求、应聘、关联入职、培训、关怀、采购各办结 25 条，共 150 条。失败和残留活动任务均为 0，连接峰值 15。请求、获取连接、持有连接、事件循环延迟的 P95 分别为 816.64、743.32、173.17、11.23 毫秒。该结果只描述本地混合流程，不能推算生产容量或工作台查询时延。

## 复验与回退

1. 在独立副本检出上述候选 SHA。按[隔离验证手册](../office-pilot-runbook.md#隔离验证)准备 Python 依赖、带 pgvector 的本机 PostgreSQL、独立测试库及临时环境变量。给并发测试配置 `OFFICE_TEST_POSTGRES_URL`，压测仅使用本机 `test_kora`。Windows 下将 Git 的 POSIX shell 加入当前进程的 PATH，避免启动脚本契约测试跳过。
2. 在 `backend` 运行以下命令。确认唯一跳过项为 `test_live_web_provider_smoke_is_explicitly_gated`。

```powershell
python -m alembic upgrade head
python -m alembic current
python -m alembic check
python scripts/check_access.py
python -m coverage run --source=app -m pytest -v -ra
python -m coverage xml -o coverage.xml
python scripts/benchmark_office_extended.py --processes 5 --count 5 --concurrency 100 --pool 15
```

3. 在 `web-platform` 安装锁定依赖并执行以下命令。

```powershell
npm ci
npm run build
npx eslint src tests --max-warnings=0
npm test
npm run test:coverage -- --maxWorkers=2
```

4. 用 Chrome 加载构建产物，经 Playwright 拦截请求并由进程内 API 响应。按上表顺序复演，按 [M2](Kora-V1-M2.md) 的类型映射，对照业务中心、系统页及 `/工作台 系统编码` 的结果。浏览器记录中的单号为当次样本，复验时使用新生成的单号。
5. 在干净的同版本扫描副本中，将覆盖率 XML 的源码根指向 `backend`，将 LCOV 的相对文件名加上 `web-platform/` 前缀。通过环境变量提供本地 Sonar 地址和临时令牌，在仓库根目录使用[原始配置](../../sonar-project.properties)分别执行 `sonar-scanner -Dsonar.projectKey=kora-full -Dsonar.projectVersion=eb0927a` 和 `sonar-scanner -Dsonar.projectKey=kora-local -Dsonar.projectVersion=eb0927a`。核对分析 SHA、覆盖率导入日志和门禁条件。
6. 需要回退时，在独立副本恢复本轮开发前的 `b9e7666` 并重新构建。本轮未新增数据库迁移，无需降级。仅清理本次生成的隔离测试数据，不覆盖已有业务数据。
