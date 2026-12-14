# Kora 腾讯云部署

## 发布入口

- 推送到 `ci/**`、`feat/**` 或向 `main` 提交 PR，运行前端 ESLint、Node 测试、Vitest、构建，后端 PostgreSQL 迁移、pytest 和部署模拟。此时没有镜像写入或远程部署。
- 推送到 `main` 且检查通过后，[CI](../.github/workflows/ci.yml) 向 GHCR 发布 web、api、rag-worker 三个 Linux amd64 镜像。测试环境用镜像的 SHA-256 摘要部署。每次成功后保留对应清单 30 天。
- 在 Actions 中打开成功的测试运行，核对提交和运行摘要里的运行编号（网址中 `/actions/runs/` 后面的数字）。在测试站验证登录、提交申请和审批后，打开 [Kora production](../.github/workflows/production.yml)，点击 Run workflow，选择 `main`，填写运行编号并输入 `PRODUCTION`。仅接受同仓库 `main` 推送触发且部署成功的 CI 记录。使用该提交的部署配置和该次已测镜像，无需重新构建。
- 手动入口需要工作流已合入默认分支。若需要第二人复核，可在 production 环境增加 Required reviewers。限制有写入权限的账号并保护 `main`，尤其要审核工作流和部署脚本的变动。

## 一台主机上的两个环境

| 环境 | 目录 | 账号、Compose 项目名 | 本机入口 |
|---|---|---|---|
| staging | `/srv/kora/staging` | `kora-staging` | `127.0.0.1:18080` |
| production | `/srv/kora/production` | `kora-production` | `127.0.0.1:8080` |

每个项目有各自的网络、PostgreSQL、附件和配置卷。默认包含向量服务，不启动可选 Hermes 容器或外部访客功能。同机共享资源和 Docker 守护进程，docker 组拥有主机管理能力。需要强隔离时使用独立主机。对外访问建议通过 HTTPS 反向代理转发到各自本机端口，测试站限制访问范围。无需开放数据库端口。

## 首次配置

1. 准备 x86_64 Ubuntu、Docker Engine、Compose 插件 2.24.4 或更高版本、Python 3、OpenSSL、curl、flock 和 OpenSSH。确保执行器可通过 SSH 到达主机，主机能访问 GHCR 和 Docker Hub。核对主机密钥并检查磁盘容量，向量服务镜像较大。
2. 每个环境独立生成一对无口令 Ed25519 部署密钥。若已配置，使用对应公钥。把两把公钥与 [init-cvm.sh](../deploy/scripts/init-cvm.sh) 放在服务器同一目录，执行以下命令。脚本只用于空白环境，遇到同名账号、目录、Compose 卷或占用端口会停止。

```bash
sudo bash init-cvm.sh staging.pub production.pub
sudoedit /srv/kora/staging/.env /srv/kora/production/.env
```

3. 脚本为两个环境分别生成数据库密码、管理员密码和内部密钥。按项目要求在各自的 `.env` 中填写 `RAG_EMBEDDING_API_URL`（HTTPS）及 `RAG_EMBEDDING_API_KEY`，核实服务支持 text-embedding-v4、1024 维。妥善保管管理员密码。不得提交这些文件。
4. GitHub Settings → Environments 下分别创建 `staging` 和 `production`，Deployment branches and tags 仅允许分支 `main`。为两者各设置以下 Environment secrets。开启 Actions，允许构建任务写入 GHCR 包，确认包可见性为私有，部署任务只读。部署时用短期令牌登录 GHCR，结束即清理临时 Docker 配置。

| Secret | 值 |
|---|---|
| `SSH_HOST` | 公网 IPv4 或域名 |
| `SSH_PORT` | SSH 端口，默认 22 |
| `SSH_USER` | 该环境的部署账号 |
| `SSH_KEY` | 对应的专用部署私钥，保留换行 |
| `SSH_KNOWN_HOSTS` | 通过控制台核对指纹的 known_hosts 主机记录，非 22 端口使用 `[host]:port` |

## 验收与恢复

在有 Docker Compose 的 Linux 上从仓库根目录运行 `bash deploy/tests/release.sh`。测试实际合并两份 Compose 配置，模拟拉取、备份和健康检查，覆盖空密钥、错误镜像清单、备份失败和健康检查失败。不会启动容器。

流水线先拉取镜像、启动数据库，执行 pg_dump 和 pg_restore 目录校验，生成 SHA-256 校验文件。备份失败时停止。API 启动时会迁移数据库。容器健康检查及主机的 `/ready`、`/portal` 检查全部通过，才更新环境目录下的 `current` 链接。可在服务器核实以下结果。

```bash
docker compose ls
curl -fsS http://127.0.0.1:18080/ready
curl -fsS http://127.0.0.1:8080/ready
sudo cat /srv/kora/production/current/commit
```

发布失败后容器可能已经部分更新，`current` 仅记录最近成功版本。先检查项目容器状态、日志和迁移版本。若数据库兼容，手动选择上一个成功的测试运行编号重新发布。过期清单需重新走测试发布。若数据库不兼容，先停止写入并保存新增记录及附件，按[试点回退手册](office-pilot-runbook.md)在隔离库恢复并对账，禁止自动覆盖现库。数据库备份位于对应目录的 `backups/`，不含附件。需另行安排异机备份、保留策略和恢复演练。
