"""Typed Pyscript assistant adapters for todo-system actions."""
from __future__ import annotations

import logging
import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

try:
    from pyscripts.todo_services import (
        complete_occurrence,
        delete_task,
        get_task_history,
        list_due,
        list_users,
        search_tasks,
        update_task,
    )
    from todo_system.config import DB_PATH
    from todo_system import tasks_utils as _shared_tasks
    from todo_system.todo_db import run_migrations
    from todo_system._utils import with_db
    from todo_system.recurrence import (
        expand,
        local_completion_date,
        next_after_completion_due_date,
        parse_recurrence,
    )
except ImportError:
    from ha.pyscripts.todo_services import (
        complete_occurrence,
        delete_task,
        get_task_history,
        list_due,
        list_users,
        search_tasks,
        update_task,
    )
    from ha.horacio_tailored_components.todo_system_backend.todo_system.config import (
        DB_PATH,
    )
    from ha.horacio_tailored_components.todo_system_backend.todo_system import (
        tasks_utils as _shared_tasks,
    )
    from ha.horacio_tailored_components.todo_system_backend.todo_system.todo_db import (
        run_migrations,
    )
    from ha.horacio_tailored_components.todo_system_backend.todo_system._utils import (
        with_db,
    )
    from ha.horacio_tailored_components.todo_system_backend.todo_system.recurrence import (
        expand,
        local_completion_date,
        next_after_completion_due_date,
        parse_recurrence,
    )

logger = logging.getLogger("todo_system.assistant")

_INTERNAL_ASSISTANT_KEYS = {
    "id",
    "ha_user_id",
    "assignee_ha_user_id",
    "assignee_id",
    "task_system_id",
}


def log_assistant_operation(operation: str, **fields: Any) -> None:
    """Log bounded operation metadata; never accept chat text or credentials."""
    logger.info(
        "assistant action completed",
        extra={"operation": operation, **fields},
    )


def log_assistant_error(operation: str, exc: Exception) -> None:
    """Log an error class without chat text or exception data."""
    logger.error(
        "assistant action failed",
        extra={"operation": operation, "error_type": type(exc).__name__},
    )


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
    for key in _INTERNAL_ASSISTANT_KEYS:
        projected.pop(key, None)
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
            if occurrence.get("completed_at"):
                continue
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


