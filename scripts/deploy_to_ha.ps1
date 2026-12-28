#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND_DIR="$ROOT_DIR/frontend"
HA_CONFIG_DIR="${HA_CONFIG_DIR:-/config}"
TARGET_WWW="$HA_CONFIG_DIR/www/todo-system"
TARGET_PYSCRIPT="$HA_CONFIG_DIR/pyscript"
TARGET_BACKEND="$HA_CONFIG_DIR/horacio_tailored_components/todo_system_backend"

if ! command -v rsync >/dev/null 2>&1; then
  echo "rsync is required. Example: rsync -av --delete $FRONTEND_DIR/dist/ $TARGET_WWW/" >&2
  exit 1
fi

cd "$FRONTEND_DIR"
npm run build
mkdir -p "$TARGET_WWW" "$TARGET_PYSCRIPT" "$TARGET_BACKEND/todo_system"
rsync -av --delete "$FRONTEND_DIR/dist/" "$TARGET_WWW/"
rsync -av "$ROOT_DIR/ha/pyscript/todo_services.py" "$TARGET_PYSCRIPT/"
rsync -av "$ROOT_DIR/ha/horacio_tailored_components/todo_system_backend/todo_system/" \
  "$TARGET_BACKEND/todo_system/"

echo "Deployment complete."
echo "Example: rsync -av --delete $FRONTEND_DIR/dist/ user@ha:/config/www/todo-system/"
echo "Task services deployed under $TARGET_PYSCRIPT and $TARGET_BACKEND/todo_system"
echo "The configured SQLite database was not copied or modified."
