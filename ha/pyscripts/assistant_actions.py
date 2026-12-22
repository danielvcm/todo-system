"""Typed Pyscript assistant adapters for todo-system actions."""
from __future__ import annotations

import logging
import json
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    from pyscripts.config import DB_PATH
    from pyscripts.todo_db import run_migrations
    from pyscripts.todo_services import (
        complete_occurrence,
        create_task,
        list_due,
        list_users,
    )
    from pyscripts._utils import with_db
    from pyscripts.recurrence import (
        expand,
        local_completion_date,
        next_after_completion_due_date,
        parse_recurrence,
    )
except ImportError:
    from ha.pyscripts.config import DB_PATH
    from ha.pyscripts.todo_db import run_migrations
    from ha.pyscripts.todo_services import (
        complete_occurrence,
        create_task,
        list_due,
        list_users,
    )
    from ha.pyscripts._utils import with_db
    from ha.pyscripts.recurrence import (
        expand,
        local_completion_date,
        next_after_completion_due_date,
        parse_recurrence,
    )

try:
    import sys

    installed_backend = Path(
        "/config/horacio_tailored_components/todo_system_backend"
    )
    if installed_backend.is_dir() and str(installed_backend) not in sys.path:
        sys.path.insert(0, str(installed_backend))
    from todo_system.config import DB_PATH
except ImportError:
    pass

logger = logging.getLogger("todo_system.assistant")


def ok(data: dict[str, Any]) -> dict[str, Any]:
    return {"status": "ok", "data": data}


def error(message: str) -> dict[str, Any]:
    return {"status": "error", "error": str(message)}


