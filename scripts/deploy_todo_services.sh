#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT_DIR/scripts/load_deploy_env.sh"
load_deploy_env "$ROOT_DIR/.env"

HA_CONFIG_DIR="${HA_CONFIG_DIR:-/config}"
PYSCRIPT_DIR="${HA_CONFIG_DIR}/pyscript"
BACKEND_DIR="${HA_CONFIG_DIR}/horacio_tailored_components/todo_system_backend"
HA_SSH_TARGET="${HA_SSH_TARGET:-}"

validate_deploy_env
configure_deploy_ssh

if ! command -v ssh >/dev/null 2>&1 || ! command -v scp >/dev/null 2>&1; then
  echo "ssh and scp are required for deployment." >&2
  exit 1
fi

ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" \
  "mkdir -p '${PYSCRIPT_DIR}' '${BACKEND_DIR}/todo_system'"

if command -v rsync >/dev/null 2>&1 &&
  ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" "command -v rsync >/dev/null 2>&1"; then
  rsync -av -e "$RSYNC_SSH" \
    "$ROOT_DIR/ha/pyscript/todo_services.py" \
    "${HA_SSH_TARGET}:${PYSCRIPT_DIR}/"
  rsync -av -e "$RSYNC_SSH" \
    "$ROOT_DIR/ha/horacio_tailored_components/todo_system_backend/todo_system/" \
    "${HA_SSH_TARGET}:${BACKEND_DIR}/todo_system/"
else
  scp "${SSH_ARGS[@]}" "$ROOT_DIR/ha/pyscript/todo_services.py" \
    "${HA_SSH_TARGET}:${PYSCRIPT_DIR}/"
  scp "${SSH_ARGS[@]}" -r \
    "$ROOT_DIR/ha/horacio_tailored_components/todo_system_backend/todo_system/." \
    "${HA_SSH_TARGET}:${BACKEND_DIR}/todo_system/"
fi

echo "Deployed Pyscript task services to ${HA_SSH_TARGET}:${PYSCRIPT_DIR}"
echo "Deployed the backend package to ${HA_SSH_TARGET}:${BACKEND_DIR}/todo_system"
echo "No database files were copied or modified."
