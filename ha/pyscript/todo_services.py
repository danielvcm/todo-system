"""Simple service dispatcher for todo-system pyscripts.

This module provides a minimal `handle_request(action, params, emit)` function
that callers (or a Home Assistant integration) can use to invoke actions and
receive responses via the `emit(event_type, payload)` callback.
"""
from typing import Any, Callable, Optional
import logging


try:
    from .todo_system.todo_db import run_migrations
    from .todo_system._utils import safe_json_loads, DatabaseConnection
    from .todo_system.users_utils import get_ha_users, list_users, create_user
    from .todo_system.tasks_utils import (list_due, create_task, update_task, delete_task,
                                          complete_occurrence, get_task_history)
    from .mocks.decorators import service
    from .mocks.hass import HassMock
    hass = HassMock()

    log = logging.getLogger(__name__)
except (ImportError, SystemError):
    import sys
    if "/config/horacio_tailored_components/todo_system_backend" not in sys.path:
        sys.path.append(
            "/config/horacio_tailored_components/todo_system_backend")
    from todo_system.todo_db import run_migrations
    from todo_system.tasks_utils import (list_due, create_task, update_task, delete_task,
                                         complete_occurrence, get_task_history)
    from todo_system._utils import safe_json_loads, DatabaseConnection
    from todo_system.users_utils import get_ha_users, list_users, create_user


EventEmitter = Callable[[str, dict], Any]


@service
async def initialize(db_path: str | None = None):
    """Initialize backend (run migrations)."""
    try:
        log.debug(f"Initializing todo-system backend with db_path={db_path}")
        run_migrations(db_path)
        await sync_users_from_ha(db_path)
    except Exception as exc:  # pragma: no cover - defensive logging path
        log.error("backend initialization failed", extra={"db_path": db_path})
        raise RuntimeError(f"backend initialization failed: {exc}") from exc


@service(supports_response='only')
def get_user_by_ha_id(ha_user_id: str, db_path: Optional[str] = None) -> Optional[dict]:
    """Look up a user by HA user_id. Returns user dict or None."""
    with DatabaseConnection(db_path) as conn:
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


@service(supports_response='only')
async def sync_users_from_ha(db_path: Optional[str] = None) -> dict:
    """Sync users from HA into the users table.

    ha_users: list of {"user_id": str, "username": str} dicts (simulates HA user context).
    Returns count of upserted users.
    """

    ha_users = await get_ha_users(hass)

    count = 0
    with DatabaseConnection(db_path) as conn:
        cur = conn.cursor()
        for u in ha_users:
            ha_id = u.get("user_id")
            username = u.get("username")
            if not ha_id or not username:
                continue
            # upsert: if exists, update; else insert
            cur.execute(
                "SELECT id FROM users WHERE ha_user_id = ?", (ha_id,)
            )
            if cur.fetchone():
                cur.execute(
                    "UPDATE users SET username = ? WHERE ha_user_id = ?",
                    (username, ha_id),
                )
            else:
                cur.execute(
                    "INSERT INTO users(ha_user_id, username) VALUES(?,?)",
                    (ha_id, username),
                )
            count += 1
        conn.commit()
    return {"synced": count}


@service(supports_response='optional')
def handle_request(action: str, params: dict, emit: EventEmitter | None = None, calling_user_id: Optional[str] = None):
    """Dispatch action and optionally emit events.

    calling_user_id: optional HA user_id for permission context.
    Supported actions: list_due, create_task, update_task, delete_task, complete_occurrence,
                       get_task_history, list_users, create_user.
    """
    log.debug(
        "dispatching todo request",
        extra={"action": action,
               "calling_user_id": calling_user_id, "params": params},
    )

    try:
        if action == "list_due":
            date = params.get("date")
            log.debug(f"Listing due occurrences for date={date}")
            payload = list_due(date)
            if emit:
                emit("todo_response", payload)
            return payload

        if action == "create_task":
            log.debug(f"Creating task with params: {params}")
            task = params.get("task") or {}
            payload = create_task(task)
            if emit:
                emit("todo_response", payload)
            return payload

        if action == "update_task":
            task_id = params.get("task_id")
            fields = params.get("fields") or {}
            payload = update_task(task_id, fields)
            if emit:
                emit("todo_response", payload)
            return payload

        if action == "delete_task":
            task_id = params.get("task_id")
            payload = delete_task(task_id)
            if emit:
                emit("todo_response", payload)
            return payload

        if action == "complete_occurrence":
            task_id = params.get("task_id")
            due_date = params.get("due_date")
            payload = complete_occurrence(task_id, due_date)
            if emit:
                emit("todo_response", payload)
            return payload

        if action == "get_task_history":
            task_id = params.get("task_id")
            limit = int(params.get("limit", 50))
            offset = int(params.get("offset", 0))
            payload = get_task_history(task_id, limit, offset)
            if emit:
                emit("todo_response", payload)
            return payload

        if action == "list_users":
            payload = list_users()
            if emit:
                emit("todo_response", payload)
            return payload

        if action == "create_user":
            ha_user_id = params.get("ha_user_id")
            username = params.get("username")
            payload = create_user(ha_user_id, username)
            if emit:
                emit("todo_response", payload)
            return payload

        raise ValueError(f"Unknown action: {action}")
    except Exception as exc:
        log.error("todo request failed", extra={
                  "action": action, "params": params})
        raise RuntimeError(f"todo request failed for {action}: {exc}") from exc
