from typing import Optional
import logging
import json
from datetime import date, datetime

try:
    from ._utils import DatabaseConnection, safe_json_loads
    from .recurrence import expand, parse_recurrence

    log = logging.getLogger(__name__)
except (ImportError, SystemError):
    log = logging.getLogger(__name__)
    from todo_system._utils import DatabaseConnection, safe_json_loads
    from todo_system.recurrence import expand, parse_recurrence


def _validate_dates(task: dict) -> None:
    for key in ("due_date", "start_due_date", "end_due_date"):
        value = task.get(key)
        if value not in (None, ""):
            try:
                parsed_date = date.fromisoformat(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{key} must be a valid ISO date") from exc
            if parsed_date.isoformat() != value:
                raise ValueError(f"{key} must use YYYY-MM-DD")


def _validate_schedule(task: dict) -> dict | None:
    """Validate mutually exclusive schedule fields and return its recurrence rule."""
    _validate_dates(task)
    due_date = task.get("due_date") not in (None, "")
    start_date = task.get("start_due_date") not in (None, "")
    end_date = task.get("end_due_date") not in (None, "")
    raw_rule = task.get("recurrence_rule")
    recurrence_rule = parse_recurrence(raw_rule) if raw_rule not in (None, "") else None
    has_recurrence = recurrence_rule is not None

    if due_date and (start_date or end_date or has_recurrence):
        raise ValueError("due_date cannot be combined with another schedule")
    if end_date and not start_date:
        raise ValueError("end_due_date requires start_due_date")
    if start_date and end_date and has_recurrence:
        raise ValueError("a due interval cannot be combined with recurrence")
    if start_date and not end_date and not has_recurrence:
        raise ValueError("start_due_date requires end_due_date or recurrence_rule")
    if has_recurrence and (not start_date or end_date):
        raise ValueError("recurrence_rule requires start_due_date and cannot use end_due_date")
    if start_date and end_date:
        start = datetime.fromisoformat(task["start_due_date"]).date()
        end = datetime.fromisoformat(task["end_due_date"]).date()
        if start > end:
            raise ValueError("start_due_date must be <= end_due_date")
    return recurrence_rule


def create_task(
    task: dict,
    db_path: Optional[str] = None,
    caller_ha_user_id: Optional[str] = None,
) -> dict:
    """Insert a new task with basic validation and return created record."""
    if not task.get("title"):
        raise ValueError("title is required")
    task = dict(task)
    assignment_scope = task.get("assignment_scope")
    assignee_ha_user_id = task.get("assignee_ha_user_id")
    if assignment_scope is None:
        assignment_scope = (
            "individual" if assignee_ha_user_id else "unassigned"
        )
    if assignment_scope not in ("individual", "shared", "unassigned"):
        raise ValueError("invalid assignment_scope")
    if assignment_scope == "individual" and not assignee_ha_user_id:
        raise ValueError("individual tasks require an assignee")
    if assignment_scope != "individual":
        assignee_ha_user_id = None
    task["assignment_scope"] = assignment_scope
    task["assignee_ha_user_id"] = assignee_ha_user_id
    recurrence_rule = _validate_schedule(task)
    stored_recurrence_rule = json.dumps(recurrence_rule) if recurrence_rule else task.get("recurrence_rule")

    with DatabaseConnection(db_path) as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO tasks(title, description, assignment_scope, assignee_ha_user_id, due_date, start_due_date, end_due_date, recurrence_rule, meta) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                task.get("title"),
                task.get("description"),
                assignment_scope,
                assignee_ha_user_id,
                task.get("due_date"),
                task.get("start_due_date"),
                task.get("end_due_date"),
                stored_recurrence_rule,
                json.dumps(task.get("meta")) if task.get(
                    "meta") is not None else None,
            ),
        )
        conn.commit()
        task_id = cur.lastrowid
    return {
        "created_id": task_id,
        "task": {**task, "recurrence_rule": recurrence_rule, "id": task_id},
    }


