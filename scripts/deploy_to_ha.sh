#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND_DIR="$ROOT_DIR/frontend"
source "$ROOT_DIR/scripts/load_deploy_env.sh"
load_deploy_env "$ROOT_DIR/.env"

HA_CONFIG_DIR="${HA_CONFIG_DIR:-/config}"
TARGET_WWW="${HA_CONFIG_DIR}/www/todo-system"
PYSCRIPT_DIR="${HA_CONFIG_DIR}/pyscript"
MODULE_DIR="${PYSCRIPT_DIR}/modules"
SCRIPT_DIR="${HA_CONFIG_DIR}/scripts"
BACKEND_DIR="${HA_CONFIG_DIR}/horacio_tailored_components/todo_system_backend"
BACKUP_ROOT="${HA_CONFIG_DIR}/.todo_system_backups"
HA_SSH_TARGET="${HA_SSH_TARGET:-}"

usage() {
  cat <<'EOF'
Usage: ./scripts/deploy_to_ha.sh [OPTION]

Options:
  (no flag), --all    Build & deploy frontend, backend/Pyscript, and assistant scripts (default)
  --backend-only      Deploy todo_services.py and todo_system backend (with backup & stale cleanup)
  --assistant-only    Deploy todo_services.py, todo_system backend, and assistant_actions.yaml (with backup & stale cleanup)
  --frontend-only     Build and deploy frontend/dist/ to /config/www/todo-system/ (with backup)
  --rollback <dir>    Restore a timestamped backup from /config/.todo_system_backups/<timestamp> (database untouched)
  -h, --help          Show this help message and exit

Database safety:
  Never copies, replaces, moves, recreates, or modifies todo.sqlite.
EOF
}

MODE=""
ROLLBACK_DIR=""
while [ $# -gt 0 ]; do
  case "$1" in
    --all|--backend-only|--assistant-only|--frontend-only)
      if [ -n "$MODE" ]; then
        echo "Specify only one deployment mode flag." >&2
        usage >&2
        exit 1
      fi
      MODE="$1"
      shift
      ;;
    --rollback)
      if [ -n "$MODE" ]; then
        echo "Cannot combine --rollback with another mode flag." >&2
        usage >&2
        exit 1
      fi
      if [ $# -lt 2 ] || [ -z "${2:-}" ]; then
        echo "Usage: $0 --rollback <remote_backup_dir>" >&2
        exit 1
      fi
      MODE="--rollback"
      ROLLBACK_DIR="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

MODE="${MODE:---all}"

DEPLOY_FRONTEND=false
DEPLOY_BACKEND=false
DEPLOY_ASSISTANT=false
case "$MODE" in
  --all)
    DEPLOY_FRONTEND=true
    DEPLOY_BACKEND=true
    DEPLOY_ASSISTANT=true
    ;;
  --backend-only)
    DEPLOY_BACKEND=true
    ;;
  --assistant-only)
    DEPLOY_BACKEND=true
    DEPLOY_ASSISTANT=true
    ;;
  --frontend-only)
    DEPLOY_FRONTEND=true
    ;;
esac

validate_deploy_env
configure_deploy_ssh

if ! command -v ssh >/dev/null 2>&1 || ! command -v scp >/dev/null 2>&1; then
  echo "ssh and scp are required for remote deployment." >&2
  exit 1
fi

rollback_from_backup() {
  local backup_dir="$1"
  echo "Rolling back deployment from ${backup_dir} (database untouched)..."
  ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" "
    set -euo pipefail
    if [ ! -d '${backup_dir}' ]; then
      echo 'Backup directory not found: ${backup_dir}' >&2
      exit 1
    fi
    if [ -f '${backup_dir}/todo_services.py' ]; then
      cp -a '${backup_dir}/todo_services.py' '${PYSCRIPT_DIR}/todo_services.py'
    fi
    if [ -f '${backup_dir}/assistant_actions.py' ]; then
      cp -a '${backup_dir}/assistant_actions.py' '${PYSCRIPT_DIR}/assistant_actions.py'
    fi
    if [ -d '${backup_dir}/pyscripts' ]; then
      rm -rf '${MODULE_DIR}/pyscripts'
      cp -a '${backup_dir}/pyscripts' '${MODULE_DIR}/pyscripts'
    fi
    if [ -f '${backup_dir}/assistant_actions.yaml' ]; then
      cp -a '${backup_dir}/assistant_actions.yaml' '${SCRIPT_DIR}/assistant_actions.yaml'
    fi
    if [ -d '${backup_dir}/www-todo-system' ]; then
      rm -rf '${TARGET_WWW}'
      cp -a '${backup_dir}/www-todo-system' '${TARGET_WWW}'
    fi
    if [ -f '${backup_dir}/configuration.yaml' ]; then
      cp -a '${backup_dir}/configuration.yaml' '${HA_CONFIG_DIR}/configuration.yaml'
    fi
  "
  echo "Rollback complete. Reload Pyscript and Home Assistant scripts and hard-refresh the panel. SQLite database was not modified."
}

