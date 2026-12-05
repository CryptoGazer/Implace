#!/usr/bin/env bash
# Deploy the latest main on the demo server, so that the next reload in any browser shows it.
#   on the server:  /opt/implace/deploy/update.sh
#   from the Mac:   ssh implace /opt/implace/deploy/update.sh
# Every container is recreated (Caddy too), old images are removed, and the script checks the
# API's health and which commit the site serves (header X-Implace-Commit).
set -euo pipefail
cd "$(dirname "$0")/.."
git fetch -q origin
git checkout -q main
git pull -q --ff-only origin main
export IMPLACE_COMMIT
IMPLACE_COMMIT=$(git rev-parse --short HEAD)
echo "deploying $IMPLACE_COMMIT: $(git log -1 --format=%s | cut -c1-100)"
cd deploy
docker compose build
docker compose up -d --force-recreate --remove-orphans
docker image prune -f >/dev/null
# The site through Caddy on this machine (the domain resolved to it, so DNS plays no part).
local=(--resolve implace.xyz:443:127.0.0.1)
for _ in $(seq 1 60); do
  curl -fsS "${local[@]}" https://implace.xyz/api/health >/dev/null 2>&1 && break
  sleep 2
done
echo "health: $(curl -fsS "${local[@]}" https://implace.xyz/api/health)"
headers=$(curl -sI "${local[@]}" https://implace.xyz/ | tr -d '\r')
live=$(awk -F': ' 'tolower($1)=="x-implace-commit"{print $2}' <<<"$headers")
cache=$(awk -F': ' 'tolower($1)=="cache-control"{print $2}' <<<"$headers")
echo "live commit: $live (expected $IMPLACE_COMMIT), page cache-control: $cache"
[ "$live" = "$IMPLACE_COMMIT" ] || { echo "the site does not serve the new commit" >&2; exit 1; }
