#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT_DIR/scripts/load_deploy_env.sh"
load_deploy_env "$ROOT_DIR/.env"
HA_CONFIG_DIR="${HA_CONFIG_DIR:-/config}"
PYSCRIPT_DIR="${HA_CONFIG_DIR}/pyscript"
MODULE_DIR="${PYSCRIPT_DIR}/modules"
HA_SSH_TARGET="${HA_SSH_TARGET:-}"

validate_deploy_env
configure_deploy_ssh

if ! command -v ssh >/dev/null 2>&1 || ! command -v scp >/dev/null 2>&1; then
  echo "ssh and scp are required for remote deployment." >&2
  exit 1
fi

ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" "mkdir -p '${PYSCRIPT_DIR}' '${MODULE_DIR}/pyscripts'"
if command -v rsync >/dev/null 2>&1 &&
  ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" "command -v rsync >/dev/null 2>&1"; then
  rsync -av -e "$RSYNC_SSH" \
    "${ROOT_DIR}/ha/pyscript/assistant_actions.py" \
    "${HA_SSH_TARGET}:${PYSCRIPT_DIR}/"
  rsync -av -e "$RSYNC_SSH" \
    "${ROOT_DIR}/ha/pyscripts/" \
    "${HA_SSH_TARGET}:${MODULE_DIR}/pyscripts/"
else
  scp "${SSH_ARGS[@]}" "${ROOT_DIR}/ha/pyscript/assistant_actions.py" \
    "${HA_SSH_TARGET}:${PYSCRIPT_DIR}/"
  scp "${SSH_ARGS[@]}" -r "${ROOT_DIR}/ha/pyscripts/." \
    "${HA_SSH_TARGET}:${MODULE_DIR}/pyscripts/"
fi

echo "Installed assistant action files on ${HA_SSH_TARGET}:${HA_CONFIG_DIR}"
echo "Existing SQLite database path was not moved."
