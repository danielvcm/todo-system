"""Pyscript entry point for the recovered todo-system backend."""
import asyncio
import inspect
import json
import logging
import os
import re
import sqlite3
import sys
import time
from collections import deque
from datetime import date, datetime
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
    list_tasks,
    next_pending_recurrence_date,
    skip_occurrence,
    update_task,
)
from todo_system.search_utils import search_tasks as shared_search_tasks
from todo_system.recurrence import parse_recurrence
from todo_system.users_utils import (
    get_ha_users,
    get_user_by_username,
    list_users,
    resolve_current_member,
)


log = logging.getLogger(__name__)


# --- Operational visibility (FR-021) ---------------------------------------
# Metrics are bounded, process-local, reset on Pyscript restart, and are not
# audit data. Labels are fixed; no request data ever enters them.
METRICS_WINDOW_SECONDS = 300
ALERT_DEDUP_SECONDS = 300
_MAX_SAMPLES_PER_LABEL = 5000
# Deployment-specific Home Assistant notification service ("domain.service"),
# e.g. "notify.mobile_app_phone". When empty, alerts are logged but undeliverable.
ALERT_NOTIFY_SERVICE = os.environ.get("TODO_ALERT_NOTIFY_SERVICE", "")

_PANEL_ACTIONS = (
    "list_due",
    "create_task",
    "update_task",
    "complete_occurrence",
    "delete_task",
    "get_task_history",
    "list_users",
    "search_tasks",
    "list_tasks",
    "skip_occurrence",
    "get_operational_status",
)
_ASSISTANT_SERVICES = (
    "todo_list_household_members",
    "todo_search_tasks",
    "todo_create_task",
    "todo_get_due_tasks",
    "todo_complete_task",
    "todo_delete_task",
    "todo_get_task_history",
    "todo_update_task",
    "todo_skip_occurrence",
)
_METRIC_LABELS = (
    tuple(f"panel:{name}" for name in _PANEL_ACTIONS)
    + ("panel:invalid_action",)
    + tuple(f"assistant:{name}" for name in _ASSISTANT_SERVICES)
)
_EXPECTED_ERRORS = (ValueError, TypeError, PermissionError)
_ALERT_CATEGORIES = (
    "backend_initialization",
    "database_unavailable",
    "unexpected_operation_failure",
)

_metrics: dict = {label: deque(maxlen=_MAX_SAMPLES_PER_LABEL) for label in _METRIC_LABELS}
_last_alert_at: dict = {}


class _DatabaseUnavailable(Exception):
    """Fixed-message failure that never carries the database path."""


def _now() -> float:
    return time.monotonic()


def _record_operation(label: str, outcome: str, elapsed_ms: float) -> None:
    samples = _metrics.get(label)
    if samples is None:
        return
    now = _now()
    samples.append((now, elapsed_ms, outcome != "ok"))
    while samples and now - samples[0][0] > METRICS_WINDOW_SECONDS:
        samples.popleft()
    log.info(
        "todo_operation operation=%s outcome=%s elapsed_ms=%.2f",
        label,
        outcome,
        elapsed_ms,
        extra={"operation": label, "outcome": outcome, "elapsed_ms": round(elapsed_ms, 2)},
    )


def _metrics_snapshot() -> dict:
    now = _now()
    snapshot = {}
    for label, samples in _metrics.items():
        recent = [s for s in samples if now - s[0] <= METRICS_WINDOW_SECONDS]
        count = len(recent)
        errors = sum(1 for s in recent if s[2])
        latencies = [s[1] for s in recent]
        snapshot[label] = {
            "request_count": count,
            "error_count": errors,
            "error_rate": (errors / count) if count else 0,
            "mean_latency_ms": (sum(latencies) / count) if count else 0,
            "max_latency_ms": max(latencies) if latencies else 0,
            "throughput_per_minute": count / (METRICS_WINDOW_SECONDS / 60),
        }
    return snapshot


def _failure_category(exc: BaseException) -> str | None:
    """Return the alert category for a critical failure, None when expected."""
    if isinstance(exc, _EXPECTED_ERRORS):
        return None
    if isinstance(exc, (sqlite3.Error, _DatabaseUnavailable)):
        return "database_unavailable"
    return "unexpected_operation_failure"


