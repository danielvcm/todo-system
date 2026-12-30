"""Read-only task search for the shared todo-system backend."""
from datetime import date, datetime, timedelta
from typing import Optional

from ._utils import DatabaseConnection
from .recurrence import next_after_completion_due_date, parse_recurrence


def _closest_occurrence_date(
    occurrence_rows: list[tuple[str, str | None]], target: date
) -> tuple[str | None, str | None]:
    candidates = []
    for due_date, completed_at in occurrence_rows:
        try:
            parsed_date = date.fromisoformat(due_date)
        except (TypeError, ValueError):
            continue
        candidates.append((abs((parsed_date - target).days), due_date, completed_at))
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
        for candidate in (
            anchor - timedelta(days=offset),
            anchor + timedelta(days=offset),
        ):
            if start_date <= candidate <= end_date:
                value = candidate.isoformat()
                if value not in completed_dates:
                    candidates.append((abs((candidate - target).days), value))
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
    """Return at most ten task candidates, prioritizing open work."""
    if schedule_status not in ("any", "unscheduled"):
        raise ValueError("invalid schedule_status")
    if type(include_completed) is not bool:
        raise ValueError("include_completed must be a boolean")

    target = datetime.now().astimezone().date()
    if reference_date:
        target = datetime.strptime(reference_date, "%Y-%m-%d").date()

    with DatabaseConnection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, title, description, assignment_scope, "
            "assignee_ha_user_id, due_date, start_due_date, end_due_date, "
            "recurrence_rule FROM tasks"
        ).fetchall()
        ranked_results = []

        for (
            task_id,
            title,
            description,
            scope,
            assignee_id,
            due_date,
            start,
            end,
            rule_json,
        ) in rows:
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

            completed_rows = conn.execute(
                "SELECT due_date, completed_at FROM occurrences "
                "WHERE task_id = ? AND completed_at IS NOT NULL",
                (task_id,),
            ).fetchall()
            completed_by_date = {
                occurrence_date: completed_at
                for occurrence_date, completed_at in completed_rows
            }
            completed_dates = set(completed_by_date)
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
                        start_date = date.fromisoformat(start)
                        end_date = date.fromisoformat(end)
                        if start_date > end_date:
                            continue
                        open_due_date = _nearest_open_window_date(
                            start_date, end_date, target, completed_dates
                        )
                        completed_candidates = [
                            (occurrence_date, timestamp)
                            for occurrence_date, timestamp in completed_rows
                            if start <= occurrence_date <= end
                        ]
                    except (TypeError, ValueError):
                        continue
                elif rule_json:
                    rule = parse_recurrence(rule_json)
                    if rule is None or not start:
                        continue
                    try:
                        start_date = date.fromisoformat(start)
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
                            occurrence_day = date.fromisoformat(occurrence_date)
                        except (TypeError, ValueError):
                            continue
                        elapsed = (occurrence_day - start_date).days
                        if (
                            rule["mode"] == "after_completion"
                            or elapsed >= 0
                            and elapsed % rule["interval_days"] == 0
                        ):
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
            distance = (
                abs((date.fromisoformat(rank_date) - target).days)
                if rank_date
                else 10**9
            )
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
    return {
        "reference_date": target.isoformat(),
        "truncated": len(ranked_results) > 10,
        "tasks": results[:10],
    }
