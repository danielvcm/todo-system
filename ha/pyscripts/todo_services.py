"""Simple service dispatcher for todo-system pyscripts.

This module provides a minimal `handle_request(action, params, emit)` function
that callers (or a Home Assistant integration) can use to invoke actions and
receive responses via the `emit(event_type, payload)` callback.
"""
from typing import Any, Callable, Optional
from datetime import date, datetime, timedelta
import json
import logging
import sys
from pathlib import Path

_BACKEND_DIRS = (
    Path(__file__).resolve().parents[3]
    / "horacio_tailored_components"
    / "todo_system_backend",
    Path("/config/horacio_tailored_components/todo_system_backend"),
    Path(__file__).resolve().parents[1]
    / "horacio_tailored_components"
    / "todo_system_backend",
)
for _backend_dir in _BACKEND_DIRS:
    if _backend_dir.is_dir():
        if str(_backend_dir) not in sys.path:
            sys.path.insert(0, str(_backend_dir))
        break

try:
    if __package__ == "ha.pyscripts":
        from ha.horacio_tailored_components.todo_system_backend.todo_system import (
            tasks_utils as _shared_tasks,
            users_utils as _shared_users,
        )
        from ha.horacio_tailored_components.todo_system_backend.todo_system._utils import (
            DatabaseConnection as _SharedDatabaseConnection,
            safe_json_loads as _shared_safe_json_loads,
        )
        from ha.horacio_tailored_components.todo_system_backend.todo_system.search_utils import (
            search_tasks as _shared_search_tasks,
        )
        from ha.horacio_tailored_components.todo_system_backend.todo_system.todo_db import (
            run_migrations as _shared_run_migrations,
        )
        from ha.horacio_tailored_components.todo_system_backend.todo_system.config import (
            DB_PATH as _SHARED_DB_PATH,
        )
    else:
        from todo_system import tasks_utils as _shared_tasks
        from todo_system import users_utils as _shared_users
        from todo_system._utils import (
            DatabaseConnection as _SharedDatabaseConnection,
            safe_json_loads as _shared_safe_json_loads,
        )
        from todo_system.search_utils import search_tasks as _shared_search_tasks
        from todo_system.todo_db import run_migrations as _shared_run_migrations
        from todo_system.config import DB_PATH as _SHARED_DB_PATH
except ImportError as exc:
    raise ImportError(
        "The shared todo_system backend must be installed before pyscripts"
    ) from exc


def _shared_db_path(db_path: Optional[str] = None) -> str:
    return str(Path(db_path or _SHARED_DB_PATH).resolve())


with_db = _SharedDatabaseConnection
safe_json_loads = _shared_safe_json_loads

logger = logging.getLogger("todo_system")


EventEmitter = Callable[[str, dict], Any]


def initialize(db_path: str | None = None):
    """Initialize backend (run migrations)."""
    try:
        run_migrations(db_path)
    except Exception as exc:  # pragma: no cover - defensive logging path
        logger.exception("backend initialization failed", extra={"db_path": db_path})
        raise RuntimeError(f"backend initialization failed: {exc}") from exc