def is_iso_date(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d")
        return parsed.strftime("%Y-%m-%d") == value
    except (TypeError, ValueError):
        return False


def validate_positive_interval(value: Any) -> int | None:
    if isinstance(value, str) and value.isdecimal():
        value = int(value)
    elif isinstance(value, float) and value.is_integer():
        value = int(value)
    if type(value) is not int:
        return None
    return value if value > 0 else None


def validate_task_id(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        task_id = int(value)
    except (TypeError, ValueError):
        return None
    return task_id if task_id > 0 else None


def resolve_username_exact(username: str, db_path_or_conn: Any) -> dict[str, Any] | None:
    if not isinstance(username, str) or not username:
        return None
    conn = db_path_or_conn
    close = False
    if isinstance(db_path_or_conn, (str, Path)):
        import sqlite3

        conn = sqlite3.connect(str(db_path_or_conn))
        close = True
    try:
        rows = conn.execute(
            "SELECT ha_user_id, username FROM users WHERE username = ?",
            (username,),
        ).fetchall()
    finally:
        if close:
            conn.close()
    if len(rows) != 1:
        return None
    return {"ha_user_id": rows[0][0], "username": rows[0][1]}


def project_assistant_task(task: dict[str, Any]) -> dict[str, Any]:
    """Remove internal user/task-system IDs from an assistant-facing task."""
    projected = dict(task)
    projected.pop("id", None)
    projected.pop("ha_user_id", None)
    projected.pop("assignee_ha_user_id", None)
    return projected


def list_household_members(db_path: str | None = None) -> dict[str, Any]:
    try:
        effective_db_path = db_path or str(DB_PATH)
        users = list_users(db_path=effective_db_path).get("users", [])
        members = [{"username": user["username"]} for user in users if user.get("username")]
        logger.info("listed household members")
        return ok({"members": members})
    except Exception as exc:
        logger.exception("failed to list household members")
        return error(f"member retrieval failed: {exc}")


def get_due_assistant_tasks(
    date: str | None = None,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Return due occurrences in the assistant-facing result format."""
    try:
        effective_db_path = db_path or str(DB_PATH)
        query_date = date
        if query_date is None:
            query_date = datetime.now().date().isoformat()
        if not is_iso_date(query_date):
            raise ValueError("date must be a valid ISO date (YYYY-MM-DD)")

        run_migrations(effective_db_path)
        due = list_due(query_date, db_path=effective_db_path)
        users = list_users(db_path=effective_db_path).get("users", [])
        username_by_ha_id = {
            user["ha_user_id"]: user["username"]
            for user in users
            if user.get("ha_user_id") and user.get("username")
        }
        occurrences = []
        for occurrence in due.get("occurrences", []):
            task = occurrence.get("task")
            if not task:
                continue
            scope = task.get("assignment_scope") or "unassigned"
            if scope == "shared":
                assignee_usernames = sorted(
                    set(username_by_ha_id.values()),
                    key=lambda username: username.lower(),
                )
            elif scope == "individual":
                username = username_by_ha_id.get(task.get("assignee_ha_user_id"))
                assignee_usernames = [username] if username else []
            else:
                assignee_usernames = []

            recurrence_rule = parse_recurrence(task.get("recurrence_rule"))
            occurrences.append({
                "occurrence_id": occurrence.get("occurrence_id"),
                "task_id": occurrence["task_id"],
                "title": task["title"],
                "description": task.get("description"),
                "assignment_scope": scope,
                "assignee_usernames": assignee_usernames,
                "due_date": occurrence["due_date"],
                "start_due_date": task.get("start_due_date"),
                "end_due_date": task.get("end_due_date"),
                "recurrence_rule": recurrence_rule,
                "completed": bool(occurrence.get("completed_at")),
                "completed_at": occurrence.get("completed_at"),
            })

        logger.info("listed due assistant tasks", extra={"date": query_date})
        return ok({"date": query_date, "occurrences": occurrences})
    except (TypeError, ValueError) as exc:
        return error(str(exc))
    except Exception as exc:
        logger.exception("failed to list due assistant tasks")
        return error(f"task retrieval failed: {exc}")


def _infer_completion_due_date(
    task: dict[str, Any],
    completion_rows: list[tuple[str, str | None]],
    today: str,
) -> str:
    if task["due_date"]:
        return task["due_date"]

    if task["recurrence_rule"]:
        rule = parse_recurrence(task["recurrence_rule"])
        if rule is None:
            raise ValueError("task has an invalid recurrence rule")
        if rule["mode"] == "after_completion":
            completed_today = [
                (completed_at, occurrence_date)
                for occurrence_date, completed_at in completion_rows
                if completed_at
                and local_completion_date(completed_at).isoformat() == today
            ]
            if completed_today:
                return max(completed_today)[1]

            next_due_date = next_after_completion_due_date(task)
            if next_due_date is None:
                raise ValueError("unable to determine the recurring occurrence date")
            if next_due_date > today:
                raise ValueError(
                    f"the next recurrence is due on {next_due_date}; it is not due yet"
                )
            return next_due_date

        if expand(task, today):
            return today
        raise ValueError(
            "due_date is required because no fixed-interval occurrence is due today"
        )

    if task["start_due_date"] and task["end_due_date"]:
        if task["start_due_date"] <= today <= task["end_due_date"]:
            return today
        raise ValueError(
            "due_date is required because no due-window occurrence is due today"
        )

    if not any(
        (
            task["start_due_date"],
            task["end_due_date"],
        )
    ):
        return today

    raise ValueError("unable to determine the task occurrence date")


def complete_assistant_task(
    task_id: Any,
    due_date: Any = None,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Validate and complete one applicable task occurrence."""
    try:
        effective_db_path = db_path or str(DB_PATH)
        validated_task_id = validate_task_id(task_id)
        if validated_task_id is None:
            raise ValueError("task_id must be a positive integer")
        if due_date is not None and not is_iso_date(due_date):
            raise ValueError("due_date must be a valid ISO date (YYYY-MM-DD)")

        run_migrations(effective_db_path)
        with with_db(effective_db_path) as conn:
            row = conn.execute(
                "SELECT id, due_date, start_due_date, end_due_date, recurrence_rule "
                "FROM tasks WHERE id = ?",
                (validated_task_id,),
            ).fetchone()
            if row is None:
                raise ValueError("task does not exist")

            completion_rows = conn.execute(
                "SELECT due_date, completed_at FROM occurrences "
                "WHERE task_id = ?",
                (validated_task_id,),
            ).fetchall()

        task = {
            "id": row[0],
            "due_date": row[1],
            "start_due_date": row[2],
            "end_due_date": row[3],
            "recurrence_rule": row[4],
            "_completion_dates": [
                completed_at
                for occurrence_date, completed_at in completion_rows
                if completed_at is not None
            ],
        }

        if due_date is None:
            today = datetime.now().date().isoformat()
            due_date = _infer_completion_due_date(task, completion_rows, today)

        applicable = False
        already_completed = any(
            occurrence_date == due_date and completed_at is not None
            for occurrence_date, completed_at in completion_rows
        )
        if already_completed:
            applicable = True
        elif task["due_date"] == due_date:
            applicable = True
        elif task["start_due_date"] and task["end_due_date"]:
            start = datetime.strptime(task["start_due_date"], "%Y-%m-%d").date()
            end = datetime.strptime(task["end_due_date"], "%Y-%m-%d").date()
            target = datetime.strptime(due_date, "%Y-%m-%d").date()
            applicable = start <= target <= end
        elif task["recurrence_rule"]:
            if expand(task, due_date):
                applicable = True
        elif not any(
            (
                task["due_date"],
                task["start_due_date"],
                task["end_due_date"],
                task["recurrence_rule"],
            )
        ):
            applicable = True

        if not applicable:
            raise ValueError("task occurrence is not applicable on the requested due_date")

        result = complete_occurrence(
            validated_task_id,
            due_date,
            db_path=effective_db_path,
        )
        completed = result["completed"]
        response = {
            "task_id": validated_task_id,
            "due_date": due_date,
            "completed": True,
            "completed_at": completed["completed_at"],
        }
        logger.info(
            "completed assistant task occurrence",
            extra={"task_id": validated_task_id, "due_date": due_date},
        )
        return ok(response)
    except (TypeError, ValueError) as exc:
        return error(str(exc))
    except Exception as exc:
        logger.exception("failed to complete assistant task occurrence")
        return error(f"task completion failed: {exc}")


def create_assistant_task(
    fields: dict[str, Any],
    db_path: str | None = None,
) -> dict[str, Any]:
    """Validate an assistant request and create exactly one task."""
    try:
        if not isinstance(fields, dict):
            raise ValueError("task fields must be an object")

        title = fields.get("title")
        if not isinstance(title, str) or not title.strip():
            raise ValueError("title is required and must not be blank")
        title = title.strip()

        description = fields.get("description")
        if description is not None and not isinstance(description, str):
            raise ValueError("description must be text")

        scope = fields.get("assignment_scope", "unassigned")
        if scope not in ("individual", "shared", "unassigned"):
            raise ValueError("assignment_scope must be individual, shared, or unassigned")
        assignee_username = fields.get("assignee_username")
        assignee_ha_user_id = None

        effective_db_path = db_path or str(DB_PATH)
        run_migrations(effective_db_path)
        if scope == "individual":
            if not isinstance(assignee_username, str) or not assignee_username:
                raise ValueError("assignee_username is required for individual assignment")
            with with_db(effective_db_path) as conn:
                resolved = resolve_username_exact(assignee_username, conn)
            if resolved is None:
                raise ValueError("assignee_username must exactly match one current household username")
            assignee_ha_user_id = resolved["ha_user_id"]
            usernames = [resolved["username"]]
        else:
            if assignee_username is not None:
                raise ValueError("assignee_username is only valid for individual assignment")
            if scope == "shared":
                usernames = [
                    user["username"]
                    for user in list_users(effective_db_path)["users"]
                    if user.get("username")
                ]
            else:
                usernames = []

        due_date = fields.get("due_date")
        start_due_date = fields.get("start_due_date")
        end_due_date = fields.get("end_due_date")
        recurrence_interval_days = fields.get("recurrence_interval_days")
        recurrence_mode = fields.get("recurrence_mode")
        for field_name, value in (
            ("due_date", due_date),
            ("start_due_date", start_due_date),
            ("end_due_date", end_due_date),
        ):
            if value is not None and not is_iso_date(value):
                raise ValueError(f"{field_name} must be a valid ISO date (YYYY-MM-DD)")

        recurrence_rule = None
        if recurrence_interval_days is None:
            if recurrence_mode is not None:
                raise ValueError(
                    "recurrence_mode requires recurrence_interval_days"
                )
        else:
            interval = validate_positive_interval(recurrence_interval_days)
            if interval is None:
                raise ValueError(
                    "recurrence_interval_days must be a positive integer"
                )
            mode = recurrence_mode or "fixed_interval"
            if mode not in ("fixed_interval", "after_completion"):
                raise ValueError(
                    "recurrence_mode must be fixed_interval or after_completion"
                )
            recurrence_rule = {"interval_days": interval, "mode": mode}
            if not parse_recurrence(recurrence_rule):
                raise ValueError("invalid recurrence rule")

        if due_date is not None:
            if start_due_date is not None or end_due_date is not None or recurrence_rule is not None:
                raise ValueError("due_date cannot be combined with a due window or recurrence")
        elif recurrence_rule is not None:
            if start_due_date is None or end_due_date is not None:
                raise ValueError("recurrence requires start_due_date and cannot use end_due_date")
        elif start_due_date is not None or end_due_date is not None:
            if start_due_date is None or end_due_date is None:
                raise ValueError("a due window requires both start_due_date and end_due_date")
            if start_due_date > end_due_date:
                raise ValueError("start_due_date must not be after end_due_date")

        result = create_task(
            {
                "title": title,
                "description": description,
                "assignment_scope": scope,
                "assignee_ha_user_id": assignee_ha_user_id,
                "due_date": due_date,
                "start_due_date": start_due_date,
                "end_due_date": end_due_date,
                "recurrence_rule": (
                    json.dumps(recurrence_rule) if recurrence_rule is not None else None
                ),
            },
            db_path=effective_db_path,
        )
        task = result["task"]
        response_data = {
            "task_id": result["created_id"],
            "title": task["title"],
            "assignment_scope": scope,
            "assignee_usernames": usernames,
            "due_date": due_date,
            "start_due_date": start_due_date,
            "end_due_date": end_due_date,
            "recurrence_rule": recurrence_rule,
        }
        logger.info(
            "created assistant task",
            extra={"task_id": result["created_id"], "assignment_scope": scope},
        )
        return ok(response_data)
    except (TypeError, ValueError) as exc:
        return error(str(exc))
    except Exception as exc:
        logger.exception("failed to create assistant task")
        return error(f"task creation failed: {exc}")
