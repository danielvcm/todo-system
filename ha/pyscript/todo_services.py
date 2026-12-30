"""Pyscript entry point for the recovered todo-system backend."""
import logging
import sys
from pathlib import Path
from typing import Optional


BACKEND_DIR = "/config/horacio_tailored_components/todo_system_backend"
if BACKEND_DIR in sys.path:
    sys.path.remove(BACKEND_DIR)
sys.path.insert(0, BACKEND_DIR)

from todo_system.config import DB_PATH
from todo_system._utils import DatabaseConnection, safe_json_loads
from todo_system.todo_db import run_migrations
from todo_system.tasks_utils import (
    complete_occurrence,
    create_task,
    delete_task,
    get_task_history,
    list_due,
    update_task,
)
from todo_system.users_utils import get_ha_users, list_users


log = logging.getLogger(__name__)


def _resolved_db_path(db_path: str | Path | None = None) -> str:
    return str(Path(db_path or DB_PATH).resolve())


def _resolve_caller_ha_user_id(context, db_path: str) -> str:
    ha_user_id = getattr(context, "user_id", None)
    if not ha_user_id:
        raise ValueError("authenticated household member required")

    with DatabaseConnection(db_path) as conn:
        row = conn.execute(
            "SELECT ha_user_id FROM users WHERE ha_user_id = ?",
            (ha_user_id,),
        ).fetchone()
    if not row:
        raise ValueError("authenticated household member required")
    return row[0]


@service
async def initialize(db_path: str | None = None):
    """Initialize the configured backend database and synchronize HA users."""
    path = _resolved_db_path(db_path)
    try:
        log.debug("Initializing todo-system backend with db_path=%s", path)
        run_migrations(path)
        await sync_users_from_ha(path)
    except Exception as exc:  # pragma: no cover - defensive logging path
        log.exception("Backend initialization failed", extra={"db_path": path})
        raise RuntimeError(f"backend initialization failed: {exc}") from exc


@service(supports_response="only")
def get_user_by_ha_id(
    ha_user_id: str, db_path: Optional[str] = None
) -> Optional[dict]:
    """Look up a user by HA user_id. Returns user dict or None."""
    with DatabaseConnection(_resolved_db_path(db_path)) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, ha_user_id, username, data FROM users WHERE ha_user_id = ?",
            (ha_user_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        return {
            "id": row[0],
            "ha_user_id": row[1],
            "username": row[2],
            "data": safe_json_loads(row[3]) if row[3] else None,
        }


@service(supports_response="only")
async def sync_users_from_ha(db_path: Optional[str] = None) -> dict:
    """Synchronize Home Assistant users with the configured task database."""
    path = _resolved_db_path(db_path)
    ha_users = await get_ha_users(hass)
    count = 0
    with DatabaseConnection(path) as conn:
        cur = conn.cursor()
        for user in ha_users:
            ha_id = user.get("user_id")
            username = user.get("username")
            if not ha_id or not username:
                continue
            cur.execute("SELECT id FROM users WHERE ha_user_id = ?", (ha_id,))
            if cur.fetchone():
                cur.execute(
                    "UPDATE users SET username = ? WHERE ha_user_id = ?",
                    (username, ha_id),
                )
            else:
                cur.execute(
                    "INSERT INTO users(ha_user_id, username) VALUES(?, ?)",
                    (ha_id, username),
                )
            count += 1
        conn.commit()
    return {"synced": count}


@service(supports_response="only")
def handle_request(action: str, params: dict, context=None) -> dict:
    """Dispatch an action and return its result directly."""
    path = _resolved_db_path()
    params = params or {}
    log.debug("Dispatching todo action %s", action)

    try:
        caller_ha_user_id = _resolve_caller_ha_user_id(context, path)
        if action == "list_due":
            return list_due(
                params.get("date"),
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            )
        if action == "create_task":
            return create_task(
                params.get("task") or {},
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            )
        if action == "update_task":
            return update_task(
                params.get("task_id"),
                params.get("fields") or {},
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            )
        if action == "complete_occurrence":
            return complete_occurrence(
                params.get("task_id"),
                params.get("due_date"),
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            )
        if action == "delete_task":
            return delete_task(
                params.get("task_id"),
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            )
        if action == "get_task_history":
            return get_task_history(
                params.get("task_id"),
                int(params.get("limit", 50)),
                int(params.get("offset", 0)),
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            )
        if action == "list_users":
            return list_users(
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            )
        if action == "list_tasks":
            from todo_system.tasks_utils import list_tasks

            return list_tasks(
                assignee_ha_user_id=params.get("assignee_ha_user_id"),
                date=params.get("date"),
                recurrence=params.get("recurrence", "any"),
                limit=int(params.get("limit", 50)),
                offset=int(params.get("offset", 0)),
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            )
        raise ValueError(f"Unknown action: {action}")
    except Exception as exc:
        log.exception("Todo action failed", extra={"action": action})
        raise RuntimeError(f"todo request failed for {action}: {exc}") from exc
