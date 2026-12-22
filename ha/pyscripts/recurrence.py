"""Minimal recurrence parsing and expansion utilities."""
from datetime import datetime, timedelta
import json
from typing import List


def parse_recurrence(recurrence_json: str | None):
    """Parse a simple JSON recurrence rule.

    Supported form: {"interval_days": 7}
    Returns dict or None.
    """
    if not recurrence_json:
        return None
    if isinstance(recurrence_json, dict):
        rule = recurrence_json
    else:
        try:
            rule = json.loads(recurrence_json)
        except Exception:
            return None
    if not isinstance(rule, dict):
        return None
    try:
        interval = int(rule.get("interval_days", 0))
    except (TypeError, ValueError):
        return None
    if interval <= 0:
        return None
    mode = rule.get("mode", "fixed_interval")
    if mode not in ("fixed_interval", "after_completion"):
        return None
    return {"interval_days": interval, "mode": mode}


def local_completion_date(completed_at: str):
    """Return a completion timestamp's date in the host's local timezone."""
    parsed = datetime.fromisoformat(completed_at)
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone()
    return parsed.date()


def next_after_completion_due_date(task: dict) -> str | None:
    """Return the sole active due date for an after-completion recurrence."""
    rule = parse_recurrence(task.get("recurrence_rule"))
    start = task.get("start_due_date")
    if not rule or rule["mode"] != "after_completion" or not start:
        return None
    try:
        start_date = datetime.fromisoformat(start).date()
    except (TypeError, ValueError):
        return None

    completion_dates = []
    for completion in task.get("_completion_dates", []):
        try:
            completion_dates.append(local_completion_date(completion))
        except (TypeError, ValueError):
            continue
    previous_date = max(completion_dates, default=start_date)
    interval = rule["interval_days"]
    if not completion_dates:
        return start_date.isoformat()
    return (previous_date + timedelta(days=interval)).isoformat()


def expand(task: dict, date: str) -> List[dict]:
    """Return occurrences for the given ISO date string.

    This is intentionally minimal: supports a single `interval_days` rule
    or a fixed `due_date`.
    """
    out = []
    target = datetime.fromisoformat(date).date()

    # explicit occurrence stored on task
    if task.get("due_date"):
        try:
            d = datetime.fromisoformat(task["due_date"]).date()
            if d == target:
                out.append({"task_id": task.get("id"), "due_date": date})
            return out
        except Exception:
            pass

    rule = parse_recurrence(task.get("recurrence_rule"))
    if not rule:
        return out

    interval = rule["interval_days"]

    try:
        start = task.get("start_due_date")
        if not start:
            return out
        start_date = datetime.fromisoformat(start).date()
        if rule["mode"] == "after_completion":
            next_due = next_after_completion_due_date(task)
            if next_due == date:
                out.append({"task_id": task.get("id"), "due_date": date})
            return out

        days = (target - start_date).days
        if days >= 0 and days % interval == 0:
            out.append({"task_id": task.get("id"), "due_date": date})
    except Exception:
        return out

    return out
