#!/usr/bin/env bash
# 真实渲染 Compose，其余操作均在临时目录中模拟，不连接服务器或数据库。
set -euo pipefail
base=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export TRACE="$tmp/events"
docker() {
  case " $* " in
    *" config --format json "*) command docker "$@" | tee rendered.json ;;
    *" pg_dump "*) echo backup >> "$TRACE"; [[ ${FAIL:-} != backup ]] && echo archive ;;
    *" pg_restore "*) grep -q archive && echo verified >> "$TRACE" ;;
    *" rag-worker api web "*) echo migrate >> "$TRACE" ;;
    *) echo "$1" >> "$TRACE" ;;
  esac
}
curl() {
  echo "$*" >> "$TRACE"
  [[ ${FAIL:-} != health ]]
}
export -f docker curl
for target in staging production; do
  root="$tmp/$target"
  mkdir -p "$root/releases/test"
  cd "$root/releases/test"
  cp "$base"/compose{,.release}.yaml .
  for service in web api rag-worker; do
    printf 'ghcr.io/owner/kora-%s@sha256:%064d\n' "$service" 0
  done > images
  value=$(openssl rand -hex 32)
  cat > "$root/.env" <<EOF
APP_ENV=$target
APP_BIND=0.0.0.0
APP_PORT=9999
POSTGRES_PASSWORD=$value
JWT_SECRET_KEY=$value
ADMIN_PASSWORD=$value
RAG_EMBEDDING_ENABLED=true
RAG_EMBEDDING_API_URL=https://example.invalid/v1
RAG_EMBEDDING_API_KEY=$value
RAG_QUERY_EMBEDDING_TOKEN=$value
RAG_QUERY_AUDIT_HMAC_KEY=$value
EOF
  for failure in backup health; do
    : > "$TRACE"
    if FAIL=$failure bash "$base/scripts/release.sh" "$target" tester </dev/null; then
      echo "未阻止失败的发布 $failure" >&2; exit 1
    fi
    [[ ! -e $root/current ]]
    if [[ $failure == backup ]]; then
      grep -qx backup "$TRACE"
      ! grep -qx migrate "$TRACE" || exit 1
    else
      grep -q /ready "$TRACE"
    fi
  done
  : > "$TRACE"
  bash "$base/scripts/release.sh" "$target" tester </dev/null
  test -e "$root/current/images"
  [[ $(grep -Ex 'backup|verified|migrate' "$TRACE") == $'backup\nverified\nmigrate' ]]
  grep -q /portal "$TRACE"
  python3 - "$target" <<'PY'
import json, sys
cfg = json.load(open("rendered.json", encoding="utf-8"))
name = "kora-" + sys.argv[1]
assert cfg["name"] == name
assert all(v["name"].startswith(name + "_") for v in cfg["volumes"].values())
services = cfg["services"]
assert set(services) == {"db", "api", "web", "rag-worker"}
assert all("build" not in v for v in services.values())
for service in ("api", "web", "rag-worker"):
    assert services[service]["image"].startswith(f"ghcr.io/owner/kora-{service}@sha256:")
port, = services["web"]["ports"]
assert port["host_ip"] == "127.0.0.1"
assert str(port["published"]) == ("18080" if sys.argv[1] == "staging" else "8080")
PY
  : > "$TRACE"
  sed -i 's/^RAG_EMBEDDING_API_KEY=.*/RAG_EMBEDDING_API_KEY=/' "$root/.env"
  if bash "$base/scripts/release.sh" "$target" tester </dev/null; then exit 1; fi
  [[ ! -s $TRACE ]]
  echo 'invalid' >> images
  if bash "$base/scripts/release.sh" "$target" tester </dev/null; then exit 1; fi
done
echo '部署模拟验证通过'