def _deliver_notification(service_name: str, title: str, message: str) -> None:
    domain, _, name = service_name.partition(".")
    if not domain or not name:
        raise ValueError("notification service must be domain.service")
    result = hass.services.async_call(
        domain, name, {"title": title, "message": message}, blocking=True
    )
    if inspect.isawaitable(result):
        # Pyscript awaits native coroutines implicitly; this covers plain Python.
        asyncio.run(result)


def _alert_critical(category: str, operation: str) -> None:
    """Send an identity-free alert, at most once per category per five minutes."""
    now = _now()
    last = _last_alert_at.get(category)
    if last is not None and now - last < ALERT_DEDUP_SECONDS:
        log.info("todo_alert_suppressed category=%s", category, extra={"category": category})
        return
    _last_alert_at[category] = now
    if not ALERT_NOTIFY_SERVICE:
        log.error(
            "todo_alert_not_delivered category=%s reason=no_notification_service_configured",
            category,
            extra={"category": category},
        )
        return
    try:
        _deliver_notification(
            ALERT_NOTIFY_SERVICE,
            "Todo backend critical failure",
            f"category={category} operation={operation}",
        )
    except Exception as notify_exc:
        log.error(
            "todo_alert_delivery_failed category=%s error_type=%s",
            category,
            type(notify_exc).__name__,
            extra={"category": category},
        )


def _critical_failure(exc: BaseException, operation: str) -> None:
    category = _failure_category(exc)
    if category is None:
        return
    log.error(
        "todo_critical_failure category=%s operation=%s error_type=%s",
        category,
        operation,
        type(exc).__name__,
        extra={"category": category, "operation": operation},
    )
    _alert_critical(category, operation)


def _verify_member_readonly(context, db_path: str) -> str:
    """Verify current membership without ever creating or modifying the database."""
    ha_user_id = getattr(context, "user_id", None)
    if not ha_user_id:
        raise ValueError("authenticated household member required")
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise _DatabaseUnavailable("membership could not be verified") from exc
    try:
        row = conn.execute(
            "SELECT ha_user_id FROM users WHERE ha_user_id = ?", (ha_user_id,)
        ).fetchone()
    except sqlite3.Error as exc:
        raise _DatabaseUnavailable("membership could not be verified") from exc
    finally:
        conn.close()
    if not row:
        raise ValueError("authenticated household member required")
    return row[0]


def _probe_readiness(db_path: str) -> None:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        conn.execute("SELECT 1 FROM tasks LIMIT 1").fetchall()
    finally:
        conn.close()


def _operational_status(context, path: str) -> dict:
    _verify_member_readonly(context, path)
    try:
        _probe_readiness(path)
        status = "ready"
    except Exception as exc:
        log.error(
            "todo_readiness_failed error_type=%s",
            type(exc).__name__,
            extra={"operation": "panel:get_operational_status"},
        )
        status = "not_ready"
    return {"status": status, "metrics": _metrics_snapshot()}


def _run_assistant(label_name: str, impl, **kwargs) -> dict:
    label = f"assistant:{label_name}"
    started = time.perf_counter()
    outcome = "failed"
    try:
        result = impl(**kwargs)
        outcome = "ok" if result.get("status") == "ok" else result.get("_outcome", "rejected")
        result.pop("_outcome", None)
        return result
    finally:
        _record_operation(label, outcome, (time.perf_counter() - started) * 1000)

_ASSISTANT_INTERNAL_KEYS = {
    "ha_user_id",
    "_assignee_ha_user_id",
    "assignee_ha_user_id",
    "completed_by_ha_user_id",
    "skipped_by_ha_user_id",
}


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