def get_task_history_assistant(
    task_id: int,
    limit: int = 50,
    offset: int = 0,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Return validated, bounded completion history for exactly one task."""
    try:
        effective_db_path = db_path or str(DB_PATH)
        validated_task_id = validate_task_id(task_id)
        if validated_task_id is None:
            raise ValueError("task_id must be a positive integer")

        if isinstance(limit, bool) or type(limit) is not int:
            raise ValueError("limit must be an integer from 1 to 100")
        if limit < 1 or limit > 100:
            raise ValueError("limit must be an integer from 1 to 100")

        if isinstance(offset, bool) or type(offset) is not int:
            raise ValueError("offset must be a non-negative integer")
        if offset < 0:
            raise ValueError("offset must be a non-negative integer")

        run_migrations(effective_db_path)
        with sqlite3.connect(effective_db_path) as conn:
            task = conn.execute(
                "SELECT id FROM tasks WHERE id = ?",
                (validated_task_id,),
            ).fetchone()
        if task is None:
            raise ValueError("task does not exist")

        history = get_task_history(
            validated_task_id,
            limit,
            offset,
            effective_db_path,
        )
        logger.info(
            "retrieved task completion history",
            extra={"task_id": validated_task_id, "limit": limit, "offset": offset},
        )
        return ok(history)
    except (TypeError, ValueError) as exc:
        return error(str(exc))
    except Exception as exc:
        logger.exception("failed to retrieve task completion history")
        return error(f"history retrieval failed: {exc}")


def search_assistant_tasks(
    fields: dict[str, Any],
    db_path: str | None = None,
) -> dict[str, Any]:
    """Validate and execute the bounded, read-only task search."""
    try:
        if not isinstance(fields, dict):
            raise ValueError("search fields must be an object")

        allowed = {
            "query",
            "assignee_username",
            "schedule_status",
            "reference_date",
            "include_completed",
        }
        unknown = sorted(set(fields) - allowed)
        if unknown:
            raise ValueError(f"unsupported search field: {unknown[0]}")

        query = fields.get("query")
        if query is not None:
            if not isinstance(query, str):
                raise ValueError("query must be text")
            query = query.strip()
            if not query:
                raise ValueError("query must contain non-whitespace text")

        assignee_username = fields.get("assignee_username")
        if assignee_username is not None:
            if not isinstance(assignee_username, str) or not assignee_username.strip():
                raise ValueError("assignee_username must be text")
            assignee_username = assignee_username.strip()

        schedule_status = fields.get("schedule_status", "any")
        if schedule_status not in ("any", "unscheduled"):
            raise ValueError("schedule_status must be any or unscheduled")

        reference_date = fields.get("reference_date")
        if reference_date is not None:
            if not is_iso_date(reference_date):
                raise ValueError("reference_date must be a valid ISO date (YYYY-MM-DD)")

        include_completed = fields.get("include_completed", False)
        if type(include_completed) is not bool:
            raise ValueError("include_completed must be a boolean")

        if query is None and assignee_username is None and schedule_status != "unscheduled":
            raise ValueError(
                "at least one narrowing criterion is required: query, assignee_username, or schedule_status=unscheduled"
            )

        effective_db_path = db_path or str(DB_PATH)
        run_migrations(effective_db_path)
        assignee_ha_user_id = None
        if assignee_username is not None:
            with with_db(effective_db_path) as conn:
                rows = conn.execute(
                    "SELECT ha_user_id FROM users "
                    "WHERE lower(username) = lower(?)",
                    (assignee_username,),
                ).fetchall()
            if len(rows) != 1:
                raise ValueError(
                    "assignee_username must match exactly one current household username"
                )
            assignee_ha_user_id = rows[0][0]

        result = search_tasks(
            query=query,
            assignee_ha_user_id=assignee_ha_user_id,
            schedule_status=schedule_status,
            reference_date=reference_date,
            include_completed=include_completed,
            db_path=effective_db_path,
        )

        users = list_users(db_path=effective_db_path).get("users", [])
        username_by_ha_id = {
            user["ha_user_id"]: user["username"]
            for user in users
            if user.get("ha_user_id") and user.get("username")
        }
        projected_tasks = []
        for item in result["tasks"]:
            scope = item["assignment_scope"]
            if scope == "shared":
                sorted_usernames = [
                    (username.lower(), username)
                    for username in set(username_by_ha_id.values())
                ]
                sorted_usernames.sort()
                assignee_usernames = [
                    username for _, username in sorted_usernames
                ]
            elif scope == "individual":
                username = username_by_ha_id.get(item.get("_assignee_ha_user_id"))
                assignee_usernames = [username] if username else []
            else:
                assignee_usernames = []
            projected_tasks.append({
                "task_id": item["task_id"],
                "title": item["title"],
                "description": item["description"],
                "assignment_scope": scope or "unassigned",
                "assignee_usernames": assignee_usernames,
                "due_date": item["due_date"],
                "start_due_date": item["start_due_date"],
                "end_due_date": item["end_due_date"],
                "recurrence_rule": item["recurrence_rule"],
                "matched_due_date": item["matched_due_date"],
                "completed_occurrence": item["completed_occurrence"],
            })

        logger.info(
            "searched assistant tasks",
            extra={
                "has_query": query is not None,
                "has_username_filter": assignee_username is not None,
                "schedule_status": schedule_status,
                "include_completed": include_completed,
            },
        )
        return ok({
            "reference_date": result["reference_date"],
            "truncated": result["truncated"],
            "tasks": projected_tasks,
        })
    except (TypeError, ValueError) as exc:
        return error(str(exc))
    except Exception as exc:
        logger.exception("failed to search assistant tasks")
        return error(f"task search failed: {exc}")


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


def _next_pending_recurrence_date(
    task: dict[str, Any],
    completed_occurrences: list[tuple[str, str]],
) -> str:
    """Find the recurrence occurrence to preserve when recurrence is cleared."""
    rule = parse_recurrence(task.get("recurrence_rule"))
    start = task.get("start_due_date")
    if rule is None or not start:
        raise ValueError("unable to determine the next recurrence date")

    if rule["mode"] == "after_completion":
        next_date = next_after_completion_due_date(
            {
                **task,
                "_completion_dates": [
                    completed_at
                    for _, completed_at in completed_occurrences
                    if completed_at
                ],
            }
        )
        if next_date is None:
            raise ValueError("unable to determine the next recurrence date")
        return next_date

    try:
        candidate = datetime.strptime(start, "%Y-%m-%d").date()
    except (TypeError, ValueError) as exc:
        raise ValueError("recurrence has an invalid start_due_date") from exc

    completed_dates = {due_date for due_date, _ in completed_occurrences}
    for _ in range(len(completed_dates) + 1):
        if candidate.isoformat() not in completed_dates:
            return candidate.isoformat()
        candidate += timedelta(days=rule["interval_days"])

    raise ValueError("unable to determine the next recurrence date")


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


def delete_assistant_task(
    task_id: Any,
    confirmed: Any = False,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Delete a task only after strict affirmative confirmation."""
    try:
        validated_task_id = validate_task_id(task_id)
        if validated_task_id is None:
            raise ValueError("task_id must be a positive integer")

        effective_db_path = db_path or str(DB_PATH)
        run_migrations(effective_db_path)
        with with_db(effective_db_path) as conn:
            row = conn.execute(
                "SELECT title FROM tasks WHERE id = ?",
                (validated_task_id,),
            ).fetchone()
        if row is None:
            raise ValueError("task does not exist")

        if type(confirmed) is not bool or not confirmed:
            raise ValueError("deletion requires confirmed: true")

        delete_task(validated_task_id, db_path=effective_db_path)
        logger.info(
            "deleted assistant task",
            extra={"task_id": validated_task_id},
        )
        return ok({
            "task_id": validated_task_id,
            "title": row[0],
            "deleted": True,
        })
    except (TypeError, ValueError) as exc:
        return error(str(exc))
    except Exception as exc:
        logger.exception("failed to delete assistant task")
        return error(f"task deletion failed: {exc}")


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

        result = _shared_tasks.create_task(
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


def update_assistant_task(
    fields: dict[str, Any],
    db_path: str | None = None,
) -> dict[str, Any]:
    """Validate and atomically apply a partial task update."""
    try:
        if not isinstance(fields, dict):
            raise ValueError("task fields must be an object")

        allowed = {
            "task_id",
            "title",
            "description",
            "assignment_scope",
            "assignee_username",
            "due_date",
            "start_due_date",
            "end_due_date",
            "recurrence_interval_days",
            "recurrence_mode",
            "clear_recurrence",
        }
        unknown = sorted(set(fields) - allowed)
        if unknown:
            raise ValueError(f"unsupported update field: {unknown[0]}")

        fields = dict(fields)
        for date_field in ("due_date", "start_due_date", "end_due_date"):
            if fields.get(date_field) == "":
                fields[date_field] = None

        validated_task_id = validate_task_id(fields.get("task_id"))
        if validated_task_id is None:
            raise ValueError("task_id must be a positive integer")

        editable = set(fields) - {"task_id"}
        actual_editable = any(
            key in editable
            and not (
                key in (
                    "assignment_scope",
                    "assignee_username",
                    "recurrence_interval_days",
                    "recurrence_mode",
                )
                and fields[key] is None
            )
            and not (key == "clear_recurrence" and fields[key] in (None, False))
            for key in editable
        )
        if not actual_editable:
            raise ValueError("at least one editable field must be provided")

        effective_db_path = db_path or str(DB_PATH)
        run_migrations(effective_db_path)
        with with_db(effective_db_path) as conn:
            row = conn.execute(
                "SELECT title, description, assignment_scope, assignee_ha_user_id, "
                "due_date, start_due_date, end_due_date, recurrence_rule "
                "FROM tasks WHERE id = ?",
                (validated_task_id,),
            ).fetchone()
            completed_occurrences = conn.execute(
                "SELECT due_date, completed_at FROM occurrences "
                "WHERE task_id = ? AND completed_at IS NOT NULL",
                (validated_task_id,),
            ).fetchall()

        if row is None:
            raise ValueError("task does not exist")

        title = row[0]
        description = row[1]
        scope = row[2] or "unassigned"
        assignee_ha_user_id = row[3]
        due_date = row[4]
        stored_due_date = row[4]
        start_due_date = row[5]
        end_due_date = row[6]
        recurrence_rule = parse_recurrence(row[7])

        persistence_fields: dict[str, Any] = {}
        updated_fields: list[str] = []

        if "title" in fields:
            if not isinstance(fields["title"], str) or not fields["title"].strip():
                raise ValueError("title must be a non-empty string")
            title = fields["title"].strip()
            persistence_fields["title"] = title
            updated_fields.append("title")

        if "description" in fields:
            if fields["description"] is not None and not isinstance(fields["description"], str):
                raise ValueError("description must be text")
            description = fields["description"]
            persistence_fields["description"] = description
            updated_fields.append("description")

        supplied_due_date = (
            fields.get("due_date")
            if "due_date" in fields and fields["due_date"] is not None
            else None
        )
        if supplied_due_date is not None:
            if not is_iso_date(supplied_due_date):
                raise ValueError("due_date must be a valid ISO date (YYYY-MM-DD)")
            due_date = supplied_due_date
            persistence_fields["due_date"] = due_date
            updated_fields.append("due_date")
        elif "due_date" in fields and fields["due_date"] is None:
            due_date = None
            persistence_fields["due_date"] = None
            updated_fields.append("due_date")

        if "start_due_date" in fields or "end_due_date" in fields:
            start_value = fields.get("start_due_date")
            end_value = fields.get("end_due_date")
            if "start_due_date" in fields and start_value is None:
                start_due_date = None
                end_due_date = None
                persistence_fields["start_due_date"] = None
                persistence_fields["end_due_date"] = None
                updated_fields.extend(
                    ["start_due_date", "end_due_date"]
                    if "end_due_date" not in fields
                    else ["start_due_date"]
                )
            elif "end_due_date" in fields and end_value is None:
                start_due_date = None
                end_due_date = None
                persistence_fields["start_due_date"] = None
                persistence_fields["end_due_date"] = None
                updated_fields.extend(
                    ["end_due_date", "start_due_date"]
                    if "start_due_date" not in fields
                    else ["end_due_date"]
                )
            else:
                if "start_due_date" in fields:
                    if not is_iso_date(start_value):
                        raise ValueError("start_due_date must be a valid ISO date (YYYY-MM-DD)")
                    start_due_date = start_value
                    persistence_fields["start_due_date"] = start_value
                    updated_fields.append("start_due_date")
                if "end_due_date" in fields:
                    if not is_iso_date(end_value):
                        raise ValueError("end_due_date must be a valid ISO date (YYYY-MM-DD)")
                    end_due_date = end_value
                    persistence_fields["end_due_date"] = end_value
                    updated_fields.append("end_due_date")

        clear_recurrence = fields.get("clear_recurrence")
        if clear_recurrence not in (None, False, True):
            raise ValueError("clear_recurrence must be a boolean")
        interval_supplied = (
            "recurrence_interval_days" in fields
            and fields["recurrence_interval_days"] is not None
        )
        mode_supplied = (
            "recurrence_mode" in fields
            and fields["recurrence_mode"] is not None
        )
        if clear_recurrence is True and (interval_supplied or mode_supplied):
            raise ValueError(
                "clear_recurrence cannot be combined with recurrence fields"
            )
        if clear_recurrence is True:
            if recurrence_rule is not None and supplied_due_date is None:
                due_date = _next_pending_recurrence_date(
                    {
                        "start_due_date": start_due_date,
                        "recurrence_rule": recurrence_rule,
                    },
                    completed_occurrences,
                )
                persistence_fields["due_date"] = due_date
                updated_fields.append("due_date")
            recurrence_rule = None
            start_due_date = None
            persistence_fields["recurrence_rule"] = None
            persistence_fields["start_due_date"] = None
            updated_fields.append("recurrence_rule")
        elif interval_supplied or mode_supplied:
            if interval_supplied:
                interval = validate_positive_interval(fields["recurrence_interval_days"])
                if interval is None:
                    raise ValueError("recurrence_interval_days must be a positive integer")
            elif recurrence_rule:
                interval = recurrence_rule["interval_days"]
            else:
                raise ValueError("recurrence_mode requires an existing recurrence")

            mode = (
                fields["recurrence_mode"]
                if mode_supplied
                else (
                    recurrence_rule["mode"]
                    if recurrence_rule
                    else "fixed_interval"
                )
            )
            if mode not in ("fixed_interval", "after_completion"):
                raise ValueError(
                    "recurrence_mode must be fixed_interval or after_completion"
                )
            recurrence_rule = {"interval_days": interval, "mode": mode}
            if not parse_recurrence(recurrence_rule):
                raise ValueError("invalid recurrence rule")
            if supplied_due_date is not None:
                raise ValueError("due_date cannot be combined with recurrence")
            if (
                "start_due_date" not in fields
                and start_due_date is None
                and (due_date is not None or stored_due_date is not None)
            ):
                start_due_date = due_date or stored_due_date
                persistence_fields["start_due_date"] = start_due_date
                updated_fields.append("start_due_date")
            if due_date is not None or "due_date" in fields:
                due_date = None
                persistence_fields["due_date"] = None
                updated_fields.append("due_date")
            if start_due_date is None:
                raise ValueError("recurrence requires a start_due_date")
            persistence_fields["recurrence_rule"] = json.dumps(recurrence_rule)
            updated_fields.append("recurrence_rule")

        if "assignment_scope" in fields and fields["assignment_scope"] is not None:
            scope = fields["assignment_scope"]
            if scope not in ("individual", "shared", "unassigned"):
                raise ValueError("assignment_scope must be individual, shared, or unassigned")
            persistence_fields["assignment_scope"] = scope
            updated_fields.append("assignment_scope")

            if scope == "individual":
                username = fields.get("assignee_username")
                if not isinstance(username, str) or not username:
                    raise ValueError("assignee_username is required for individual assignment")
                with with_db(effective_db_path) as conn:
                    resolved = resolve_username_exact(username, conn)
                if resolved is None:
                    raise ValueError(
                        "assignee_username must exactly match one current household username"
                    )
                assignee_ha_user_id = resolved["ha_user_id"]
                persistence_fields["assignee_ha_user_id"] = assignee_ha_user_id
                updated_fields.append("assignee_username")
            else:
                if fields.get("assignee_username") is not None:
                    raise ValueError(
                        "assignee_username is only valid for individual assignment"
                    )
                assignee_ha_user_id = None
                persistence_fields["assignee_ha_user_id"] = None
        elif "assignee_username" in fields and fields["assignee_username"] is not None:
            raise ValueError(
                "assignment_scope is required when changing assignee_username"
            )

        if due_date is not None:
            if start_due_date is not None or end_due_date is not None or recurrence_rule is not None:
                raise ValueError("due_date cannot be combined with a due window or recurrence")
        elif recurrence_rule is not None:
            if start_due_date is None or end_due_date is not None:
                raise ValueError(
                    "recurrence requires start_due_date and cannot use end_due_date"
                )
        elif start_due_date is not None or end_due_date is not None:
            if start_due_date is None or end_due_date is None:
                raise ValueError("a due window requires both start_due_date and end_due_date")
            if start_due_date > end_due_date:
                raise ValueError("start_due_date must not be after end_due_date")

        if not persistence_fields:
            raise ValueError("at least one editable field must be provided")

        result = update_task(
            validated_task_id,
            persistence_fields,
            db_path=effective_db_path,
        )

        users = list_users(db_path=effective_db_path).get("users", [])
        if scope == "shared":
            assignee_usernames = sorted(
                {user["username"] for user in users if user.get("username")},
                key=lambda username: username.lower(),
            )
        elif scope == "individual":
            assignee_usernames = [
                user["username"]
                for user in users
                if user.get("ha_user_id") == assignee_ha_user_id
            ]
        else:
            assignee_usernames = []

        response = {
            "task_id": validated_task_id,
            "updated_fields": list(dict.fromkeys(updated_fields)),
            "assignment_scope": scope,
            "title": title,
            "assignee_usernames": assignee_usernames,
            "due_date": due_date,
            "start_due_date": start_due_date,
            "end_due_date": end_due_date,
        }
        if recurrence_rule is not None:
            response["recurrence_rule"] = recurrence_rule
        logger.info(
            "updated assistant task",
            extra={"task_id": validated_task_id, "updated_fields": updated_fields},
        )
        return ok(response)
    except (TypeError, ValueError) as exc:
        return error(str(exc))
    except Exception as exc:
        logger.exception("failed to update assistant task")
        return error(f"task update failed: {exc}")
