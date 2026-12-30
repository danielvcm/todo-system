from typing import Optional
import logging
import json
from datetime import date, datetime, timedelta

try:
    from ._utils import DatabaseConnection, safe_json_loads
    from .recurrence import (
        iter_windows,
        local_completion_date,
        next_after_completion_due_date,
        next_window_after,
        parse_recurrence,
        recurrence_window,
    )

    log = logging.getLogger(__name__)
except (ImportError, SystemError):
    log = logging.getLogger(__name__)
    from todo_system._utils import DatabaseConnection, safe_json_loads
    from todo_system.recurrence import (
        iter_windows,
        local_completion_date,
        next_after_completion_due_date,
        next_window_after,
        parse_recurrence,
        recurrence_window,
    )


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
    if has_recurrence and recurrence_rule.get("until") and start_date:
        start = date.fromisoformat(task["start_due_date"])
        until = date.fromisoformat(recurrence_rule["until"])
        if until < start:
            raise ValueError("recurrence until must be on or after start_due_date")
    return recurrence_rule


def create_task(
    task: dict,
    db_path: Optional[str] = None,
    caller_ha_user_id: Optional[str] = None,
) -> dict:
    """Insert a new task with basic validation and return created record."""
    if not isinstance(task, dict):
        raise ValueError("task must be an object")
    if not isinstance(task.get("title"), str) or not task["title"].strip():
        raise ValueError("title is required")
    task = dict(task)
    task["title"] = task["title"].strip()
    for key in ("due_date", "start_due_date", "end_due_date"):
        if task.get(key) == "":
            task[key] = None
    assignment_scope = task.get("assignment_scope")
    assignee_ha_user_id = task.get("assignee_ha_user_id")
    assignee_username = task.pop("assignee_username", None)
    if assignee_username is not None:
        if assignee_ha_user_id:
            raise ValueError("provide assignee_username or assignee_ha_user_id, not both")
        if assignment_scope not in (None, "individual"):
            raise ValueError("only individual tasks may have an assignee")
        from .users_utils import resolve_current_member

        member = resolve_current_member(assignee_username, db_path=db_path)
        assignee_ha_user_id = member["ha_user_id"]
        task["assignee_username"] = member["username"]
    if assignment_scope is None:
        assignment_scope = (
            "individual" if assignee_ha_user_id or assignee_username is not None else "unassigned"
        )
    if assignment_scope not in ("individual", "shared", "unassigned"):
        raise ValueError("invalid assignment_scope")
    if assignment_scope == "individual" and not assignee_ha_user_id:
        raise ValueError("individual tasks require an assignee")
    if assignment_scope != "individual" and (
        assignee_ha_user_id or assignee_username is not None
    ):
        raise ValueError("only individual tasks may have an assignee")
    if assignment_scope == "individual":
        from .users_utils import is_current_member

        if not is_current_member(assignee_ha_user_id, db_path=db_path):
            raise ValueError("assignee must be a current household member")
    else:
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
    allowed_fields = {
        "title",
        "description",
        "assignment_scope",
        "assignee_ha_user_id",
        "due_date",
        "start_due_date",
        "end_due_date",
        "recurrence_rule",
        "meta",
    }
    unknown_fields = set(fields) - allowed_fields
    assignee_username = fields.pop("assignee_username", None)
    if assignee_username is not None:
        if "assignee_ha_user_id" in fields:
            raise ValueError("provide assignee_username or assignee_ha_user_id, not both")
        if fields.get("assignment_scope") not in (None, "individual"):
            raise ValueError("only individual tasks may have an assignee")
        from .users_utils import resolve_current_member

        member = resolve_current_member(assignee_username, db_path=db_path)
        fields["assignment_scope"] = "individual"
        fields["assignee_ha_user_id"] = member["ha_user_id"]
        unknown_fields = set(fields) - allowed_fields
    if unknown_fields:
        raise ValueError(f"unsupported update field: {sorted(unknown_fields)[0]}")
    if not fields:
        raise ValueError("at least one update field is required")
    for key in ("due_date", "start_due_date", "end_due_date"):
        if fields.get(key) == "":
            fields[key] = None
    if "title" in fields and (
        not isinstance(fields["title"], str) or not fields["title"].strip()
    ):
        raise ValueError("title must be a non-empty string")
    if "description" in fields and fields["description"] is not None and not isinstance(
        fields["description"], str
    ):
        raise ValueError("description must be text")

    with DatabaseConnection(db_path) as conn:
        current_row = conn.execute(
            "SELECT title, description, assignment_scope, assignee_ha_user_id, "
            "due_date, start_due_date, end_due_date, recurrence_rule, meta "
            "FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        if current_row is None:
            raise ValueError("task does not exist")
        current_fields = dict(zip(
            (
                "title",
                "description",
                "assignment_scope",
                "assignee_ha_user_id",
                "due_date",
                "start_due_date",
                "end_due_date",
                "recurrence_rule",
                "meta",
            ),
            current_row,
        ))
        updated_fields = {**current_fields, **fields}

        assignment_fields = {"assignment_scope", "assignee_ha_user_id"}
        if assignment_fields.intersection(fields):
            scope = fields.get(
                "assignment_scope",
                "individual" if fields.get("assignee_ha_user_id") else current_fields["assignment_scope"],
            )
            assignee_was_supplied = "assignee_ha_user_id" in fields
            assignee = fields.get("assignee_ha_user_id")
            if not assignee_was_supplied and scope == current_fields["assignment_scope"]:
                assignee = current_fields["assignee_ha_user_id"]
            if scope not in ("individual", "shared", "unassigned"):
                raise ValueError("invalid assignment_scope")
            if scope == "individual":
                if not assignee:
                    raise ValueError("individual tasks require an assignee")
                from .users_utils import is_current_member

                if not is_current_member(assignee, db_path=db_path):
                    raise ValueError("assignee must be a current household member")
            elif assignee_was_supplied and assignee:
                raise ValueError("only individual tasks may have an assignee")
            else:
                assignee = None
            updated_fields["assignment_scope"] = scope
            updated_fields["assignee_ha_user_id"] = assignee

        schedule_fields = {
            "due_date",
            "start_due_date",
            "end_due_date",
            "recurrence_rule",
        }
        normalized_rule = _validate_schedule(updated_fields)
        if "recurrence_rule" in fields:
            updated_fields["recurrence_rule"] = (
                json.dumps(normalized_rule) if normalized_rule else None
            )
            fields["recurrence_rule"] = normalized_rule
        elif schedule_fields.intersection(fields) and normalized_rule is not None:
            updated_fields["recurrence_rule"] = json.dumps(normalized_rule)

        persisted_fields = {
            key: value
            for key, value in updated_fields.items()
            if key in fields
            or key in ("assignment_scope", "assignee_ha_user_id")
            and assignment_fields.intersection(fields)
            or key == "recurrence_rule"
            and schedule_fields.intersection(fields)
            and normalized_rule is not None
        }
        if "title" in persisted_fields:
            persisted_fields["title"] = persisted_fields["title"].strip()
            fields["title"] = persisted_fields["title"]
        columns = ", ".join(f"{key} = ?" for key in persisted_fields)
        values = [
            json.dumps(value) if key == "meta" and value is not None else value
            for key, value in persisted_fields.items()
        ]
        conn.execute(
            f"UPDATE tasks SET {columns} WHERE id = ?",
            (*values, task_id),
        )
        conn.commit()
    result = {"updated_id": task_id, "fields": fields}
    if assignee_username is not None:
        result["assignee_username"] = member["username"]
    return result


def next_pending_recurrence_date(
    task_id: int,
    db_path: Optional[str] = None,
) -> str:
    """Return the next unresolved date when converting a recurrence to one-time."""
    with DatabaseConnection(db_path) as conn:
        task_row = conn.execute(
            "SELECT start_due_date, recurrence_rule FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        if task_row is None:
            raise ValueError("task does not exist")
        completed_rows = conn.execute(
            "SELECT due_date, completed_at FROM occurrences "
            "WHERE task_id = ? AND completed_at IS NOT NULL",
            (task_id,),
        ).fetchall()
    start_date, recurrence_value = task_row
    rule = parse_recurrence(recurrence_value)
    if rule is None or not start_date:
        raise ValueError("task does not have a recurrence")
    completed_dates = {due_date for due_date, _ in completed_rows}
    until = date.fromisoformat(rule["until"]) if rule.get("until") else None
    if rule["mode"] == "after_completion":
        candidate_value = next_after_completion_due_date({
            "start_due_date": start_date,
            "recurrence_rule": rule,
            "_completion_dates": [
                completed_at or due_date
                for due_date, completed_at in completed_rows
            ],
        })
        if candidate_value is None:
            raise ValueError("unable to determine the next recurrence date")
        candidate = date.fromisoformat(candidate_value)
    else:
        interval = rule.get("interval_days")
        if interval is None and rule.get("freq") == "daily":
            interval = rule.get("interval")
        if type(interval) is not int or interval <= 0:
            raise ValueError("unable to determine the next recurrence date")
        candidate = date.fromisoformat(start_date)
    interval = rule.get("interval_days")
    if interval is None and rule.get("freq") == "daily":
        interval = rule.get("interval")
    if type(interval) is not int or interval <= 0:
        raise ValueError("unable to determine the next recurrence date")
    while candidate.isoformat() in completed_dates:
        candidate += timedelta(days=interval)
    if until is not None and candidate > until:
        raise ValueError("recurrence has no pending occurrence")
    return candidate.isoformat()


def delete_task(
    task_id: int,
    db_path: Optional[str] = None,
    caller_ha_user_id: Optional[str] = None,
) -> dict:
    if not task_id:
        raise ValueError("task_id required")
    with DatabaseConnection(db_path) as conn:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT title FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        if row is None:
            raise ValueError("task does not exist")
        cur.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.commit()
    return {"deleted_id": task_id, "title": row[0]}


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
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.cursor()
        task_row = conn.execute(
            "SELECT due_date, start_due_date, end_due_date, recurrence_rule "
            "FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        if task_row is None:
            raise ValueError("task does not exist")
        task_due_date, interval_start, interval_end, recurrence_rule = task_row
        effective_due_date = due_date
        if interval_start and interval_end and due_date > interval_end:
            effective_due_date = interval_end
        elif (
            task_due_date
            and not interval_start
            and not recurrence_rule
            and due_date > task_due_date
        ):
            effective_due_date = task_due_date

        # check if occurrence exists
        cur.execute(
            "SELECT id, completed_at, data FROM occurrences "
            "WHERE task_id = ? AND due_date = ?",
            (task_id, effective_due_date),
        )
        row = cur.fetchone()
        if (
            (row is None or row[1] is None)
            and interval_start
            and interval_end
            and interval_start <= effective_due_date <= interval_end
        ):
            interval_completed = cur.execute(
                "SELECT id, completed_at, data FROM occurrences "
                "WHERE task_id = ? AND completed_at IS NOT NULL "
                "AND due_date BETWEEN ? AND ? "
                "ORDER BY completed_at ASC, id ASC LIMIT 1",
                (task_id, interval_start, interval_end),
            ).fetchone()
            if interval_completed is not None:
                row = interval_completed

        if row:
            occ_id, previous_completion, occurrence_data = row
            metadata = safe_json_loads(occurrence_data)
            if isinstance(metadata, dict) and metadata.get("state") == "skipped":
                raise ValueError("occurrence has already been skipped")
            already_completed = previous_completion is not None
            if not already_completed:
                cur.execute(
                    "UPDATE occurrences SET completed_by_ha_user_id = ?, "
                    "completed_at = ? WHERE id = ? AND completed_at IS NULL",
                    (caller_ha_user_id, now, occ_id),
                )
        else:
            cur.execute(
                "INSERT INTO occurrences("
                "task_id, due_date, completed_at, completed_by_ha_user_id"
                ") VALUES(?,?,?,?)",
                (task_id, effective_due_date, now, caller_ha_user_id),
            )
            occ_id = cur.lastrowid
            already_completed = False

        conn.commit()

        # fetch and return
        cur.execute(
            "SELECT occurrences.id, occurrences.task_id, occurrences.due_date, "
            "occurrences.completed_at, occurrences.completed_by_ha_user_id, "
            "users.username FROM occurrences LEFT JOIN users "
            "ON users.ha_user_id = occurrences.completed_by_ha_user_id "
            "WHERE occurrences.id = ?",
            (occ_id,),
        )
        occ = cur.fetchone()
        return {
            "completed": {
                "occurrence_id": occ[0],
                "task_id": occ[1],
                "due_date": occ[2],
                "completed_at": occ[3],
                "completed_by_ha_user_id": occ[4],
                "completed_by_username": occ[5],
            },
            "already_completed": already_completed,
        }


def _occurrence_metadata(value):
    metadata = safe_json_loads(value)
    return metadata if isinstance(metadata, dict) else {}


def _is_skipped(value) -> bool:
    return _occurrence_metadata(value).get("state") == "skipped"


def skip_occurrence(
    task_id: int,
    due_date: str,
    db_path: Optional[str] = None,
    caller_ha_user_id: Optional[str] = None,
    action_date: Optional[str] = None,
) -> dict:
    """Resolve one due recurring occurrence as skipped."""
    if not task_id:
        raise ValueError("task_id required")
    if not caller_ha_user_id:
        raise ValueError("authenticated household member required")
    _validate_dates({"due_date": due_date})
    action = action_date or datetime.now().astimezone().date().isoformat()
    _validate_dates({"due_date": action})

    with DatabaseConnection(db_path) as conn:
        row = conn.execute(
            "SELECT id, title, description, assignment_scope, assignee_ha_user_id, "
            "due_date, start_due_date, end_due_date, recurrence_rule, meta "
            "FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
    if row is None:
        raise ValueError("task does not exist")
    task = {
        "id": row[0],
        "title": row[1],
        "description": row[2],
        "assignment_scope": row[3],
        "assignee_ha_user_id": row[4],
        "due_date": row[5],
        "start_due_date": row[6],
        "end_due_date": row[7],
        "recurrence_rule": row[8],
        "meta": row[9],
    }
    rule = parse_recurrence(task.get("recurrence_rule"))
    if rule is None:
        raise ValueError("only recurring occurrences can be skipped")

    due = list_due(action, db_path=db_path)
    occurrence = next(
        (
            item for item in due["occurrences"]
            if item["task_id"] == task_id and item["due_date"] == due_date
        ),
        None,
    )
    if occurrence is None:
        raise ValueError("occurrence is not due or has already been resolved")
    if occurrence.get("completed_at") is not None:
        raise ValueError("completed occurrences cannot be skipped")

    skipped_at = datetime.now().astimezone().isoformat()
    with DatabaseConnection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT id, completed_at, data FROM occurrences "
            "WHERE task_id = ? AND due_date = ?",
            (task_id, due_date),
        ).fetchone()
        if existing and existing[1] is not None:
            raise ValueError("completed occurrences cannot be skipped")
        if existing and _is_skipped(existing[2]):
            raise ValueError("occurrence has already been skipped")
        metadata = _occurrence_metadata(existing[2]) if existing else {}
        metadata.update(
            {
                "state": "skipped",
                "skipped_at": skipped_at,
                "skipped_by_ha_user_id": caller_ha_user_id,
            }
        )
        if existing:
            conn.execute(
                "UPDATE occurrences SET data = ? WHERE id = ?",
                (json.dumps(metadata), existing[0]),
            )
        else:
            conn.execute(
                "INSERT INTO occurrences(task_id, due_date, data) VALUES (?, ?, ?)",
                (task_id, due_date, json.dumps(metadata)),
            )
        conn.commit()

    if rule["mode"] == "after_completion":
        next_due_date = next_after_completion_due_date(
            {
                **task,
                "_completion_dates": [
                    *task.get("_completion_dates", []),
                    action,
                ],
            }
        )
    else:
        next_window = next_window_after(task, action)
        next_due_date = next_window[0].isoformat() if next_window else None
    return {
        "skipped": {
            "task_id": task_id,
            "due_date": due_date,
            "skipped_at": skipped_at,
        },
        "next_due_date": next_due_date,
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
    target_date: str,
    db_path: Optional[str] = None,
    caller_ha_user_id: Optional[str] = None,
) -> dict:
    """Return deduped list of occurrences and tasks applicable for `target_date`.

    Result format: {"date": target_date, "occurrences": [ ... ]}
    Each occurrence: {"occurrence_id": int|None, "task_id": int, "due_date": date, "completed_at": str|None, "task": {...}}
    """
    if not isinstance(target_date, str):
        raise ValueError("date must be a valid ISO date")
    _validate_dates({"due_date": target_date})
    occurrences_out = []
    seen = set()
    with DatabaseConnection(db_path) as conn:
        cur = conn.cursor()
        # persisted occurrences for target_date
        cur.execute(
            "SELECT id, task_id, due_date, completed_at, data "
            "FROM occurrences WHERE due_date = ?",
            (target_date,),
        )
        for row in cur.fetchall():
            occ_id, task_id, due_date, completed_at, data = row
            if _is_skipped(data):
                continue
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
                "SELECT id, due_date, completed_at, data FROM occurrences "
                "WHERE task_id = ?",
                (task["id"],),
            )
            task_occurrences = cur.fetchall()
            completed_occurrences = [
                (due_date, completed_at)
                for _occ_id, due_date, completed_at, data in task_occurrences
                if completed_at is not None
            ]
            skipped_occurrences = [
                (due_date, data)
                for _occ_id, due_date, _completed_at, data in task_occurrences
                if _is_skipped(data)
            ]
            task["_completion_dates"] = [
                completed_at
                for _due_date, completed_at in completed_occurrences
            ]
            task["_completion_dates"].extend(
                _occurrence_metadata(data).get("skipped_at", due_date)
                for due_date, data in skipped_occurrences
            )
            task["_completed_due_dates"] = [
                due_date for due_date, _ in completed_occurrences
            ]
            task_for_response = {
                key: value for key, value in task.items()
                if not key.startswith("_")
            }

            # explicit single due_date (due today or uncompleted overdue)
            if task.get("due_date"):
                task_due = task["due_date"]
                if task_due == target_date:
                    key = (task["id"], target_date)
                    if key not in seen:
                        seen.add(key)
                        occurrences_out.append({
                            "occurrence_id": None,
                            "task_id": task["id"],
                            "due_date": target_date,
                            "completed_at": None,
                            "task": task_for_response,
                        })
                    continue
                if task_due < target_date and task_due not in task["_completed_due_dates"]:
                    persisted_id = next(
                        (
                            occ_id
                            for occ_id, occ_due, completed_at, data in task_occurrences
                            if occ_due == task_due and completed_at is None and not _is_skipped(data)
                        ),
                        None,
                    )
                    key = (task["id"], task_due)
                    if key not in seen:
                        seen.add(key)
                        occurrences_out.append({
                            "occurrence_id": persisted_id,
                            "task_id": task["id"],
                            "due_date": task_due,
                            "completed_at": None,
                            "task": task_for_response,
                        })
                    continue

            # interval support: start_due_date <= target_date <= end_due_date, or overdue uncompleted
            if task.get("start_due_date") and task.get("end_due_date"):
                try:
                    start = datetime.fromisoformat(task["start_due_date"]).date()
                    end = datetime.fromisoformat(task["end_due_date"]).date()
                    target = datetime.fromisoformat(target_date).date()
                    completed_in_window = any(
                        start <= datetime.fromisoformat(completed_date).date() <= end
                        for completed_date in task["_completed_due_dates"]
                    )
                    if not completed_in_window:
                        if start <= target <= end:
                            key = (task["id"], target_date)
                            if key not in seen:
                                seen.add(key)
                                occurrences_out.append({
                                    "occurrence_id": None,
                                    "task_id": task["id"],
                                    "due_date": target_date,
                                    "completed_at": None,
                                    "task": task_for_response,
                                })
                            continue
                        if end < target:
                            overdue_due = task["end_due_date"]
                            persisted_id = next(
                                (
                                    occ_id
                                    for occ_id, occ_due, completed_at, data in task_occurrences
                                    if occ_due == overdue_due and completed_at is None and not _is_skipped(data)
                                ),
                                None,
                            )
                            key = (task["id"], overdue_due)
                            if key not in seen:
                                seen.add(key)
                                occurrences_out.append({
                                    "occurrence_id": persisted_id,
                                    "task_id": task["id"],
                                    "due_date": overdue_due,
                                    "completed_at": None,
                                    "task": task_for_response,
                                })
                            continue
                except (TypeError, ValueError) as exc:
                    raise ValueError("stored due interval contains invalid dates") from exc

            # recurrence rules
            if task.get("recurrence_rule"):
                try:
                    rule = parse_recurrence(task["recurrence_rule"])
                    resolved_dates = {
                        due_date for due_date, _ in completed_occurrences
                    } | {
                        due_date for due_date, _ in skipped_occurrences
                    }
                    resolution_action_dates = [
                        completed_at
                        for _due_date, completed_at in completed_occurrences
                    ] + [
                        _occurrence_metadata(data).get("skipped_at", due_date)
                        for due_date, data in skipped_occurrences
                    ]
                    resolved_through = max(
                        (
                            local_completion_date(value)
                            for value in resolution_action_dates
                        ),
                        default=None,
                    )
                    unresolved = [
                        (due_date, occurrence_id, completed_at, data)
                        for occurrence_id, due_date, completed_at, data in conn.execute(
                            "SELECT id, due_date, completed_at, data "
                            "FROM occurrences WHERE task_id = ?",
                            (task["id"],),
                        ).fetchall()
                        if completed_at is None and not _is_skipped(data)
                    ]
                    candidate_window = None
                    if rule["mode"] == "after_completion":
                        if unresolved:
                            pending_date = min(
                                unresolved, key=lambda item: item[0]
                            )[0]
                            pending_start = date.fromisoformat(pending_date)
                            if pending_start <= date.fromisoformat(target_date):
                                candidate_window = (
                                    pending_start,
                                    pending_start,
                                )
                        else:
                            next_date = next_after_completion_due_date(task)
                            if next_date is not None:
                                candidate_task = {
                                    **task,
                                    "start_due_date": next_date,
                                }
                                candidate_window = recurrence_window(
                                    candidate_task,
                                    next_date,
                                )
                    else:
                        for window_start, window_end in iter_windows(task, target_date):
                            window_start_text = window_start.isoformat()
                            if (
                                window_start_text not in resolved_dates
                                and (
                                    resolved_through is None
                                    or window_start > resolved_through
                                )
                            ):
                                candidate_window = (window_start, window_end)
                                break
                    if candidate_window is not None:
                        window_start, window_end = candidate_window
                        if window_start <= date.fromisoformat(target_date):
                            key = (task["id"], window_start.isoformat())
                            if key not in seen:
                                seen.add(key)
                                persisted = next(
                                    (
                                        item for item in unresolved
                                        if item[0] == key[1]
                                    ),
                                    None,
                                )
                                occurrences_out.append({
                                    "occurrence_id": persisted[1] if persisted else None,
                                    "task_id": task["id"],
                                    "due_date": key[1],
                                    "completed_at": None,
                                    "task": task_for_response,
                                })
                except (TypeError, ValueError) as exc:
                    raise ValueError("task has an invalid recurrence rule") from exc
    log.debug(
        f"list_due for date={target_date} returned {len(occurrences_out)} occurrences")
    return {"date": target_date, "occurrences": occurrences_out}


def _task_applicable_on_date(
    task_row: dict,
    occurrences: list[tuple[str, Optional[str], Optional[str]]],
    target_date: str,
) -> bool:
    """Return whether a task is applicable on target_date (excluding completed intervals)."""
    completed_dates = {
        occ_due for occ_due, completed_at, _data in occurrences if completed_at is not None
    }
    skipped_dates = {
        occ_due for occ_due, _completed_at, data in occurrences if _is_skipped(data)
    }
    due_date = task_row.get("due_date")
    start_date = task_row.get("start_due_date")
    end_date = task_row.get("end_due_date")
    rule = task_row.get("recurrence_rule")

    if due_date:
        return due_date == target_date and due_date not in completed_dates
    if start_date and end_date:
        if not (start_date <= target_date <= end_date):
            return False
        return not any(start_date <= d <= end_date for d in completed_dates)
    if start_date and rule is not None:
        if rule.get("mode") == "after_completion":
            completion_dates = [
                completed_at
                for _occ_due, completed_at, _data in occurrences
                if completed_at is not None
            ]
            completion_dates.extend(
                _occurrence_metadata(data).get("skipped_at", occ_due)
                for occ_due, _completed_at, data in occurrences
                if _is_skipped(data)
            )
            if completion_dates:
                next_due = next_after_completion_due_date(
                    {
                        **task_row,
                        "_completion_dates": completion_dates,
                    }
                )
                return next_due == target_date
        window = recurrence_window(task_row, target_date)
        if window is None:
            return False
        window_start = window[0].isoformat()
        return window_start not in completed_dates and window_start not in skipped_dates
    return False


def list_tasks(
    assignee_username: Optional[str] = None,
    assignment_scope: Optional[str] = None,
    date: Optional[str] = None,
    recurrence: str = "any",
    query: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    db_path: Optional[str] = None,
    caller_ha_user_id: Optional[str] = None,
) -> dict:
    """Return paginated household tasks with filters and readable assignment projections."""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        raise ValueError("limit must be a positive integer")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer")
    if recurrence not in ("any", "recurring", "non_recurring"):
        raise ValueError("recurrence must be 'any', 'recurring', or 'non_recurring'")
    if assignment_scope == "":
        assignment_scope = None
    if assignment_scope is not None and assignment_scope not in ("individual", "shared", "unassigned"):
        raise ValueError("invalid assignment_scope")
    if date == "":
        date = None
    if date is not None:
        if not isinstance(date, str):
            raise ValueError("date must be a valid ISO date")
        _validate_dates({"due_date": date})
    if assignee_username == "":
        assignee_username = None
    target_assignee_id = None
    if assignee_username is not None:
        from .users_utils import resolve_current_member

        target_assignee_id = resolve_current_member(
            assignee_username, db_path=db_path
        )["ha_user_id"]
    query_cf = None
    if query is not None:
        if not isinstance(query, str):
            raise ValueError("query must be a string")
        if query.strip():
            query_cf = query.strip().casefold()

    from .users_utils import readable_username

    with DatabaseConnection(db_path) as conn:
        user_rows = conn.execute(
            "SELECT ha_user_id, username, data FROM users"
        ).fetchall()
        usernames = {
            ha_id: readable_username(uname, udata)
            for ha_id, uname, udata in user_rows
            if ha_id
        }
        task_rows = conn.execute(
            "SELECT id, title, description, assignment_scope, assignee_ha_user_id, "
            "due_date, start_due_date, end_due_date, recurrence_rule, meta "
            "FROM tasks ORDER BY id ASC"
        ).fetchall()
        matching = []
        for trow in task_rows:
            task_id = trow[0]
            title = trow[1]
            scope = trow[3] or "unassigned"
            assignee_id = trow[4]
            parsed_rule = parse_recurrence(trow[8]) if trow[8] else None
            if assignment_scope is not None and scope != assignment_scope:
                continue
            if target_assignee_id is not None and (
                scope != "individual" or assignee_id != target_assignee_id
            ):
                continue
            if recurrence == "recurring" and parsed_rule is None:
                continue
            if recurrence == "non_recurring" and parsed_rule is not None:
                continue
            if query_cf is not None and query_cf not in title.casefold():
                continue

            projected = {
                "id": task_id,
                "title": title,
                "description": trow[2],
                "assignment_scope": scope,
                "assignee_username": usernames.get(assignee_id) if scope == "individual" else None,
                "due_date": trow[5],
                "start_due_date": trow[6],
                "end_due_date": trow[7],
                "recurrence_rule": parsed_rule,
                "meta": safe_json_loads(trow[9]) if trow[9] else None,
            }
            if date is not None:
                occ_rows = conn.execute(
                    "SELECT due_date, completed_at, data FROM occurrences WHERE task_id = ?",
                    (task_id,),
                ).fetchall()
                if not _task_applicable_on_date(projected, occ_rows, date):
                    continue
            matching.append(projected)

    total = len(matching)
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "tasks": matching[offset : offset + limit],
    }


def get_task_history(
    task_id: int,
    limit: int = 50,
    offset: int = 0,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    db_path: Optional[str] = None,
    caller_ha_user_id: Optional[str] = None,
) -> dict:
    """Return paginated completed occurrences for a task."""
    if not task_id:
        raise ValueError("task_id required")
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        raise ValueError("limit must be a positive integer")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer")
    if from_date == "":
        from_date = None
    if to_date == "":
        to_date = None
    if from_date is not None:
        if not isinstance(from_date, str):
            raise ValueError("from_date must be a valid ISO date")
        _validate_dates({"due_date": from_date})
    if to_date is not None:
        if not isinstance(to_date, str):
            raise ValueError("to_date must be a valid ISO date")
        _validate_dates({"due_date": to_date})
    if from_date is not None and to_date is not None and from_date > to_date:
        raise ValueError("from_date must be <= to_date")

    from .users_utils import readable_username

    with DatabaseConnection(db_path) as conn:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM tasks WHERE id = ?", (task_id,))
        if cur.fetchone() is None:
            raise ValueError("task does not exist")

        where_clauses = ["occurrences.task_id = ?", "occurrences.completed_at IS NOT NULL"]
        where_params: list = [task_id]
        if from_date is not None:
            where_clauses.append("occurrences.due_date >= ?")
            where_params.append(from_date)
        if to_date is not None:
            where_clauses.append("occurrences.due_date <= ?")
            where_params.append(to_date)
        where_sql = " AND ".join(where_clauses)

        cur.execute(
            "SELECT occurrences.id, occurrences.task_id, occurrences.due_date, "
            "occurrences.completed_at, users.username, users.data "
            "FROM occurrences LEFT JOIN users "
            "ON users.ha_user_id = occurrences.completed_by_ha_user_id "
            f"WHERE {where_sql} "
            "ORDER BY occurrences.due_date DESC, occurrences.completed_at DESC LIMIT ? OFFSET ?",
            (*where_params, limit, offset),
        )
        rows = cur.fetchall()
        occurrences = [
            {
                "occurrence_id": r[0],
                "task_id": r[1],
                "due_date": r[2],
                "completed_at": r[3],
                "completed_by_username": readable_username(r[4], r[5]),
            }
            for r in rows
        ]
        cur.execute(
            f"SELECT COUNT(*) FROM occurrences WHERE {where_sql}",
            tuple(where_params),
        )
        total = cur.fetchone()[0]

    return {"task_id": task_id, "total": total, "limit": limit, "offset": offset, "occurrences": occurrences}