def _redact_home_assistant_ids(value):
    if isinstance(value, dict):
        return {
            key: _redact_home_assistant_ids(item)
            for key, item in value.items()
            if key not in _ASSISTANT_INTERNAL_KEYS
        }
    if isinstance(value, list):
        return [_redact_home_assistant_ids(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact_home_assistant_ids(item) for item in value)
    return value


def _assistant_context(context):
    path = _resolved_db_path()
    caller = _resolve_caller_ha_user_id(context, path)
    return path, caller


def _assistant_error(exc: Exception, operation: str) -> dict:
    if isinstance(exc, _EXPECTED_ERRORS):
        return {"status": "error", "error": str(exc), "_outcome": "rejected"}
    _critical_failure(exc, operation)
    return {"status": "error", "error": f"{operation} failed: {exc}", "_outcome": "failed"}


def _assistant_task_id(value) -> int:
    if isinstance(value, bool):
        raise ValueError("task_id must be a positive integer")
    try:
        task_id = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("task_id must be a positive integer") from exc
    if task_id <= 0:
        raise ValueError("task_id must be a positive integer")
    return task_id


def _assistant_iso_date(value, name: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a valid ISO date (YYYY-MM-DD)")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a valid ISO date (YYYY-MM-DD)") from exc
    if parsed.isoformat() != value:
        raise ValueError(f"{name} must be a valid ISO date (YYYY-MM-DD)")
    return value


def _assistant_recurrence(interval, mode, until=None):
    if interval is None:
        if mode is not None:
            raise ValueError("recurrence_mode requires recurrence_interval_days")
        if until not in (None, ""):
            raise ValueError("recurrence_until requires a recurrence interval")
        return None
    if isinstance(interval, str) and re.fullmatch(r"[0-9]+", interval):
        interval = int(interval)
    if type(interval) is not int or interval <= 0:
        raise ValueError("recurrence_interval_days must be a positive integer")
    recurrence_mode = mode or "fixed_interval"
    if recurrence_mode not in ("fixed_interval", "after_completion"):
        raise ValueError("recurrence_mode must be fixed_interval or after_completion")
    recurrence = {"interval_days": interval, "mode": recurrence_mode}
    if until not in (None, ""):
        recurrence["until"] = _assistant_iso_date(until, "recurrence_until")
    return recurrence


def _assistant_usernames(path: str) -> dict[str, str]:
    members = list_users(db_path=path)["users"]
    return {
        member["ha_user_id"]: member["username"]
        for member in members
        if member.get("ha_user_id") and member.get("username")
    }


def _panel_project_task(task: dict, usernames: dict[str, str]) -> dict:
    projected = dict(task)
    scope = projected.get("assignment_scope") or "unassigned"
    projected["assignment_scope"] = scope
    if scope == "shared":
        projected["assignee_usernames"] = sorted(
            set(usernames.values()), key=str.casefold
        )
    elif scope == "individual":
        name = usernames.get(projected.get("assignee_ha_user_id"))
        projected["assignee_username"] = name
    return projected


def _panel_project_due(result: dict, path: str) -> dict:
    usernames = _assistant_usernames(path)
    projected = dict(result)
    projected["occurrences"] = [
        {
            **occurrence,
            "task": _panel_project_task(occurrence["task"], usernames)
            if occurrence.get("task")
            else None,
        }
        for occurrence in result["occurrences"]
    ]
    return projected


def _assistant_occurrence_response(occurrence: dict, usernames: dict[str, str]) -> dict:
    task = occurrence.get("task") or {}
    scope = task.get("assignment_scope") or "unassigned"
    if scope == "shared":
        assignee_usernames = sorted(
            set(usernames.values()), key=lambda name: name.casefold()
        )
    elif scope == "individual":
        name = usernames.get(task.get("assignee_ha_user_id"))
        assignee_usernames = [name] if name else []
    else:
        assignee_usernames = []
    return {
        "occurrence_id": occurrence.get("occurrence_id"),
        "task_id": occurrence["task_id"],
        "title": task.get("title"),
        "description": task.get("description"),
        "assignment_scope": scope,
        "assignee_usernames": assignee_usernames,
        "due_date": occurrence["due_date"],
        "start_due_date": task.get("start_due_date"),
        "end_due_date": task.get("end_due_date"),
        "recurrence_rule": parse_recurrence(task.get("recurrence_rule")),
        "completed": bool(occurrence.get("completed_at")),
        "completed_at": occurrence.get("completed_at"),
    }


def _todo_list_household_members(context=None) -> dict:
    try:
        path, _caller = _assistant_context(context)
        members = [
            {"username": member["username"]}
            for member in list_users(db_path=path)["users"]
            if member.get("username")
        ]
        return {"status": "ok", "data": {"members": members}}
    except Exception as exc:
        return _assistant_error(exc, "member retrieval")


@service(supports_response="only")
def todo_list_household_members(context=None) -> dict:
    return _run_assistant("todo_list_household_members", _todo_list_household_members, context=context)


def _project_search_results(results: dict, path: str) -> dict:
    username_by_id = _assistant_usernames(path)
    projected = []
    for item in results["tasks"]:
        scope = item["assignment_scope"]
        if scope == "shared":
            assignees = sorted(set(username_by_id.values()), key=str.casefold)
        elif scope == "individual":
            username = username_by_id.get(item.get("_assignee_ha_user_id"))
            assignees = [username] if username else []
        else:
            assignees = []
        projected.append({
            "task_id": item["task_id"],
            "title": item["title"],
            "description": item["description"],
            "assignment_scope": scope,
            "assignee_usernames": assignees,
            "due_date": item["due_date"],
            "start_due_date": item["start_due_date"],
            "end_due_date": item["end_due_date"],
            "recurrence_rule": item["recurrence_rule"],
            "matched_due_date": item["matched_due_date"],
            "completed_occurrence": item["completed_occurrence"],
        })
    return {
        "reference_date": results["reference_date"],
        "truncated": results["truncated"],
        "tasks": projected,
    }


def _todo_search_tasks(
    query: str | None = None,
    assignee_username: str | None = None,
    schedule_status: str = "any",
    reference_date: str | None = None,
    include_completed: bool = False,
    limit: int = 10,
    context=None,
) -> dict:
    try:
        path, _caller = _assistant_context(context)
        if reference_date is not None:
            reference_date = _assistant_iso_date(reference_date, "reference_date")
        if (
            query is None
            and assignee_username is None
            and schedule_status != "unscheduled"
        ):
            raise ValueError(
                "at least one narrowing criterion is required: query, "
                "assignee_username, or schedule_status=unscheduled"
            )
        assignee_id = None
        if assignee_username is not None:
            member = get_user_by_username(assignee_username, db_path=path)
            if member is None:
                raise ValueError(
                    "assignee_username must match exactly one current household username"
                )
            assignee_id = member["ha_user_id"]
        results = shared_search_tasks(
            query=query,
            assignee_ha_user_id=assignee_id,
            schedule_status=schedule_status,
            reference_date=reference_date,
            include_completed=include_completed,
            limit=limit,
            db_path=path,
        )
        return {
            "status": "ok",
            "data": _project_search_results(results, path),
        }
    except Exception as exc:
        return _assistant_error(exc, "task search")


@service(supports_response="only")
def todo_search_tasks(
    query: str | None = None,
    assignee_username: str | None = None,
    schedule_status: str = "any",
    reference_date: str | None = None,
    include_completed: bool = False,
    limit: int = 10,
    context=None,
) -> dict:
    return _run_assistant("todo_search_tasks", _todo_search_tasks, query=query, assignee_username=assignee_username, schedule_status=schedule_status, reference_date=reference_date, include_completed=include_completed, limit=limit, context=context)


def _todo_create_task(
    title: str,
    description: str | None = None,
    assignment_scope: str = "unassigned",
    assignee_username: str | None = None,
    due_date: str | None = None,
    start_due_date: str | None = None,
    end_due_date: str | None = None,
    recurrence_interval_days: int | None = None,
    recurrence_mode: str | None = None,
    recurrence_until: str | None = None,
    context=None,
) -> dict:
    try:
        path, _caller = _assistant_context(context)
        if not isinstance(title, str) or not title.strip():
            raise ValueError("title is required and must not be blank")
        if description is not None and not isinstance(description, str):
            raise ValueError("description must be text")
        if assignment_scope not in ("individual", "shared", "unassigned"):
            raise ValueError("assignment_scope must be individual, shared, or unassigned")
        assignee_id = None
        assignee_usernames = []
        if assignment_scope == "individual":
            member = get_user_by_username(assignee_username, db_path=path)
            if member is None:
                raise ValueError(
                    "assignee_username must exactly match one current household username"
                )
            assignee_id = member["ha_user_id"]
            assignee_usernames = [member["username"]]
        elif assignee_username is not None:
            raise ValueError("assignee_username is only valid for individual assignment")
        elif assignment_scope == "shared":
            assignee_usernames = sorted(
                set(_assistant_usernames(path).values()), key=str.casefold
            )
        recurrence = _assistant_recurrence(
            recurrence_interval_days, recurrence_mode, recurrence_until
        )
        for name, value in (
            ("due_date", due_date),
            ("start_due_date", start_due_date),
            ("end_due_date", end_due_date),
        ):
            if value is not None:
                _assistant_iso_date(value, name)
        task = {
            "title": title.strip(),
            "description": description,
            "assignment_scope": assignment_scope,
            "assignee_ha_user_id": assignee_id,
            "due_date": due_date,
            "start_due_date": start_due_date,
            "end_due_date": end_due_date,
            "recurrence_rule": recurrence,
        }
        created = create_task(task, db_path=path, caller_ha_user_id=_caller)
        return {
            "status": "ok",
            "data": {
                "task_id": created["created_id"],
                "title": task["title"],
                "assignment_scope": assignment_scope,
                "assignee_usernames": assignee_usernames,
                "due_date": due_date,
                "start_due_date": start_due_date,
                "end_due_date": end_due_date,
                "recurrence_rule": recurrence,
            },
        }
    except Exception as exc:
        return _assistant_error(exc, "task creation")


@service(supports_response="only")
def todo_create_task(
    title: str,
    description: str | None = None,
    assignment_scope: str = "unassigned",
    assignee_username: str | None = None,
    due_date: str | None = None,
    start_due_date: str | None = None,
    end_due_date: str | None = None,
    recurrence_interval_days: int | None = None,
    recurrence_mode: str | None = None,
    recurrence_until: str | None = None,
    context=None,
) -> dict:
    return _run_assistant("todo_create_task", _todo_create_task, title=title, description=description, assignment_scope=assignment_scope, assignee_username=assignee_username, due_date=due_date, start_due_date=start_due_date, end_due_date=end_due_date, recurrence_interval_days=recurrence_interval_days, recurrence_mode=recurrence_mode, recurrence_until=recurrence_until, context=context)


def _todo_get_due_tasks(date: str | None = None, context=None) -> dict:
    try:
        path, caller = _assistant_context(context)
        query_date = date or datetime.now().astimezone().date().isoformat()
        query_date = _assistant_iso_date(query_date, "date")
        due = list_due(
            query_date,
            db_path=path,
            caller_ha_user_id=caller,
        )
        usernames = _assistant_usernames(path)
        occurrences = [
            _assistant_occurrence_response(item, usernames)
            for item in due["occurrences"]
            if not item.get("completed_at")
        ]
        return {
            "status": "ok",
            "data": {"date": query_date, "occurrences": occurrences},
        }
    except Exception as exc:
        return _assistant_error(exc, "task retrieval")


@service(supports_response="only")
def todo_get_due_tasks(date: str | None = None, context=None) -> dict:
    return _run_assistant("todo_get_due_tasks", _todo_get_due_tasks, date=date, context=context)


def _todo_complete_task(
    task_id: int,
    due_date: str | None = None,
    context=None,
) -> dict:
    try:
        path, caller = _assistant_context(context)
        task_id = _assistant_task_id(task_id)
        if due_date is not None:
            due_date = _assistant_iso_date(due_date, "due_date")
        with DatabaseConnection(path) as conn:
            task_row = conn.execute(
                "SELECT due_date, start_due_date, end_due_date, recurrence_rule "
                "FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        if task_row is None:
            raise ValueError("task does not exist")
        if due_date is None:
            due_date = task_row[0] or datetime.now().astimezone().date().isoformat()
        with DatabaseConnection(path) as conn:
            already_completed = conn.execute(
                "SELECT 1 FROM occurrences "
                "WHERE task_id = ? AND due_date = ? AND completed_at IS NOT NULL",
                (task_id, due_date),
            ).fetchone() is not None
        if not already_completed and any(task_row):
            due_list = list_due(
                due_date,
                db_path=path,
                caller_ha_user_id=None,
            )
            if not any(item["task_id"] == task_id for item in due_list["occurrences"]):
                raise ValueError("task occurrence is not applicable on the requested due_date")
        completion = complete_occurrence(
            task_id,
            due_date,
            db_path=path,
            caller_ha_user_id=caller,
        )
        return {
            "status": "ok",
            "data": {
                "task_id": task_id,
                "due_date": due_date,
                "completed": True,
                "completed_at": completion["completed"]["completed_at"],
                "completed_by_username": completion["completed"][
                    "completed_by_username"
                ],
                "already_completed": completion["already_completed"],
            },
        }
    except Exception as exc:
        return _assistant_error(exc, "task completion")


@service(supports_response="only")
def todo_complete_task(
    task_id: int,
    due_date: str | None = None,
    context=None,
) -> dict:
    return _run_assistant("todo_complete_task", _todo_complete_task, task_id=task_id, due_date=due_date, context=context)


def _todo_delete_task(
    task_id: int,
    confirmed: bool = False,
    context=None,
) -> dict:
    try:
        path, caller = _assistant_context(context)
        task_id = _assistant_task_id(task_id)
        if type(confirmed) is not bool or not confirmed:
            raise ValueError("deletion requires confirmed: true")
        deleted = delete_task(task_id, db_path=path, caller_ha_user_id=caller)
        return {
            "status": "ok",
            "data": {"task_id": task_id, "title": deleted["title"], "deleted": True},
        }
    except Exception as exc:
        return _assistant_error(exc, "task deletion")


@service(supports_response="only")
def todo_delete_task(
    task_id: int,
    confirmed: bool = False,
    context=None,
) -> dict:
    return _run_assistant("todo_delete_task", _todo_delete_task, task_id=task_id, confirmed=confirmed, context=context)


def _todo_get_task_history(
    task_id: int,
    limit: int = 50,
    offset: int = 0,
    context=None,
) -> dict:
    try:
        path, caller = _assistant_context(context)
        task_id = _assistant_task_id(task_id)
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer from 1 to 100")
        if type(offset) is not int or offset < 0:
            raise ValueError("offset must be a non-negative integer")
        history = get_task_history(
            task_id,
            limit,
            offset,
            db_path=path,
            caller_ha_user_id=caller,
        )
        return {"status": "ok", "data": history}
    except Exception as exc:
        return _assistant_error(exc, "history retrieval")


@service(supports_response="only")
def todo_get_task_history(
    task_id: int,
    limit: int = 50,
    offset: int = 0,
    context=None,
) -> dict:
    return _run_assistant("todo_get_task_history", _todo_get_task_history, task_id=task_id, limit=limit, offset=offset, context=context)


def _todo_update_task(
    task_id: int,
    title: str | None = None,
    description: str | None = None,
    assignment_scope: str | None = None,
    assignee_username: str | None = None,
    due_date: str | None = None,
    start_due_date: str | None = None,
    end_due_date: str | None = None,
    recurrence_interval_days: int | None = None,
    recurrence_mode: str | None = None,
    recurrence_until: str | None = None,
    clear_recurrence: bool = False,
    context=None,
) -> dict:
    try:
        path, caller = _assistant_context(context)
        task_id = _assistant_task_id(task_id)
        if type(clear_recurrence) is not bool:
            raise ValueError("clear_recurrence must be a boolean")
        with DatabaseConnection(path) as conn:
            current = conn.execute(
                "SELECT title, assignment_scope, assignee_ha_user_id, due_date, "
                "start_due_date, end_due_date, recurrence_rule "
                "FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        if current is None:
            raise ValueError("task does not exist")
        (
            current_title,
            current_scope,
            current_assignee_id,
            current_due_date,
            current_start_date,
            current_end_date,
            current_rule_value,
        ) = current
        current_rule = (
            json.loads(current_rule_value)
            if current_rule_value
            else None
        )
        fields = {}
        for name, value in (
            ("title", title),
            ("description", description),
            ("assignment_scope", assignment_scope),
            ("due_date", due_date),
            ("start_due_date", start_due_date),
            ("end_due_date", end_due_date),
        ):
            if value is not None:
                fields[name] = value or None if name in (
                    "due_date",
                    "start_due_date",
                    "end_due_date",
                ) else value
        if assignee_username is not None:
            if assignment_scope not in (None, "individual"):
                raise ValueError("assignee_username is only valid for individual assignment")
            member = get_user_by_username(assignee_username, db_path=path)
            if member is None:
                raise ValueError(
                    "assignee_username must exactly match one current household username"
                )
            fields["assignment_scope"] = "individual"
            fields["assignee_ha_user_id"] = member["ha_user_id"]
        if clear_recurrence and (
            recurrence_interval_days is not None
            or recurrence_mode is not None
            or recurrence_until is not None
        ):
            raise ValueError(
                "clear_recurrence cannot be combined with recurrence fields"
            )
        if clear_recurrence:
            if "due_date" not in fields or fields["due_date"] is None:
                due_date_to_keep = current_due_date
                if current_rule is not None:
                    due_date_to_keep = next_pending_recurrence_date(
                        task_id,
                        db_path=path,
                    )
                fields["due_date"] = due_date_to_keep
            fields["start_due_date"] = None
            fields["end_due_date"] = None
            fields["recurrence_rule"] = None
        elif (
            recurrence_interval_days is not None
            or recurrence_mode is not None
            or recurrence_until is not None
        ):
            if recurrence_interval_days is None and current_rule is None:
                if recurrence_mode is not None:
                    raise ValueError("recurrence_mode requires an existing recurrence")
                raise ValueError("recurrence_until requires an existing recurrence")
            if recurrence_interval_days is None and recurrence_mode is None:
                recurrence = dict(current_rule)
            else:
                interval = recurrence_interval_days
                mode = recurrence_mode
                if interval is None:
                    interval = current_rule.get(
                        "interval_days", current_rule.get("interval")
                    )
                elif mode is None and current_rule is not None:
                    mode = current_rule.get("mode")
                recurrence = _assistant_recurrence(interval, mode)
                if current_rule and current_rule.get("until"):
                    recurrence["until"] = current_rule["until"]
            if recurrence_until is not None:
                if recurrence_until == "":
                    recurrence.pop("until", None)
                else:
                    recurrence["until"] = _assistant_iso_date(
                        recurrence_until,
                        "recurrence_until",
                    )
            recurrence = parse_recurrence(recurrence)
            fields["recurrence_rule"] = recurrence
            if (
                recurrence_interval_days is not None
                or recurrence_mode is not None
            ):
                if "start_due_date" not in fields and current_start_date is None:
                    if current_due_date is not None:
                        fields["start_due_date"] = current_due_date
                        fields["due_date"] = None
                elif fields.get("start_due_date") is not None:
                    fields["due_date"] = None
        if not fields:
            raise ValueError("at least one editable field must be provided")
        updated = update_task(
            task_id,
            fields,
            db_path=path,
            caller_ha_user_id=caller,
        )
        with DatabaseConnection(path) as conn:
            updated_task = conn.execute(
                "SELECT title, assignment_scope, assignee_ha_user_id, due_date, "
                "start_due_date, end_due_date, recurrence_rule "
                "FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        (
            updated_title,
            updated_scope,
            updated_assignee_id,
            updated_due_date,
            updated_start_date,
            updated_end_date,
            updated_rule_value,
        ) = updated_task
        usernames_by_id = _assistant_usernames(path)
        if updated_scope == "shared":
            assignee_usernames = sorted(
                set(usernames_by_id.values()), key=str.casefold
            )
        elif updated_scope == "individual":
            username = usernames_by_id.get(updated_assignee_id)
            assignee_usernames = [username] if username else []
        else:
            assignee_usernames = []
        updated_fields = [
            "assignee_username" if name == "assignee_ha_user_id" else name
            for name in updated["fields"]
        ]
        if fields.get("assignment_scope") is not None:
            updated_fields.append("assignee_username")
        data = {
            "task_id": task_id,
            "updated_fields": list(dict.fromkeys(updated_fields)),
            "assignment_scope": updated_scope,
            "title": updated_title,
            "assignee_usernames": assignee_usernames,
            "due_date": updated_due_date,
            "start_due_date": updated_start_date,
            "end_due_date": updated_end_date,
        }
        if updated_rule_value:
            data["recurrence_rule"] = json.loads(updated_rule_value)
        return {
            "status": "ok",
            "data": data,
        }
    except Exception as exc:
        return _assistant_error(exc, "task update")


@service(supports_response="only")
def todo_update_task(
    task_id: int,
    title: str | None = None,
    description: str | None = None,
    assignment_scope: str | None = None,
    assignee_username: str | None = None,
    due_date: str | None = None,
    start_due_date: str | None = None,
    end_due_date: str | None = None,
    recurrence_interval_days: int | None = None,
    recurrence_mode: str | None = None,
    recurrence_until: str | None = None,
    clear_recurrence: bool = False,
    context=None,
) -> dict:
    return _run_assistant("todo_update_task", _todo_update_task, task_id=task_id, title=title, description=description, assignment_scope=assignment_scope, assignee_username=assignee_username, due_date=due_date, start_due_date=start_due_date, end_due_date=end_due_date, recurrence_interval_days=recurrence_interval_days, recurrence_mode=recurrence_mode, recurrence_until=recurrence_until, clear_recurrence=clear_recurrence, context=context)


def _todo_skip_occurrence(
    task_id: int,
    due_date: str,
    context=None,
) -> dict:
    try:
        path, caller = _assistant_context(context)
        task_id = _assistant_task_id(task_id)
        due_date = _assistant_iso_date(due_date, "due_date")
        result = skip_occurrence(
            task_id,
            due_date,
            db_path=path,
            caller_ha_user_id=caller,
            action_date=datetime.now().astimezone().date().isoformat(),
        )
        return {
            "status": "ok",
            "data": {
                "task_id": task_id,
                "due_date": result["skipped"]["due_date"],
                "skipped": True,
                "next_due_date": result["next_due_date"],
            },
        }
    except Exception as exc:
        return _assistant_error(exc, "occurrence skip")


@service(supports_response="only")
def todo_skip_occurrence(
    task_id: int,
    due_date: str,
    context=None,
) -> dict:
    return _run_assistant("todo_skip_occurrence", _todo_skip_occurrence, task_id=task_id, due_date=due_date, context=context)


@service
async def initialize(db_path: str | None = None):
    """Initialize the configured backend database and synchronize HA users."""
    path = _resolved_db_path(db_path)
    try:
        log.debug("Initializing todo-system backend")
        run_migrations(path)
        await sync_users_from_ha(path)
    except Exception as exc:  # pragma: no cover - defensive logging path
        log.error("Backend initialization failed error_type=%s", type(exc).__name__)
        category = "database_unavailable" if isinstance(exc, sqlite3.Error) else "backend_initialization"
        log.error("todo_critical_failure category=%s operation=initialize", category)
        _alert_critical(category, "initialize")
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


def _handle_request_impl(action: str, params: dict, context=None) -> dict:
    path = _resolved_db_path()
    params = params or {}

    try:
        if action == "get_operational_status":
            return _operational_status(context, path)
        caller_ha_user_id = _resolve_caller_ha_user_id(context, path)
        if action == "list_due":
            return _redact_home_assistant_ids(_panel_project_due(list_due(
                params.get("date"),
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            ), path))
        if action == "create_task":
            result = create_task(
                params.get("task") or {},
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            )
            result["task"] = _panel_project_task(
                result["task"],
                _assistant_usernames(path),
            )
            return _redact_home_assistant_ids(result)
        if action == "update_task":
            return _redact_home_assistant_ids(update_task(
                params.get("task_id"),
                params.get("fields") or {},
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            ))
        if action == "complete_occurrence":
            return _redact_home_assistant_ids(complete_occurrence(
                params.get("task_id"),
                params.get("due_date"),
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            ))
        if action == "delete_task":
            return _redact_home_assistant_ids(delete_task(
                params.get("task_id"),
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            ))
        if action == "get_task_history":
            return _redact_home_assistant_ids(get_task_history(
                params.get("task_id"),
                int(params.get("limit", 50)),
                int(params.get("offset", 0)),
                from_date=params.get("from_date"),
                to_date=params.get("to_date"),
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            ))
        if action == "list_users":
            return _redact_home_assistant_ids(list_users(
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            ))
        if action == "list_tasks":
            return _redact_home_assistant_ids(list_tasks(
                assignee_username=params.get("assignee_username"),
                assignment_scope=params.get("assignment_scope"),
                date=params.get("date"),
                recurrence=params.get("recurrence", "any"),
                query=params.get("query"),
                limit=int(params.get("limit", 50)),
                offset=int(params.get("offset", 0)),
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
            ))
        if action == "search_tasks":
            assignee_id = params.get("assignee_ha_user_id")
            if params.get("assignee_username") is not None:
                assignee_id = resolve_current_member(
                    params["assignee_username"], db_path=path
                )["ha_user_id"]
            results = shared_search_tasks(
                query=params.get("query"),
                assignee_ha_user_id=assignee_id,
                schedule_status=params.get("schedule_status", "any"),
                reference_date=params.get("reference_date"),
                include_completed=params.get("include_completed", False),
                limit=params.get("limit", 10),
                db_path=path,
            )
            return _redact_home_assistant_ids(_project_search_results(results, path))
        if action == "skip_occurrence":
            return _redact_home_assistant_ids(skip_occurrence(
                params.get("task_id"),
                params.get("due_date"),
                db_path=path,
                caller_ha_user_id=caller_ha_user_id,
                action_date=datetime.now().astimezone().date().isoformat(),
            ))
        raise ValueError(f"Unknown action: {action}")
    except Exception as exc:
        raise RuntimeError(f"todo request failed for {action}: {exc}") from exc



@service(supports_response="only")
def handle_request(action: str, params: dict, context=None) -> dict:
    """Dispatch an action and return its result directly."""
    label = f"panel:{action}" if action in _PANEL_ACTIONS else "panel:invalid_action"
    started = time.perf_counter()
    outcome = "failed"
    try:
        result = _handle_request_impl(action, params, context=context)
        outcome = "ok"
        return result
    except Exception as exc:
        cause = exc.__cause__ or exc
        if _failure_category(cause) is None:
            outcome = "rejected"
        else:
            _critical_failure(cause, label)
        raise
    finally:
        _record_operation(label, outcome, (time.perf_counter() - started) * 1000)
