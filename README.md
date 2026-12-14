# Kora · 衡序企业智能协同平台

本分支基于 APS `60b0347`，新增请假、审批、统一待办、站内消息和异常改派。登录入口为 `/portal`，根路径仍保留上游入口。先阅读 [试点部署、验收和回退手册](docs/office-pilot-runbook.md)，下方英文说明仅作上游参考。

在独立试点环境准备 Docker Compose v2 和启用 pgvector 的 PostgreSQL。进入本仓库的 `deploy`，首次配置时复制 `.env.example` 为 `.env`，设置独立数据库、JWT、管理员和审计密钥，按手册核对备份与组织配置。确认 `SINGLE_USER_MODE=false` 后执行 `sh scripts/up.sh`。服务启动会升级数据库并同步默认角色。浏览器默认访问 [本地工作台](http://127.0.0.1:8080/portal)。

回退时先停止试点写入，保存新增流水和附件，切回上一版页面，在隔离库恢复并按组织对账。禁止直接用切换前快照覆盖现库。目标数据库版本为 `20261213_0026`。

腾讯云双环境发布请阅读 [GitHub Actions 构建、部署与回退](docs/ci-cd.md)。合入 `main` 后自动部署测试环境，生产环境需要手动选择通过测试的运行编号并确认。

## 项目导航

| 内容 | 入口 |
|---|---|
| 多人办公系统 | [前端](web-platform/) · [后端](backend/) · [部署](deploy/) |
| 设计与实施 | [整合方案](docs/衡序企业智能协同平台-整合方案.md) · [技术设计](docs/衡序-技术设计详解.md) · [实施计划](docs/superpowers/plans/2026-12-13-hengxu-office-pilot.md) |
| 离线交互演示 | [体验说明](preview/README.md) · [衡序工作台](preview/衡序工作台.html) |
| 验收 | [试点验收报告](docs/衡序-试点验收报告.html) · [部署及回退手册](docs/office-pilot-runbook.md) |

下载仓库后可用浏览器打开上述 HTML 文件。离线演示使用虚构数据，真实多人操作需按手册部署。

![统一办公工作台](docs/预览/联调-1440-工作台.png)

## 上游 Hermes Enterprise Agent Platform

Hermes enterprise workspace MVP with a React frontend, FastAPI backend, PostgreSQL/pgvector, and
a single Docker Compose deployment entry point.

## Repository Layout

- `web-platform/`: React, TypeScript, Vite, Arco Design frontend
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