if [ "$MODE" = "--rollback" ]; then
  rollback_from_backup "$ROLLBACK_DIR"
  exit 0
fi

USE_RSYNC=false
if command -v rsync >/dev/null 2>&1 &&
  ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" "command -v rsync >/dev/null 2>&1"; then
  USE_RSYNC=true
fi

if [ "$DEPLOY_FRONTEND" = true ]; then
  cd "$FRONTEND_DIR"
  npm run build
  if [[ ! -f "$FRONTEND_DIR/dist/panel.js" ]]; then
    echo "Frontend build did not produce the Home Assistant panel module." >&2
    exit 1
  fi
fi

TIMESTAMP="$(date +%Y%m%d%H%M%S)"
BACKUP_DIR="${BACKUP_ROOT}/${TIMESTAMP}"

# Create target directories and take a timestamped backup before overwriting.
ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" "
  set -euo pipefail
  mkdir -p '${BACKUP_DIR}'
  if [ '${DEPLOY_FRONTEND}' = true ]; then
    mkdir -p '${TARGET_WWW}'
    if [ -d '${TARGET_WWW}' ]; then
      cp -a '${TARGET_WWW}' '${BACKUP_DIR}/www-todo-system'
    fi
    if [ -f '${HA_CONFIG_DIR}/configuration.yaml' ]; then
      cp -a '${HA_CONFIG_DIR}/configuration.yaml' '${BACKUP_DIR}/configuration.yaml'
    fi
  fi
  if [ '${DEPLOY_BACKEND}' = true ]; then
    mkdir -p '${PYSCRIPT_DIR}' '${BACKEND_DIR}/todo_system'
    if [ -f '${PYSCRIPT_DIR}/todo_services.py' ]; then
      cp -a '${PYSCRIPT_DIR}/todo_services.py' '${BACKUP_DIR}/todo_services.py'
    fi
    if [ -f '${PYSCRIPT_DIR}/assistant_actions.py' ]; then
      cp -a '${PYSCRIPT_DIR}/assistant_actions.py' '${BACKUP_DIR}/assistant_actions.py'
    fi
    if [ -d '${MODULE_DIR}/pyscripts' ]; then
      cp -a '${MODULE_DIR}/pyscripts' '${BACKUP_DIR}/pyscripts'
    fi
  fi
  if [ '${DEPLOY_ASSISTANT}' = true ]; then
    mkdir -p '${SCRIPT_DIR}'
    if [ -f '${SCRIPT_DIR}/assistant_actions.yaml' ]; then
      cp -a '${SCRIPT_DIR}/assistant_actions.yaml' '${BACKUP_DIR}/assistant_actions.yaml'
    fi
  fi
"

# Deploy only code and definitions. Never copy, replace, move, or recreate
# the SQLite database or run migrations during deployment.
if [ "$DEPLOY_BACKEND" = true ]; then
  ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" \
    "if [ -f '${BACKEND_DIR}/data/todo.sqlite' ]; then
       echo 'Preserving existing SQLite database at ${BACKEND_DIR}/data/todo.sqlite'
     else
       echo 'Preserving configured TODO_DB_PATH without creating or moving a database'
     fi"
fi

