# Kora · 衡序企业智能协同平台

Kora 面向多部门与分公司内部办公，基于 APS `60b0347`。从 `/portal` 进入统一工作台，使用组织身份办理督办、人事入转调离、请假、人事证明、补签、通用申请、用印、报修、资产借用和费用报销。工作台同时提供项目协作、日程、知识检索、智能助手、业务统计和组织管理。根路径、`/dashboard` 和 `/workspace` 共用衡序工作台。知识库和报告页使用相同的登录会话和导航。

## 产品演示

[![衡序产品演示节选，展示制度问答、库存调拨和并行会签。点击下载完整视频。](promo-video/docs/kora-preview.gif)](https://github.com/Keyou430/Kora/releases/download/promo-m4/product-intro-m4.mp4)

**[下载完整视频 · 03:12 · 1080p · MP4 · 88.6 MB](https://github.com/Keyou430/Kora/releases/download/promo-m4/product-intro-m4.mp4)**　·　[章节导览](https://github.com/Keyou430/Kora/releases/tag/promo-m4)　·　[逐幕功能核查](promo-video/docs/M4真实性修正记录.md)

跟随一次展会筹备，看团队如何交接图纸、查阅制度、调拨物料，并跟进超时审批。全片共 24 幕，采用静音演示和示例数据。实际可用功能取决于组织权限、流程模板和模型配置。

## 部署与验收

- [V1.0 本地候选版里程碑计划与验收标准](docs/superpowers/plans/2026-12-17-kora-v1-milestones.md)
- [M3 本地候选版验收通过 · 3a005e8 · 测试、截图、双 Sonar 与压测证据](docs/验收/Kora-V1-RC.md)
- [M1 办公流程与权限修复](docs/验收/Kora-V1-M1.md) · [M2 四个子系统的业务单据与 Agent 对账](docs/验收/Kora-V1-M2.md)
- [P4 并行与退回、消息回执、明细导出、库位调拨与百并发验收](docs/Kora-P4业务与流程验收.md)
- [P3 多轮办理、库存、人才与培训、流程监控、报表](docs/Kora-P3业务与流程验收.md)
- [P2 业务中心、智能办理、招聘、培训、关怀、采购与运营分析](docs/Kora-P2业务与智能办理验收.md)
- [P1 授权检查、督办、人事与财务台账的配置和本地复验](docs/Kora-P1业务与权限验收.md)
- [Agent 工具授权和标准连接器](docs/Kora-Agent工具与连接器.md)
- [授权管理、三维数据范围和 16 个子系统入口](docs/Kora-权限与子系统接入.md)
- [公共流程接入与验收记录](docs/Kora-下一阶段验收记录.md) · [管理员配置与接入规则](docs/office-pilot-runbook.md#公共流程与本地复验) · [业务离线预演](docs/Kora-业务适配.md)
- [第三轮待办优化与规模回归](docs/Kora-下一阶段验收记录.md#第三轮待办优化与规模回归)
- [60 并发连接调度与多模板压测](docs/Kora-下一阶段验收记录.md#连接调度与多模板压测)
- [模板积压与并发复测](docs/Kora-下一阶段验收记录.md#存量模板并发复测) · [隔离压测及 PostgreSQL 连接预算](docs/office-pilot-runbook.md#隔离验证)
- [前期实施计划](docs/superpowers/plans/2026-12-14-kora-unified.md) 与 [接口、配置及联调记录](docs/Kora-统一集成与验收.md)
- [桌面工作台](docs/预览/统一集成/联调-1440-主管首页.png) 与 [手机办事大厅](docs/预览/统一集成/联调-390-office.png)
- [部署、验收及回退手册](docs/office-pilot-runbook.md) 供后续试点使用。本轮仅在本地隔离环境验证。外部模型和通知默认不启用。

在独立试点环境准备 Docker Compose v2 和启用 pgvector 的 PostgreSQL。进入本仓库的 `deploy`，首次配置时复制 `.env.example` 为 `.env`，设置独立数据库、JWT、管理员和审计密钥，按手册核对备份与组织配置。确认 `SINGLE_USER_MODE=false` 后执行 `sh scripts/up.sh`。服务启动会升级数据库并同步默认角色。浏览器默认访问 [本地工作台](http://127.0.0.1:8080/portal)。

回退时先停止试点写入，保存新增流水和附件，切回上一版页面，在隔离库恢复并按组织对账。禁止直接用切换前快照覆盖现库。当前源码的数据库迁移版本为 `20261216_0038`。

## 管理员固定流程

组织管理员在 `/organization` 选择业务和适用部门，编辑节点，选取试算人，核对路径后发布。十八类申请、项目交接和报告复核共用流程引擎。督办、人事入转调离、招聘需求、应聘、培训、关怀和采购必须先由管理员发布模板。员工通过 `/inbox` 办理分给自己的任务。已提交的单据保留原版本。回退通过复制历史版本并重新发布完成。

本地开发使用 Python 3.12、Node.js、PostgreSQL 和 pgvector。先在独立虚拟环境安装 `backend/requirements-dev.txt`，按[手册](docs/office-pilot-runbook.md#公共流程与本地复验)配置独立测试库和临时密钥。在 `backend` 运行 `python -m alembic upgrade head` 和 `python -m pytest -q -ra`，在 `web-platform` 运行 `npm ci`、`npm test`、`npx vitest run`、`npm run lint` 和 `npm run build`。浏览器演练使用构建文件与进程内 API，无需启动 Web 服务。

## 项目导航

| 内容 | 入口 |
|---|---|
| 多人办公系统 | [前端](web-platform/) · [后端](backend/) · [部署](deploy/) |
| 设计与实施 | [整合方案](docs/衡序企业智能协同平台-整合方案.md) · [技术设计](docs/衡序-技术设计详解.md) · [实施计划](docs/superpowers/plans/2026-12-13-hengxu-office-pilot.md) |
| 验收 | [试点验收报告](docs/衡序-试点验收报告.html) · [部署及回退手册](docs/office-pilot-runbook.md) |

按试点手册部署后，从 `/portal` 登录。接口响应头 `X-Request-ID` 可用于关联服务日志和业务审计。会话页会标注模拟回复，接入真实模型前请核对服务配置。

![统一办公工作台](docs/预览/统一集成/联调-1440-主管首页.png)

## 上游 Hermes Enterprise Agent Platform

Hermes enterprise workspace MVP with a React frontend, FastAPI backend, PostgreSQL/pgvector, and
a single Docker Compose deployment entry point.

## Repository Layout

- `web-platform/`: React, TypeScript, Vite frontend
- `backend/`: FastAPI, SQLAlchemy, Alembic, JWT/RBAC, compatibility mocks, and a pinned private Hermes HTTP boundary
- `deploy/`: full-stack Compose, Nginx reverse proxy, environment template, and operations scripts

## Linux Deployment

Requirements: Git, Docker Engine, and Docker Compose v2.

```bash
git clone https://github.com/Keyou430/Kora.git
cd Kora/deploy
cp .env.example .env
```

Edit `.env` and replace all `change-this` values, then start the stack:

```bash
./scripts/up.sh
```

The default entry points are:

- Platform: `http://127.0.0.1:8080`
- Swagger UI: `http://127.0.0.1:8080/docs`
- Health: `http://127.0.0.1:8080/health`

Set `APP_BIND=0.0.0.0` only when the service must be reachable outside the Linux host. For real
data, terminate TLS at a trusted reverse proxy or load balancer.

See [`deploy/README.md`](deploy/README.md) for logs, shutdown, backup, rebuild, and volume handling.

## Development Verification

```bash
cd web-platform && npm ci && npm run build
cd ../backend && python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

Phase 1 keeps explicit mock integrations for local Hermes, Mem0, and FastGPT behavior while
preparing a pinned private Hermes container and HTTP adapter. The platform database,
authentication, user/profile metadata, API contract, frontend, and Compose stack are implemented.
