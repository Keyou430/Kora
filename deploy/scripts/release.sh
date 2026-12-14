#!/usr/bin/env bash
# 在腾讯云发行目录执行，标准输入是本次任务的只读 GHCR 令牌。
set -euo pipefail
umask 077
target=${1:?environment}
actor=${2:?registry user}
case "$target" in
  staging) port=18080 ;;
  production) port=8080 ;;
  *) echo "未知环境" >&2; exit 2 ;;
esac
root=$(cd ../.. && pwd)
[[ ${root##*/} == "$target" && -f $root/.env ]] || { echo "环境目录或 .env 不匹配" >&2; exit 1; }
exec 9>"$root/.deploy.lock"
flock -n 9 || { echo "已有部署正在进行" >&2; exit 1; }

# 摘要文件只作数据读取，避免执行 .env 或制品中的任何命令。
mapfile -t images < images
[[ ${#images[@]} == 3 ]]
services=(web api rag-worker)
for i in 0 1 2; do
  [[ ${images[i]} =~ ^ghcr\.io/[a-z0-9_.-]+/[a-z0-9_.-]+-${services[i]}@sha256:[a-f0-9]{64}$ ]]
done
export KORA_WEB_IMAGE="${images[0]}" KORA_API_IMAGE="${images[1]}" KORA_WORKER_IMAGE="${images[2]}"
export APP_BIND=127.0.0.1 APP_PORT="$port" COMPOSE_PROJECT_NAME="kora-$target"
compose=(docker compose -p "$COMPOSE_PROJECT_NAME" --env-file "$root/.env" --profile rag
         -f compose.yaml -f compose.release.yaml)

# 只检查渲染后的有效配置，禁止把含密钥的 Compose 配置写到日志。
"${compose[@]}" config --format json | python3 -c '
import json, sys
services = json.load(sys.stdin)["services"]
api = services["api"]["environment"]
worker = services["rag-worker"]["environment"]
if any(env["APP_ENV"] != sys.argv[1] or env["RAG_EMBEDDING_ENABLED"] != "true" for env in (api, worker)):
    sys.exit("APP_ENV 与目标环境不符或 RAG 未开启")
if api["FEATURE_EXTERNAL_GUESTS"] != "false":
    sys.exit("当前前端发行版本未开启外部访客")
if not worker["RAG_EMBEDDING_API_URL"].startswith("https://"):
    sys.exit("请配置 HTTPS 向量服务地址")
for env, key in [(api, "ADMIN_PASSWORD"), (api, "JWT_SECRET_KEY"), (api, "RAG_QUERY_AUDIT_HMAC_KEY"),
                 (worker, "RAG_QUERY_EMBEDDING_TOKEN"), (worker, "RAG_EMBEDDING_API_KEY"),
                 (services["db"]["environment"], "POSTGRES_PASSWORD")]:
    value = (env.get(key) or "").strip()
    if not value or value.startswith(("change-this", "replace-with")) or value in (
        "admin123", "development-only-change-me", "provider-runtime-secret", "generated-at-runtime"
    ):
        sys.exit("请配置 " + key)
' "$target"

DOCKER_CONFIG=$(mktemp -d)
export DOCKER_CONFIG
trap 'rm -rf -- "$DOCKER_CONFIG"' EXIT
docker login ghcr.io --username "$actor" --password-stdin
"${compose[@]}" pull api web rag-worker
"${compose[@]}" up -d --no-build --wait --wait-timeout 180 db

# API 启动时会迁移数据库。先备份，并用容器内的同版 pg_restore 验证归档目录。
mkdir -p "$root/backups"
dump="$root/backups/$(date -u +%Y%m%dT%H%M%SZ)-${PWD##*/}.dump"
# shellcheck disable=SC2016
"${compose[@]}" exec -T db sh -ec 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$dump.partial"
test -s "$dump.partial"
"${compose[@]}" exec -T db pg_restore -l < "$dump.partial" > /dev/null
mv "$dump.partial" "$dump"
sha256sum "$dump" > "$dump.sha256"

"${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 300 rag-worker api web
for path in ready portal; do
  curl -fsS --max-time 15 "http://127.0.0.1:$port/$path" -o /dev/null
done
ln -sfn "$PWD" "$root/current"
echo "$COMPOSE_PROJECT_NAME 已通过检查，数据库备份位于 $dump"
