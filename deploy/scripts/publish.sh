#!/usr/bin/env bash
# 在 GitHub 托管执行器运行。仅发送发行配置及镜像摘要。
set -euo pipefail
umask 077
target=${1:?environment}
run=${2:?staging run id}
artifact=${3:?artifact}
[[ $target == staging || $target == production ]]
[[ $run =~ ^[1-9][0-9]*$ && $artifact =~ ^kora-(images|tested-[1-9][0-9]*)$ ]]
[[ $GITHUB_ACTOR =~ ^[a-zA-Z0-9_.-]+(\[bot\])?$ ]]
[[ $GITHUB_REPOSITORY =~ ^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$ ]]
: "${SSH_HOST:?missing SSH_HOST}" "${SSH_USER:?missing SSH_USER}" "${SSH_KEY:?missing SSH_KEY}"
: "${SSH_KNOWN_HOSTS:?missing SSH_KNOWN_HOSTS}" "${GH_TOKEN:?missing GH_TOKEN}"
port=${SSH_PORT:-22}
[[ $SSH_HOST =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ && $SSH_USER =~ ^[a-z_][a-z0-9_-]*$ ]]
[[ $port =~ ^[1-9][0-9]{0,4}$ && $port -le 65535 ]]

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
printf '%s\n' "$SSH_KEY" | tr -d '\r' > "$work/key"
printf '%s\n' "$SSH_KNOWN_HOSTS" > "$work/hosts"
gh run download "$run" -R "$GITHUB_REPOSITORY" -n "$artifact" -D "$work/images"
mkdir "$work/bundle"
for service in web api rag-worker; do
  digest=$(cat "$work/images/$service.digest")
  [[ $digest =~ ^sha256:[a-f0-9]{64}$ ]]
  printf 'ghcr.io/%s-%s@%s\n' "${GITHUB_REPOSITORY,,}" "$service" "$digest" >> "$work/bundle/images"
done
cp deploy/compose{,.release}.yaml deploy/scripts/release.sh "$work/bundle/"
mkdir "$work/bundle/nginx"
cp deploy/nginx/default.conf "$work/bundle/nginx/"
git rev-parse HEAD > "$work/bundle/commit"

# 第一行仅供远端临时登录 GHCR，凭据不进入发行包和命令行。
{
  printf '%s\n' "$GH_TOKEN"
  tar -czf - -C "$work/bundle" .
} | ssh -T -i "$work/key" -p "$port" -o BatchMode=yes -o IdentitiesOnly=yes \
    -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$work/hosts" -o ConnectTimeout=20 \
    "$SSH_USER@$SSH_HOST" "set -eu
      umask 077
      cd /srv/kora/$target
      mkdir -p releases
      cd \$(mktemp -d releases/$run.XXXXXXXX)
      IFS= read -r token
      tar -xzf -
      printf '%s' \"\$token\" | bash release.sh '$target' '$GITHUB_ACTOR'"

if [[ $target == staging ]]; then
  mkdir -p "$RUNNER_TEMP/tested"
  cp "$work/images/"{web,api,rag-worker}.digest "$RUNNER_TEMP/tested/"
fi