def update_task(
    task_id: int,
    fields: dict,
    db_path: Optional[str] = None,
    caller_ha_user_id: Optional[str] = None,
) -> dict:
    if not task_id:
        raise ValueError("task_id required")
    fields = dict(fields)
    assignment_fields = {"assignment_scope", "assignee_ha_user_id"}
    if assignment_fields.intersection(fields):
        with DatabaseConnection(db_path) as conn:
            current = conn.execute(
                "SELECT assignment_scope, assignee_ha_user_id "
                "FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        if current is None:
            raise ValueError("task does not exist")
        current_scope, current_assignee = current
        assignment_scope = fields.get("assignment_scope", current_scope)
        assignee_ha_user_id = fields.get(
            "assignee_ha_user_id", current_assignee
        )
        if assignment_scope not in ("individual", "shared", "unassigned"):
            raise ValueError("invalid assignment_scope")
        if assignment_scope == "individual":
            if not assignee_ha_user_id:
                raise ValueError("individual tasks require an assignee")
        else:
            assignee_ha_user_id = None
        fields["assignment_scope"] = assignment_scope
        fields["assignee_ha_user_id"] = assignee_ha_user_id
    schedule_fields = {"due_date", "start_due_date", "end_due_date", "recurrence_rule"}
    serialized_fields = dict(fields)
    normalized_rule = None
    if schedule_fields.intersection(fields):
        with DatabaseConnection(db_path) as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT due_date, start_due_date, end_due_date, recurrence_rule FROM tasks WHERE id = ?",
                (task_id,),
            )
            current = cur.fetchone()
        if current:
            schedule = dict(zip(
                ("due_date", "start_due_date", "end_due_date", "recurrence_rule"),
                current,
            ))
            schedule.update({key: fields[key] for key in schedule_fields if key in fields})
        else:
            schedule = {key: fields.get(key) for key in schedule_fields}
        normalized_rule = _validate_schedule(schedule)
        if "recurrence_rule" in fields and normalized_rule is not None:
            serialized_fields["recurrence_rule"] = json.dumps(normalized_rule)
            fields["recurrence_rule"] = normalized_rule

    cols = []
    vals = []
    for k, v in serialized_fields.items():
        cols.append(f"{k} = ?")
        if k == "meta":
            vals.append(json.dumps(v) if v is not None else None)
        else:
            vals.append(v)
    vals.append(task_id)
    sql = f"UPDATE tasks SET {', '.join(cols)} WHERE id = ?"
    with DatabaseConnection(db_path) as conn:
        cur = conn.cursor()
        cur.execute(sql, tuple(vals))
        conn.commit()
    if "recurrence_rule" in fields and normalized_rule is not None:
        fields["recurrence_rule"] = normalized_rule
    return {"updated_id": task_id, "fields": fields}


def delete_task(
    task_id: int,
    db_path: Optional[str] = None,
    caller_ha_user_id: Optional[str] = None,
) -> dict:
    if not task_id:
        raise ValueError("task_id required")
    with DatabaseConnection(db_path) as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.commit()
    return {"deleted_id": task_id}


