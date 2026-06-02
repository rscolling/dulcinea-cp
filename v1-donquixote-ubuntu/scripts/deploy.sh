#!/usr/bin/env bash
# Deploy V1 to the target host: scp the source tree, then build + bring up the
# cp-* services on the shared agent-net. Idempotent — safe to re-run.
#
#   ./scripts/deploy.sh [user@host] [dest-dir]
#   ./scripts/deploy.sh                     # defaults below
set -euo pipefail

HOST="${1:-user@your-server}"
DEST="${2:-dulcinea-cp}"               # relative to remote home
SRC="$(cd "$(dirname "$0")/.." && pwd)" # v1-donquixote-ubuntu/

echo "==> Deploying V1 from $SRC to $HOST:~/$DEST"

# Don't ship local caches or stray dev DBs.
find "$SRC" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
find "$SRC" -maxdepth 2 -name '*.sqlite*' -delete 2>/dev/null || true

ssh "$HOST" "mkdir -p ~/$DEST"
for d in bus coordinator gate synthetic eval scripts; do
  scp -rq "$SRC/$d" "$HOST:~/$DEST/"
done
scp -q "$SRC/docker-compose.yml" "$HOST:~/$DEST/"

ssh "$HOST" "cd ~/$DEST && \
  docker network create agent-net 2>/dev/null || true; \
  docker compose up -d --build cp-bus cp-coordinator cp-gate"

echo "==> Health:"
ssh "$HOST" "sleep 6; for p in 8120 8121 8122; do printf '  :%s ' \$p; curl -sf http://localhost:\$p/health && echo || echo DOWN; done"
echo "==> Done."
