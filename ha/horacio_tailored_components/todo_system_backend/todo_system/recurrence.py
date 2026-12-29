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
    if not rule or "interval_days" not in rule:
        return out

    interval = int(rule.get("interval_days", 0))
    if interval <= 0:
        return out

    # If task has a start_due_date, check if target falls on the interval
    try:
        start = task.get("start_due_date")
        if not start:
            return out
        start_date = datetime.fromisoformat(start).date()
        days = (target - start_date).days
        if days >= 0 and days % interval == 0:
            out.append({"task_id": task.get("id"), "due_date": date})
    except Exception:
        return out

    return out