def list_due(date: str, db_path: Optional[str] = None) -> dict:
    """Return deduped list of occurrences and tasks applicable for `date`.

    Result format: {"date": date, "occurrences": [ ... ]}
    Each occurrence: {"occurrence_id": int|None, "task_id": int, "due_date": date, "completed_at": str|None, "task": {...}}
    """
    occurrences_out = []
    seen = set()
    with with_db(db_path) as conn:
        cur = conn.cursor()
        # persisted occurrences for date
        cur.execute(
            "SELECT id, task_id, due_date, completed_at, data FROM occurrences WHERE due_date = ?",
            (date,),
        )
        for row in cur.fetchall():
            occ_id, task_id, due_date, completed_at, data = row
            # fetch task
            cur.execute("SELECT id, title, description, assignment_scope, assignee_ha_user_id, due_date, start_due_date, end_due_date, recurrence_rule, meta FROM tasks WHERE id = ?", (task_id,))
            trow = cur.fetchone()
            task = None
            if trow:
                task = {
                    "id": trow[0],
                    "title": trow[1],
                    "description": trow[2],
                    "assignment_scope": trow[3],
                    "assignee_ha_user_id": trow[4],
                    "due_date": trow[5],
                    "start_due_date": trow[6],
                    "end_due_date": trow[7],
                    "recurrence_rule": trow[8],
                    "meta": safe_json_loads(trow[9]) if trow[9] else None,
                }
            key = (task_id, due_date)
            if key in seen:
                continue
            seen.add(key)
            occurrences_out.append({
                "occurrence_id": occ_id,
                "task_id": task_id,
                "due_date": due_date,
                "completed_at": completed_at,
                "task": task,
            })

        # now scan tasks to find implicit occurrences
        cur.execute(
            "SELECT id, title, description, assignment_scope, assignee_ha_user_id, due_date, start_due_date, end_due_date, recurrence_rule, meta FROM tasks"
        )
        for trow in cur.fetchall():
            task = {
                "id": trow[0],
                "title": trow[1],
                "description": trow[2],
                "assignment_scope": trow[3],
                "assignee_ha_user_id": trow[4],
                "due_date": trow[5],
                "start_due_date": trow[6],
                "end_due_date": trow[7],
                "recurrence_rule": trow[8],
                "meta": safe_json_loads(trow[9]) if trow[9] else None,
            }
            cur.execute(
                "SELECT due_date, completed_at FROM occurrences "
                "WHERE task_id = ? AND completed_at IS NOT NULL",
                (task["id"],),
            )
            task["_completion_dates"] = [
                row[1] or row[0]
                for row in cur.fetchall()
            ]

            # explicit single due_date
            if task.get("due_date") == date:
                key = (task["id"], date)
                if key not in seen:
                    seen.add(key)
                    occurrences_out.append({
                        "occurrence_id": None,
                        "task_id": task["id"],
                        "due_date": date,
                        "completed_at": None,
                        "task": task,
                    })
                continue

            # interval support: start_due_date <= date <= end_due_date
            if task.get("start_due_date") and task.get("end_due_date"):
                try:
                    from datetime import date as _date, datetime as _dt

                    start = _dt.fromisoformat(task["start_due_date"]).date()
                    end = _dt.fromisoformat(task["end_due_date"]).date()
                    target = _dt.fromisoformat(date).date()
                    if start <= target <= end:
                        key = (task["id"], date)
                        if key not in seen:
                            seen.add(key)
                            occurrences_out.append({
                                "occurrence_id": None,
                                "task_id": task["id"],
                                "due_date": date,
                                "completed_at": None,
                                "task": task,
                            })
                        continue
                except Exception:
                    pass

            # recurrence rules
            if task.get("recurrence_rule"):
                try:
                    expanded = expand(task, date)
                    if expanded:
                        key = (task["id"], date)
                        if key not in seen:
                            seen.add(key)
                            occurrences_out.append({
                                "occurrence_id": None,
                                "task_id": task["id"],
                                "due_date": date,
                                "completed_at": None,
                                "task": task,
                            })
                except Exception:
                    pass

    return {"date": date, "occurrences": occurrences_out}


def _validate_dates(task: dict) -> None:
    from datetime import datetime

    for key in ("due_date", "start_due_date", "end_due_date"):
        if task.get(key):
            # will raise ValueError if invalid
            datetime.fromisoformat(task[key])


