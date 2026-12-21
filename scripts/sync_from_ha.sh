#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT_DIR/scripts/load_deploy_env.sh"
load_deploy_env "$ROOT_DIR/.env"

HA_CONFIG_DIR="${HA_CONFIG_DIR:-/config}"
HA_SSH_TARGET="${HA_SSH_TARGET:-}"
BACKEND_REMOTE_DIR="${HA_CONFIG_DIR}/horacio_tailored_components/todo_system_backend/todo_system"

validate_deploy_env
configure_deploy_ssh

if ! command -v ssh >/dev/null 2>&1 || ! command -v scp >/dev/null 2>&1; then
  echo "ssh and scp are required to sync Home Assistant files." >&2
  exit 1
fi

snapshot_id="$(date -u +%Y%m%dT%H%M%SZ)"
snapshot_dir="$ROOT_DIR/.ha-sync/$snapshot_id"
mkdir -p "$snapshot_dir/pyscript" "$snapshot_dir/todo_system_backend/todo_system"

sync_python_tree() {
  local remote_dir="$1"
  local local_dir="$2"

  ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" "test -d '$remote_dir'" || {
    echo "Remote source directory not found: ${HA_SSH_TARGET}:${remote_dir}" >&2
    return 1
  }

  if command -v rsync >/dev/null 2>&1 &&
    ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" "command -v rsync >/dev/null 2>&1"; then
    rsync -av -e "$RSYNC_SSH" \
      --prune-empty-dirs \
      --include='*/' \
      --include='*.py' \
      --exclude='*' \
      "${HA_SSH_TARGET}:${remote_dir}/" "$local_dir/"
  else
    echo "Remote rsync unavailable; using SSH and tar for Python files."
    ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" \
      "cd '$remote_dir' && find . -type f -name '*.py' | tar -cf - -T -" |
      tar -xf - -C "$local_dir"
  fi
}

sync_python_tree \
  "${HA_CONFIG_DIR}/pyscript" \
  "$snapshot_dir/pyscript"
sync_python_tree \
  "$BACKEND_REMOTE_DIR" \
  "$snapshot_dir/todo_system_backend/todo_system"

printf 'Synced Python source snapshot (read-only; no HA files changed):\n%s\n' "$snapshot_dir"
