#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND_DIR="$ROOT_DIR/frontend"
source "$ROOT_DIR/scripts/load_deploy_env.sh"
load_deploy_env "$ROOT_DIR/.env"
HA_CONFIG_DIR="${HA_CONFIG_DIR:-/config}"
TARGET_WWW="$HA_CONFIG_DIR/www/todo-system"
TARGET_PYSCRIPTS="$HA_CONFIG_DIR/pyscripts"
HA_SSH_TARGET="${HA_SSH_TARGET:-}"

validate_deploy_env
configure_deploy_ssh

cd "$FRONTEND_DIR"
npm run build

if ! command -v ssh >/dev/null 2>&1 || ! command -v scp >/dev/null 2>&1; then
  echo "ssh and scp are required for remote deployment." >&2
  exit 1
fi

ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" "mkdir -p '$TARGET_WWW' '$TARGET_PYSCRIPTS'"
if command -v rsync >/dev/null 2>&1 &&
  ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" "command -v rsync >/dev/null 2>&1"; then
  rsync -av --delete -e "$RSYNC_SSH" "$FRONTEND_DIR/dist/" "$HA_SSH_TARGET:$TARGET_WWW/"
  rsync -av -e "$RSYNC_SSH" "$ROOT_DIR/ha/pyscripts/" "$HA_SSH_TARGET:$TARGET_PYSCRIPTS/"
else
  echo "Remote rsync unavailable; using scp (old frontend assets will remain)."
  scp "${SSH_ARGS[@]}" -r "$FRONTEND_DIR/dist/." "$HA_SSH_TARGET:$TARGET_WWW/"
  scp "${SSH_ARGS[@]}" -r "$ROOT_DIR/ha/pyscripts/." "$HA_SSH_TARGET:$TARGET_PYSCRIPTS/"
fi

echo "Deployment complete."
echo "Deployed to ${HA_SSH_TARGET}:${HA_CONFIG_DIR}"