def create_task(task: dict, db_path: Optional[str] = None) -> dict:
    """Insert a new task with basic validation and return created record."""
    if not task.get("title"):
        raise ValueError("title is required")
    assignment_scope = task.get("assignment_scope")
    if assignment_scope not in (None, "individual", "shared", "unassigned"):
        raise ValueError("invalid assignment_scope")
    if assignment_scope is None:
        assignment_scope = "individual" if task.get("assignee_ha_user_id") else "unassigned"
    if assignment_scope == "individual" and not task.get("assignee_ha_user_id"):
        raise ValueError("individual tasks require an assignee")
    if assignment_scope in ("shared", "unassigned"):
        task = {**task, "assignee_ha_user_id": None}
    # validate dates
    _validate_dates(task)
    # validate start <= end when both provided
    if task.get("start_due_date") and task.get("end_due_date"):
        from datetime import datetime as _dt

        s = _dt.fromisoformat(task["start_due_date"]).date()
        e = _dt.fromisoformat(task["end_due_date"]).date()
        if s > e:
            raise ValueError("start_due_date must be <= end_due_date")
    # validate recurrence_rule is JSON if present
    if task.get("recurrence_rule"):
        try:
            json.loads(task["recurrence_rule"])
        except Exception:
            raise ValueError("invalid recurrence_rule: must be JSON")

    with with_db(db_path) as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO tasks(title, description, assignment_scope, assignee_ha_user_id, due_date, start_due_date, end_due_date, recurrence_rule, meta) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                task.get("title"),
                task.get("description"),
                assignment_scope,
                task.get("assignee_ha_user_id"),
                task.get("due_date"),
                task.get("start_due_date"),
                task.get("end_due_date"),
                task.get("recurrence_rule"),
                json.dumps(task.get("meta")) if task.get("meta") is not None else None,
            ),
        )
        conn.commit()
        task_id = cur.lastrowid
    return {"created_id": task_id, "task": {**task, "id": task_id, "assignment_scope": assignment_scope}}


def update_task(task_id: int, fields: dict, db_path: Optional[str] = None) -> dict:
    if not task_id:
        raise ValueError("task_id required")
    # validate dates if present
    _validate_dates(fields)
    # if both start and end included in fields, validate ordering
    if fields.get("start_due_date") and fields.get("end_due_date"):
        from datetime import datetime as _dt

        s = _dt.fromisoformat(fields["start_due_date"]).date()
        e = _dt.fromisoformat(fields["end_due_date"]).date()
        if s > e:
            raise ValueError("start_due_date must be <= end_due_date")

    if fields.get("recurrence_rule"):
        try:
            json.loads(fields["recurrence_rule"])
        except Exception:
            raise ValueError("invalid recurrence_rule: must be JSON")

    cols = []
    vals = []
    for k, v in fields.items():
        cols.append(f"{k} = ?")
        if k == "meta":
            vals.append(json.dumps(v) if v is not None else None)
        else:
            vals.append(v)
    vals.append(task_id)
    sql = f"UPDATE tasks SET {', '.join(cols)} WHERE id = ?"
    with with_db(db_path) as conn:
        cur = conn.cursor()
        cur.execute(sql, tuple(vals))
        conn.commit()
    return {"updated_id": task_id, "fields": fields}


def delete_task(task_id: int, db_path: Optional[str] = None) -> dict:
    if not task_id:
        raise ValueError("task_id required")
    with with_db(db_path) as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.commit()
    return {"deleted_id": task_id}


def complete_occurrence(task_id: int, due_date: str, db_path: Optional[str] = None) -> dict:
    """Mark an occurrence completed; create if missing. Return updated occurrence."""
    if not task_id:
        raise ValueError("task_id required")
    if not due_date:
        raise ValueError("due_date required")

    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).isoformat()

    with with_db(db_path) as conn:
        cur = conn.cursor()
        # check if occurrence exists
        cur.execute(
            "SELECT id, completed_at FROM occurrences WHERE task_id = ? AND due_date = ?",
            (task_id, due_date),
        )
        row = cur.fetchone()

        if row:
            occ_id = row[0]
            # Repeated completion is idempotent and keeps the original timestamp.
            cur.execute(
                "UPDATE occurrences "
                "SET completed_at = COALESCE(completed_at, ?) "
                "WHERE id = ?",
                (now, occ_id),
            )
        else:
            # create new
            cur.execute(
                "INSERT INTO occurrences(task_id, due_date, completed_at) VALUES(?,?,?)",
                (task_id, due_date, now),
            )
            occ_id = cur.lastrowid

        conn.commit()

        # fetch and return
        cur.execute(
            "SELECT id, task_id, due_date, completed_at FROM occurrences WHERE id = ?",
            (occ_id,),
        )
        occ = cur.fetchone()
        return {
            "completed": {
                "occurrence_id": occ[0],
                "task_id": occ[1],
                "due_date": occ[2],
                "completed_at": occ[3],
            }
        }