if [ "$DEPLOY_FRONTEND" = true ]; then
  if [ "$USE_RSYNC" = true ]; then
    rsync -av --delete -e "$RSYNC_SSH" "$FRONTEND_DIR/dist/" "${HA_SSH_TARGET}:${TARGET_WWW}/"
  else
    echo "Remote rsync unavailable; clearing ${TARGET_WWW} and using scp."
    ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" "rm -rf '${TARGET_WWW}' && mkdir -p '${TARGET_WWW}'"
    scp "${SSH_ARGS[@]}" -r "$FRONTEND_DIR/dist/." "${HA_SSH_TARGET}:${TARGET_WWW}/"
  fi
  ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" "
    set -euo pipefail
    cfg='${HA_CONFIG_DIR}/configuration.yaml'
    if [ ! -f \"\$cfg\" ]; then
      echo 'Warning: configuration.yaml not found; skipping panel module_url cache-bust.' >&2
    elif grep -Eq '^[[:space:]]*module_url:[[:space:]]*/local/todo-system/panel\.js(\?[^[:space:]]*)?[[:space:]]*\$' \"\$cfg\"; then
      tmp_cfg=\"\${cfg}.todo_system_tmp\"
      sed -E 's|^([[:space:]]*module_url:[[:space:]]*)/local/todo-system/panel\.js(\?[^[:space:]]*)?[[:space:]]*\$|\1/local/todo-system/panel.js?v=${TIMESTAMP}|' \"\$cfg\" > \"\$tmp_cfg\"
      grep -Fq '/local/todo-system/panel.js?v=${TIMESTAMP}' \"\$tmp_cfg\"
      mv \"\$tmp_cfg\" \"\$cfg\"
      echo 'Updated configuration.yaml panel_custom module_url to /local/todo-system/panel.js?v=${TIMESTAMP}'
    else
      echo 'Warning: no panel_custom module_url for /local/todo-system/panel.js found in configuration.yaml.' >&2
    fi
  "
fi

if [ "$DEPLOY_BACKEND" = true ]; then
  if [ "$USE_RSYNC" = true ]; then
    rsync -av -e "$RSYNC_SSH" \
      "${ROOT_DIR}/ha/pyscript/todo_services.py" \
      "${HA_SSH_TARGET}:${PYSCRIPT_DIR}/"
    rsync -av -e "$RSYNC_SSH" \
      "${ROOT_DIR}/ha/horacio_tailored_components/todo_system_backend/todo_system/" \
      "${HA_SSH_TARGET}:${BACKEND_DIR}/todo_system/"
  else
    scp "${SSH_ARGS[@]}" "${ROOT_DIR}/ha/pyscript/todo_services.py" \
      "${HA_SSH_TARGET}:${PYSCRIPT_DIR}/"
    scp "${SSH_ARGS[@]}" -r \
      "${ROOT_DIR}/ha/horacio_tailored_components/todo_system_backend/todo_system/." \
      "${HA_SSH_TARGET}:${BACKEND_DIR}/todo_system/"
  fi
fi

if [ "$DEPLOY_ASSISTANT" = true ]; then
  if [ "$USE_RSYNC" = true ]; then
    rsync -av -e "$RSYNC_SSH" \
      "${ROOT_DIR}/ha/assistant_actions.yaml" \
      "${HA_SSH_TARGET}:${SCRIPT_DIR}/"
  else
    scp "${SSH_ARGS[@]}" "${ROOT_DIR}/ha/assistant_actions.yaml" \
      "${HA_SSH_TARGET}:${SCRIPT_DIR}/"
  fi
fi

# Disable/remove duplicate provider and obsolete module bundle, then verify layout.
if ! ssh "${SSH_ARGS[@]}" "$HA_SSH_TARGET" "
  set -euo pipefail
  if [ '${DEPLOY_FRONTEND}' = true ]; then
    test -f '${TARGET_WWW}/panel.js'
  fi
  if [ '${DEPLOY_BACKEND}' = true ]; then
    rm -f '${PYSCRIPT_DIR}/assistant_actions.py'
    rm -rf '${MODULE_DIR}/pyscripts'
    test -f '${PYSCRIPT_DIR}/todo_services.py'
    test -d '${BACKEND_DIR}/todo_system'
    test ! -e '${PYSCRIPT_DIR}/assistant_actions.py'
    test ! -e '${MODULE_DIR}/pyscripts'
  fi
  if [ '${DEPLOY_ASSISTANT}' = true ]; then
    test -f '${SCRIPT_DIR}/assistant_actions.yaml'
  fi
"; then
  echo "Deployment verification failed; invoking rollback..." >&2
  rollback_from_backup "${BACKUP_DIR}"
  exit 1
fi

echo "Deployment complete (${MODE}) to ${HA_SSH_TARGET}:${HA_CONFIG_DIR}"
[ "$DEPLOY_FRONTEND" = true ] && echo "  Frontend panel: ${TARGET_WWW}/"
[ "$DEPLOY_FRONTEND" = true ] && echo "  Cache-busted module_url: /local/todo-system/panel.js?v=${TIMESTAMP} (restart Home Assistant to apply)"
[ "$DEPLOY_BACKEND" = true ] && echo "  Pyscript entrypoint: ${PYSCRIPT_DIR}/todo_services.py"
[ "$DEPLOY_BACKEND" = true ] && echo "  Backend package: ${BACKEND_DIR}/todo_system/"
[ "$DEPLOY_ASSISTANT" = true ] && echo "  Assistant scripts: ${SCRIPT_DIR}/assistant_actions.yaml"
echo "Backup saved at ${BACKUP_DIR}. To rollback: ./scripts/deploy_to_ha.sh --rollback '${BACKUP_DIR}'"
echo "Existing SQLite database was not moved or modified."
