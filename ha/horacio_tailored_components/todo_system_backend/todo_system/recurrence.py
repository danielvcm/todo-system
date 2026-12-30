"""Recurrence rule validation and expansion utilities."""
from datetime import date, datetime, timedelta
import json
from typing import Any, List


def _validate_until(value: Any) -> None:
    if not isinstance(value, str):
        raise ValueError("recurrence until must be an ISO date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("recurrence until must be an ISO date") from exc
    if parsed.isoformat() != value:
        raise ValueError("recurrence until must use YYYY-MM-DD")


def _validate_integer(value: Any, label: str, minimum: int, maximum: int) -> None:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{label} must be an integer from {minimum} to {maximum}")


def _validate_integer_list(value: Any, label: str, minimum: int, maximum: int) -> None:
    if not isinstance(value, list) or not value:
        raise ValueError(f"{label} must be a non-empty list")
    for item in value:
        _validate_integer(item, label, minimum, maximum)
    if len(set(value)) != len(value):
        raise ValueError(f"{label} values must be unique")


def parse_recurrence(recurrence_json: str | dict | None) -> dict | None:
    """Parse and validate a canonical or legacy recurrence rule."""
    if recurrence_json is None or recurrence_json == "":
        return None
    if isinstance(recurrence_json, str):
        try:
            rule = json.loads(recurrence_json)
        except json.JSONDecodeError as exc:
            raise ValueError("recurrence_rule must be valid JSON") from exc
    else:
        rule = recurrence_json
    if not isinstance(rule, dict):
        raise ValueError("recurrence_rule must be a JSON object")

    parsed = dict(rule)
    mode = parsed.get("mode", "fixed_interval")
    if mode not in ("fixed_interval", "after_completion"):
        raise ValueError("recurrence mode must be fixed_interval or after_completion")
    parsed["mode"] = mode
    if "until" in parsed:
        _validate_until(parsed["until"])

    if "interval_days" in parsed:
        if set(parsed) - {"interval_days", "mode", "until"}:
            raise ValueError("legacy interval_days rules cannot include calendar selectors")
        _validate_integer(parsed["interval_days"], "interval_days", 1, 2**31 - 1)
        return parsed

    if set(parsed) - {"freq", "interval", "byweekday", "bymonthday", "bysetpos", "mode", "until"}:
        raise ValueError("recurrence_rule contains unsupported fields")
    frequency = parsed.get("freq")
    if frequency not in ("daily", "weekly", "monthly"):
        raise ValueError("recurrence freq must be daily, weekly, or monthly")
    _validate_integer(parsed.get("interval"), "interval", 1, 2**31 - 1)

    has_weekday = "byweekday" in parsed
    has_monthday = "bymonthday" in parsed
    has_setpos = "bysetpos" in parsed
    if frequency == "daily":
        if has_weekday or has_monthday or has_setpos:
            raise ValueError("daily recurrence cannot include calendar selectors")
    elif frequency == "weekly":
        if not has_weekday or has_monthday or has_setpos:
            raise ValueError("weekly recurrence requires byweekday only")
        _validate_integer_list(parsed["byweekday"], "byweekday", 1, 7)
    else:
        if has_monthday == has_weekday or (has_setpos != has_weekday):
            raise ValueError("monthly recurrence requires bymonthday or byweekday with bysetpos")
        if has_monthday:
            monthdays = parsed["bymonthday"]
            if type(monthdays) is int:
                _validate_integer(monthdays, "bymonthday", -31, 31)
                if monthdays == 0:
                    raise ValueError("bymonthday cannot be zero")
            else:
                _validate_integer_list(monthdays, "bymonthday", -31, 31)
                if 0 in monthdays:
                    raise ValueError("bymonthday cannot be zero")
        else:
            _validate_integer_list(parsed["byweekday"], "byweekday", 1, 7)
            set_positions = parsed["bysetpos"]
            if type(set_positions) is int:
                _validate_integer(set_positions, "bysetpos", -5, 5)
                if set_positions == 0:
                    raise ValueError("bysetpos cannot be zero")
            else:
                _validate_integer_list(set_positions, "bysetpos", -5, 5)
                if 0 in set_positions:
                    raise ValueError("bysetpos cannot be zero")

    if mode == "after_completion" and frequency != "daily":
        raise ValueError("after_completion is only supported for interval recurrences")
    return parsed


def local_completion_date(completed_at: str) -> date:
    """Return the household host-local date for a stored completion timestamp."""
    parsed = datetime.fromisoformat(completed_at)
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone()
    return parsed.date()


def next_after_completion_due_date(task: dict) -> str | None:
    """Return the next due date for an interval scheduled after completion."""
    rule = parse_recurrence(task.get("recurrence_rule"))
    start = task.get("start_due_date")
    if not rule or rule.get("mode") != "after_completion" or not start:
        return None

    try:
        start_date = date.fromisoformat(start)
    except (TypeError, ValueError):
        return None

    interval_days = rule.get("interval_days")
    if interval_days is None and rule.get("freq") == "daily":
        interval_days = rule.get("interval")
    if type(interval_days) is not int or interval_days <= 0:
        return None

    completion_dates = []
    for completion in task.get("_completion_dates", []):
        try:
            completion_dates.append(local_completion_date(completion))
        except (TypeError, ValueError):
            continue
    if not completion_dates:
        return start_date.isoformat()
    return (max(completion_dates) + timedelta(days=interval_days)).isoformat()


def expand(task: dict, date: str) -> List[dict]:
    """Return occurrences for the given ISO date string.

    Supports legacy day intervals and completion-relative intervals.
    """
    target = datetime.fromisoformat(date).date()
    out = []

    # explicit occurrence stored on task
    if task.get("due_date"):
        if datetime.fromisoformat(task["due_date"]).date() == target:
            out.append({"task_id": task.get("id"), "due_date": date})
        return out

    rule = parse_recurrence(task.get("recurrence_rule"))
    if not rule or "interval_days" not in rule:
        return out

    until = datetime.fromisoformat(rule["until"]).date() if rule.get("until") else None
    if until is not None and target > until:
        return out

    start = task.get("start_due_date")
    if not start:
        return out
    start_date = datetime.fromisoformat(start).date()

    if rule["mode"] == "after_completion":
        due_date = next_after_completion_due_date(task)
        if due_date == target.isoformat():
            out.append({"task_id": task.get("id"), "due_date": date})
        return out

    days = (target - start_date).days
    if days >= 0 and days % rule["interval_days"] == 0:
        out.append({"task_id": task.get("id"), "due_date": date})

    return out