def complete_occurrence(
    task_id: int,
    due_date: str,
    db_path: Optional[str] = None,
    caller_ha_user_id: Optional[str] = None,
) -> dict:
    """Mark an occurrence completed; create if missing. Return updated occurrence."""
    if not task_id:
        raise ValueError("task_id required")
    if not due_date:
        raise ValueError("due_date required")

    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).isoformat()

    with DatabaseConnection(db_path) as conn:
        cur = conn.cursor()
        # check if occurrence exists
        cur.execute(
            "SELECT id, completed_at FROM occurrences WHERE task_id = ? AND due_date = ?",
            (task_id, due_date),
        )
        row = cur.fetchone()

        if row:
            occ_id = row[0]
            cur.execute(
                "UPDATE occurrences SET "
                "completed_by_ha_user_id = CASE WHEN completed_at IS NULL "
                "THEN ? ELSE completed_by_ha_user_id END, "
                "completed_at = COALESCE(completed_at, ?) WHERE id = ?",
                (caller_ha_user_id, now, occ_id),
            )
        else:
            cur.execute(
                "INSERT INTO occurrences("
                "task_id, due_date, completed_at, completed_by_ha_user_id"
                ") VALUES(?,?,?,?)",
                (task_id, due_date, now, caller_ha_user_id),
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


def _visible_to_caller(task: dict, caller_ha_user_id: str | None) -> bool:
    if caller_ha_user_id is None:
        return True
    scope = task.get("assignment_scope") or "unassigned"
    return scope == "shared" or (
        scope == "individual"
        and task.get("assignee_ha_user_id") == caller_ha_user_id
    )


def list_due(
    date: str,
    db_path: Optional[str] = None,
    caller_ha_user_id: Optional[str] = None,
) -> dict:
    """Return deduped list of occurrences and tasks applicable for `date`.

    Result format: {"date": date, "occurrences": [ ... ]}
    Each occurrence: {"occurrence_id": int|None, "task_id": int, "due_date": date, "completed_at": str|None, "task": {...}}
    """
    occurrences_out = []
    seen = set()
    with DatabaseConnection(db_path) as conn:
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
                    "assignment_scope": trow[3] or "unassigned",
                    "assignee_ha_user_id": trow[4],
                    "due_date": trow[5],
                    "start_due_date": trow[6],
                    "end_due_date": trow[7],
                    "recurrence_rule": trow[8],
                    "meta": safe_json_loads(trow[9]) if trow[9] else None,
                }
                if not _visible_to_caller(task, caller_ha_user_id):
                    continue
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
                "assignment_scope": trow[3] or "unassigned",
                "assignee_ha_user_id": trow[4],
                "due_date": trow[5],
                "start_due_date": trow[6],
                "end_due_date": trow[7],
                "recurrence_rule": trow[8],
                "meta": safe_json_loads(trow[9]) if trow[9] else None,
            }
            if not _visible_to_caller(task, caller_ha_user_id):
                continue
            cur.execute(
                "SELECT due_date, completed_at FROM occurrences "
                "WHERE task_id = ? AND completed_at IS NOT NULL",
                (task["id"],),
            )
            completed_occurrences = cur.fetchall()
            task["_completion_dates"] = [
                completed_at or due_date
                for due_date, completed_at in completed_occurrences
            ]
            task["_completed_due_dates"] = [
                due_date for due_date, _ in completed_occurrences
            ]
            task_for_response = {
                key: value for key, value in task.items()
                if not key.startswith("_")
            }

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
                        "task": task_for_response,
                    })
                continue

            # interval support: start_due_date <= date <= end_due_date
            if task.get("start_due_date") and task.get("end_due_date"):
                try:
                    start = datetime.fromisoformat(task["start_due_date"]).date()
                    end = datetime.fromisoformat(task["end_due_date"]).date()
                    target = datetime.fromisoformat(date).date()
                    completed_in_window = any(
                        start <= datetime.fromisoformat(completed_date).date() <= end
                        for completed_date in task["_completed_due_dates"]
                    )
                    if start <= target <= end and not completed_in_window:
                        key = (task["id"], date)
                        if key not in seen:
                            seen.add(key)
                            occurrences_out.append({
                                "occurrence_id": None,
                                "task_id": task["id"],
                                "due_date": date,
                                "completed_at": None,
                                "task": task_for_response,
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
                                "task": task_for_response,
                            })
                except Exception:
                    pass
    log.debug(
        f"list_due for date={date} returned {len(occurrences_out)} occurrences")
    log.debug(f"list_due occurrences: {occurrences_out}")
    return {"date": date, "occurrences": occurrences_out}


def get_task_history(
    task_id: int,
    limit: int = 50,
    offset: int = 0,
    db_path: Optional[str] = None,
    caller_ha_user_id: Optional[str] = None,
) -> dict:
    """Return paginated completed occurrences for a task."""
    if not task_id:
        raise ValueError("task_id required")
    if limit <= 0:
        limit = 50

    with DatabaseConnection(db_path) as conn:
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
