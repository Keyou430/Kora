#!/usr/bin/env bash
# 在已安装 Docker Engine 和 Compose 的新主机上，以 root 执行一次。
set -euo pipefail
umask 077
[[ $EUID == 0 && $(uname -m) == x86_64 ]] || { echo "需要 root 和 x86_64 Linux" >&2; exit 1; }
for cmd in docker python3 curl openssl flock ssh-keygen; do command -v "$cmd" >/dev/null; done
docker info >/dev/null
version=$(docker compose version --short)
[[ $(printf '%s\n' 2.24.4 "${version#v}" | sort -V | head -1) == 2.24.4 ]] || exit 1
getent group docker >/dev/null
keys=( "${1:?staging.pub}" "${2:?production.pub}" )
for key in "${keys[@]}"; do
  ssh-keygen -lf "$key"
  [[ $(wc -l < "$key") == 1 && $(head -c 12 "$key") == 'ssh-ed25519 ' ]]
done
[[ $(cut -d' ' -f2 "${keys[0]}") != "$(cut -d' ' -f2 "${keys[1]}")" ]]
# 避免把已有账号、数据或端口交给新流水线。
for target in staging production; do
  if id "kora-$target" &>/dev/null || [[ -e /srv/kora/$target ]] ||
     [[ -n $(docker volume ls -q --filter "label=com.docker.compose.project=kora-$target") ]]; then
    echo "$target 已存在，停止初始化" >&2; exit 1
  fi
done
# 只检查 Compose 实际绑定的地址，其他网卡可以使用相同端口。
python3 - <<'PY'
import socket

for port in (18080, 8080):
    with socket.socket() as listener:
        try:
            listener.bind(("127.0.0.1", port))
        except OSError as exc:
            raise SystemExit(f"127.0.0.1:{port} 无法绑定，{exc}") from exc
PY

if [[ ! -d /srv/kora ]]; then install -d -m 755 /srv/kora; fi
for target in staging production; do
  user="kora-$target"
  root="/srv/kora/$target"
  port=18080
  key=${keys[0]}
  if [[ $target == production ]]; then port=8080; key=${keys[1]}; fi
  useradd --create-home --user-group --shell /bin/bash --groups docker "$user"
  install -d -m 700 -o "$user" -g "$user" "/home/$user/.ssh" "$root"
  printf 'restrict %s\n' "$(cat "$key")" > "/home/$user/.ssh/authorized_keys"
  chown "$user:$user" "/home/$user/.ssh/authorized_keys"
  cat > "$root/.env" <<EOF
COMPOSE_PROJECT_NAME=$user
APP_ENV=$target
APP_BIND=127.0.0.1
APP_PORT=$port
SINGLE_USER_MODE=false
POSTGRES_PASSWORD=$(openssl rand -hex 32)
JWT_SECRET_KEY=$(openssl rand -hex 32)
ADMIN_PASSWORD=$(openssl rand -hex 24)
RAG_QUERY_AUDIT_HMAC_KEY=$(openssl rand -hex 32)
RAG_QUERY_EMBEDDING_TOKEN=$(openssl rand -hex 32)
RAG_EMBEDDING_ENABLED=true
RAG_EMBEDDING_API_URL=
RAG_EMBEDDING_API_KEY=
EOF
  chown "$user:$user" "$root/.env"
  echo "请在 $root/.env 中填写向量服务地址和密钥。"
done