def _closest_occurrence_date(
    occurrence_rows: list[tuple[str, str | None]], target: date
) -> tuple[str | None, str | None]:
    candidates = []
    for due_date, completed_at in occurrence_rows:
        try:
            parsed_date = datetime.strptime(due_date, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            continue
        candidates.append(
            (abs((parsed_date - target).days), due_date, completed_at)
        )
    if not candidates:
        return None, None
    candidates.sort()
    return candidates[0][1], candidates[0][2]


def _nearest_open_window_date(
    start_date: date,
    end_date: date,
    target: date,
    completed_dates: set[str],
) -> str | None:
    anchor = max(start_date, min(target, end_date))
    for offset in range(len(completed_dates) + 1):
        candidates = []
        before = anchor - timedelta(days=offset)
        after = anchor + timedelta(days=offset)
        if before >= start_date and before <= end_date:
            before_text = before.isoformat()
            if before_text not in completed_dates:
                candidates.append(
                    (abs((before - target).days), before_text)
                )
        if after >= start_date and after <= end_date:
            after_text = after.isoformat()
            if after_text not in completed_dates:
                candidates.append(
                    (abs((after - target).days), after_text)
                )
        if candidates:
            candidates.sort()
            return candidates[0][1]
    return None


def _nearest_open_fixed_date(
    start_date: date,
    interval_days: int,
    target: date,
    completed_dates: set[str],
) -> str | None:
    if target < start_date:
        previous = None
        following = start_date
    else:
        elapsed = (target - start_date).days
        previous = start_date + timedelta(
            days=(elapsed // interval_days) * interval_days
        )
        following = (
            previous
            if previous == target
            else previous + timedelta(days=interval_days)
        )

    for offset in range(len(completed_dates) + 2):
        candidates = []
        if previous is not None:
            candidate = previous - timedelta(days=offset * interval_days)
            if candidate >= start_date and candidate.isoformat() not in completed_dates:
                candidates.append(
                    (abs((candidate - target).days), candidate.isoformat())
                )
        candidate = following + timedelta(days=offset * interval_days)
        if candidate.isoformat() not in completed_dates:
            candidates.append(
                (abs((candidate - target).days), candidate.isoformat())
            )
        if candidates:
            candidates.sort()
            return candidates[0][1]
    return None


def search_tasks(
    query: Optional[str] = None,
    assignee_ha_user_id: Optional[str] = None,
    schedule_status: str = "any",
    reference_date: Optional[str] = None,
    include_completed: bool = False,
    db_path: Optional[str] = None,
) -> dict:
    """Return bounded task candidates with their closest relevant due date."""
    if schedule_status not in ("any", "unscheduled"):
        raise ValueError("invalid schedule_status")
    if type(include_completed) is not bool:
        raise ValueError("include_completed must be a boolean")

    target = datetime.now().astimezone().date()
    if reference_date:
        target = datetime.strptime(reference_date, "%Y-%m-%d").date()

    with with_db(db_path) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, title, description, assignment_scope, assignee_ha_user_id, "
            "due_date, start_due_date, end_due_date, recurrence_rule, meta "
            "FROM tasks"
        )
        rows = cur.fetchall()
        ranked_results = []

        for row in rows:
            (
                task_id,
                title,
                description,
                scope,
                assignee_id,
                due_date,
                start,
                end,
                rule_json,
                meta,
            ) = row
            if query is not None and query.casefold() not in title.casefold():
                continue
            if assignee_ha_user_id:
                if scope == "individual" and assignee_id != assignee_ha_user_id:
                    continue
                if scope not in ("individual", "shared"):
                    continue

            unscheduled = not any((due_date, start, end, rule_json))
            if schedule_status == "unscheduled" and not unscheduled:
                continue

            cur.execute(
                "SELECT due_date, completed_at FROM occurrences "
                "WHERE task_id = ? AND completed_at IS NOT NULL",
                (task_id,),
            )
            completed_rows = cur.fetchall()
            completed_by_date = {
                occurrence_date: completed_at
                for occurrence_date, completed_at in completed_rows
            }
            completed_dates = set(completed_by_date.keys())
            matched_due_date = None
            completed_occurrence = None
            has_open_work = False

            if unscheduled:
                if completed_rows:
                    if not include_completed:
                        continue
                    completed_date, timestamp = _closest_occurrence_date(
                        completed_rows, target
                    )
                    if completed_date is None:
                        continue
                    completed_occurrence = {
                        "due_date": completed_date,
                        "completed_at": timestamp,
                    }
                else:
                    has_open_work = True
            else:
                open_due_date = None
                completed_candidates = []

                if due_date:
                    if due_date in completed_dates:
                        completed_candidates = [
                            (due_date, completed_by_date[due_date])
                        ]
                    else:
                        open_due_date = due_date
                elif start and end:
                    try:
                        start_date = datetime.strptime(start, "%Y-%m-%d").date()
                        end_date = datetime.strptime(end, "%Y-%m-%d").date()
                        if start_date > end_date:
                            continue
                        open_due_date = _nearest_open_window_date(
                            start_date,
                            end_date,
                            target,
                            completed_dates,
                        )
                        completed_candidates = [
                            (occurrence_date, timestamp)
                            for occurrence_date, timestamp in completed_rows
                            if occurrence_date >= start and occurrence_date <= end
                        ]
                    except (TypeError, ValueError):
                        continue
                elif rule_json:
                    rule = parse_recurrence(rule_json)
                    if rule is None or not start:
                        continue
                    try:
                        start_date = datetime.strptime(start, "%Y-%m-%d").date()
                    except (TypeError, ValueError):
                        continue
                    task = {
                        "id": task_id,
                        "due_date": due_date,
                        "start_due_date": start,
                        "end_due_date": end,
                        "recurrence_rule": rule_json,
                        "_completion_dates": [
                            timestamp
                            for _, timestamp in completed_rows
                            if timestamp
                        ],
                    }
                    if rule["mode"] == "after_completion":
                        open_due_date = next_after_completion_due_date(task)
                    else:
                        open_due_date = _nearest_open_fixed_date(
                            start_date,
                            rule["interval_days"],
                            target,
                            completed_dates,
                        )
                    if open_due_date in completed_dates:
                        open_due_date = None

                    for occurrence_date, timestamp in completed_rows:
                        try:
                            occurrence_day = datetime.strptime(
                                occurrence_date, "%Y-%m-%d"
                            ).date()
                        except (TypeError, ValueError):
                            continue
                        elapsed = (occurrence_day - start_date).days
                        is_fixed_occurrence = (
                            elapsed >= 0
                            and elapsed % rule["interval_days"] == 0
                        )
                        if rule["mode"] == "after_completion" or is_fixed_occurrence:
                            completed_candidates.append(
                                (occurrence_date, timestamp)
                            )

                if include_completed:
                    completed_date, timestamp = _closest_occurrence_date(
                        completed_candidates, target
                    )
                    if completed_date is not None:
                        completed_occurrence = {
                            "due_date": completed_date,
                            "completed_at": timestamp,
                        }

                if open_due_date is not None:
                    matched_due_date = open_due_date
                    has_open_work = True
                elif completed_occurrence is None:
                    continue
                else:
                    has_open_work = False

            result = {
                "task_id": task_id,
                "title": title,
                "description": description,
                "assignment_scope": scope or "unassigned",
                "_assignee_ha_user_id": assignee_id,
                "due_date": due_date,
                "start_due_date": start,
                "end_due_date": end,
                "recurrence_rule": parse_recurrence(rule_json),
                "matched_due_date": matched_due_date,
                "completed_occurrence": completed_occurrence,
            }
            rank_date = matched_due_date
            if not has_open_work and completed_occurrence is not None:
                rank_date = completed_occurrence["due_date"]
            if rank_date:
                distance = abs(
                    (
                        datetime.strptime(rank_date, "%Y-%m-%d").date()
                        - target
                    ).days
                )
            else:
                distance = 10**9
            ranked_results.append(
                (
                    0 if has_open_work else 1,
                    distance,
                    rank_date is None,
                    task_id,
                    result,
                )
            )

    ranked_results.sort()
    results = [ranked[4] for ranked in ranked_results]
    truncated = len(ranked_results) > 10
    return {
        "reference_date": target.isoformat(),
        "truncated": truncated,
        "tasks": results[:10],
    }


def get_task_history(
    task_id: int, limit: int = 50, offset: int = 0, db_path: Optional[str] = None
) -> dict:
    """Return paginated completed occurrences for a task."""
    if not task_id:
        raise ValueError("task_id required")
    if limit <= 0:
        limit = 50

    with with_db(db_path) as conn:
        cur = conn.cursor()
        # fetch completed occurrences
        cur.execute(
            "SELECT id, task_id, due_date, completed_at FROM occurrences WHERE task_id = ? AND completed_at IS NOT NULL ORDER BY due_date DESC LIMIT ? OFFSET ?",
            (task_id, limit, offset),
        )
        rows = cur.fetchall()
        occurrences = [
            {
                "occurrence_id": r[0],
                "task_id": r[1],
                "due_date": r[2],
                "completed_at": r[3],
            }
            for r in rows
        ]
        # also get total count
        cur.execute(
            "SELECT COUNT(*) FROM occurrences WHERE task_id = ? AND completed_at IS NOT NULL",
            (task_id,),
        )
        total = cur.fetchone()[0]

    return {"task_id": task_id, "total": total, "limit": limit, "offset": offset, "occurrences": occurrences}


def list_users(db_path: Optional[str] = None) -> dict:
    """Return all users from the users table."""
    with with_db(db_path) as conn:
        cur = conn.cursor()
        cur.execute("SELECT id, ha_user_id, username, data FROM users ORDER BY username")
        rows = cur.fetchall()
        users = [
            {
                "id": r[0],
                "ha_user_id": r[1],
                "username": r[2],
                "data": safe_json_loads(r[3]) if r[3] else None,
            }
            for r in rows
        ]
    return {"users": users}


def sync_users_from_ha(ha_users: list, db_path: Optional[str] = None) -> dict:
    """Sync users from HA into the users table.

    ha_users: list of {"user_id": str, "username": str} dicts (simulates HA user context).
    Returns count of upserted users.
    """
    if not isinstance(ha_users, list):
        raise ValueError("ha_users must be a list")

    count = 0
    with with_db(db_path) as conn:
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


def create_user(ha_user_id: str, username: str, db_path: Optional[str] = None) -> dict:
    """Create a user explicitly (admin convenience). Normally sync from HA instead."""
    if not ha_user_id or not username:
        raise ValueError("ha_user_id and username required")
    with with_db(db_path) as conn:
        cur = conn.cursor()
        # check for duplicates
        cur.execute(
            "SELECT id FROM users WHERE ha_user_id = ?", (ha_user_id,)
        )
        if cur.fetchone():
            raise ValueError(f"User with ha_user_id {ha_user_id} already exists")
        cur.execute(
            "INSERT INTO users(ha_user_id, username) VALUES(?,?)",
            (ha_user_id, username),
        )
        conn.commit()
        user_id = cur.lastrowid
    return {"created_id": user_id, "ha_user_id": ha_user_id, "username": username}


def get_user_by_ha_id(ha_user_id: str, db_path: Optional[str] = None) -> Optional[dict]:
    """Look up a user by HA user_id. Returns user dict or None."""
    with with_db(db_path) as conn:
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


def handle_request(action: str, params: dict, emit: EventEmitter | None = None, calling_user_id: Optional[str] = None):
    """Dispatch action and optionally emit events.

    calling_user_id: optional HA user_id for permission context.
    Supported actions: list_due, create_task, update_task, delete_task, complete_occurrence,
                       get_task_history, list_users, sync_users_from_ha, create_user.
    """
    logger.info(
        "dispatching todo request",
        extra={"action": action, "calling_user_id": calling_user_id, "params": params},
    )

    try:
        if action == "list_due":
            date = params.get("date")
            payload = list_due(date, params.get("db_path"))
            if emit:
                emit("todo_response", payload)
            return payload

        if action == "create_task":
            task = params.get("task") or {}
            payload = create_task(task, params.get("db_path"))
            if emit:
                emit("todo_response", payload)
            return payload

        if action == "update_task":
            task_id = params.get("task_id")
            fields = params.get("fields") or {}
            payload = update_task(task_id, fields, params.get("db_path"))
            if emit:
                emit("todo_response", payload)
            return payload

        if action == "delete_task":
            task_id = params.get("task_id")
            payload = delete_task(task_id, params.get("db_path"))
            if emit:
                emit("todo_response", payload)
            return payload

        if action == "complete_occurrence":
            task_id = params.get("task_id")
            due_date = params.get("due_date")
            payload = complete_occurrence(task_id, due_date, params.get("db_path"))
            if emit:
                emit("todo_response", payload)
            return payload

        if action == "get_task_history":
            task_id = params.get("task_id")
            limit = int(params.get("limit", 50))
            offset = int(params.get("offset", 0))
            payload = get_task_history(task_id, limit, offset, params.get("db_path"))
            if emit:
                emit("todo_response", payload)
            return payload

        if action == "list_users":
            payload = list_users(params.get("db_path"))
            if emit:
                emit("todo_response", payload)
            return payload

        if action == "sync_users_from_ha":
            ha_users = params.get("ha_users", [])
            payload = sync_users_from_ha(ha_users, params.get("db_path"))
            if emit:
                emit("todo_response", payload)
            return payload

        if action == "create_user":
            ha_user_id = params.get("ha_user_id")
            username = params.get("username")
            payload = create_user(ha_user_id, username, params.get("db_path"))
            if emit:
                emit("todo_response", payload)
            return payload

        raise ValueError(f"Unknown action: {action}")
    except Exception as exc:
        logger.exception("todo request failed", extra={"action": action, "params": params})
        raise RuntimeError(f"todo request failed for {action}: {exc}") from exc


def initialize(db_path: str | None = None):
    return _shared_run_migrations(_shared_db_path(db_path))


def get_user_by_ha_id(
    ha_user_id: str,
    db_path: Optional[str] = None,
) -> Optional[dict]:
    with _SharedDatabaseConnection(_shared_db_path(db_path)) as conn:
        row = conn.execute(
            "SELECT id, ha_user_id, username, data FROM users WHERE ha_user_id = ?",
            (ha_user_id,),
        ).fetchone()
    if row is None:
        return None
    return {
        "id": row[0],
        "ha_user_id": row[1],
        "username": row[2],
        "data": _shared_safe_json_loads(row[3]) if row[3] else None,
    }


# Keep the deployed module API while routing operations to the canonical backend.
list_due = _shared_tasks.list_due
create_task = _shared_tasks.create_task
update_task = _shared_tasks.update_task
delete_task = _shared_tasks.delete_task
complete_occurrence = _shared_tasks.complete_occurrence
get_task_history = _shared_tasks.get_task_history
search_tasks = _shared_search_tasks
list_users = _shared_users.list_users
create_user = _shared_users.create_user
