"""Recurrence rule validation and expansion utilities."""
from calendar import monthrange
from datetime import date, datetime, timedelta
import json
from typing import Any, Iterator, List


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

    if set(parsed) - {
        "freq",
        "interval",
        "byweekday",
        "bymonthday",
        "bysetpos",
        "mode",
        "until",
    }:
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

    return parsed


def local_completion_date(completed_at: str) -> date:
    """Return the household host-local date for a stored completion timestamp."""
    parsed = datetime.fromisoformat(completed_at)
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone()
    return parsed.date()


def _month_at(start: date, period_index: int, interval: int) -> tuple[int, int]:
    month_index = start.year * 12 + start.month - 1 + period_index * interval
    return month_index // 12, month_index % 12 + 1


def _month_matches(year: int, month: int, rule: dict) -> list[date]:
    last_day = monthrange(year, month)[1]
    if "bymonthday" in rule:
        requested = rule["bymonthday"]
        requested_days = requested if isinstance(requested, list) else [requested]
        days = {
            min(max(day if day > 0 else last_day + day + 1, 1), last_day)
            for day in requested_days
        }
        return [date(year, month, day) for day in sorted(days)]

    matching_weekdays = [
        date(year, month, day)
        for day in range(1, last_day + 1)
        if date(year, month, day).isoweekday() in rule["byweekday"]
    ]
    if not matching_weekdays:
        return []
    positions = rule["bysetpos"]
    requested_positions = positions if isinstance(positions, list) else [positions]
    selected = set()
    for position in requested_positions:
        if position > 0:
            index = min(position - 1, len(matching_weekdays) - 1)
        else:
            index = max(len(matching_weekdays) + position, 0)
        selected.add(matching_weekdays[index])
    return sorted(selected)


def _period_dates(task: dict, rule: dict, period_index: int) -> list[date]:
    start = date.fromisoformat(task["start_due_date"])
    if "interval_days" in rule or rule["freq"] == "daily":
        interval = rule.get("interval_days", rule.get("interval"))
        candidates = [start + timedelta(days=period_index * interval)]
    elif rule["freq"] == "weekly":
        week_start = start - timedelta(days=start.weekday())
        period_start = week_start + timedelta(weeks=period_index * rule["interval"])
        candidates = [
            period_start + timedelta(days=weekday - 1)
            for weekday in sorted(rule["byweekday"])
        ]
    else:
        year, month = _month_at(start, period_index, rule["interval"])
        candidates = _month_matches(year, month, rule)

    until = date.fromisoformat(rule["until"]) if rule.get("until") else None
    return [
        candidate
        for candidate in candidates
        if candidate >= start and (until is None or candidate <= until)
    ]


def _period_index_on_or_before(start: date, rule: dict, target: date) -> int:
    if "interval_days" in rule or rule["freq"] == "daily":
        interval = rule.get("interval_days", rule.get("interval"))
        return (target - start).days // interval
    if rule["freq"] == "weekly":
        first_week = start - timedelta(days=start.weekday())
        target_week = target - timedelta(days=target.weekday())
        return (target_week - first_week).days // (7 * rule["interval"])
    month_delta = (target.year - start.year) * 12 + target.month - start.month
    return month_delta // rule["interval"]


def recurrence_window(task: dict, target: date | str) -> tuple[date, date] | None:
    """Return the inclusive window in the recurrence period containing target."""
    rule = parse_recurrence(task.get("recurrence_rule"))
    start_value = task.get("start_due_date")
    if rule is None or not start_value:
        return None
    target_date = date.fromisoformat(target) if isinstance(target, str) else target
    start = date.fromisoformat(start_value)
    if target_date < start:
        return None
    period_index = _period_index_on_or_before(start, rule, target_date)
    dates = _period_dates(task, rule, period_index)
    if not dates:
        return None
    window = (dates[0], dates[-1])
    return window if window[0] <= target_date <= window[1] else None


def iter_windows(task: dict, through: date | str) -> Iterator[tuple[date, date]]:
    """Yield recurrence windows whose first date is on or before through."""
    rule = parse_recurrence(task.get("recurrence_rule"))
    start_value = task.get("start_due_date")
    if rule is None or not start_value:
        return
    start = date.fromisoformat(start_value)
    through_date = date.fromisoformat(through) if isinstance(through, str) else through
    if through_date < start:
        return
    last_index = _period_index_on_or_before(start, rule, through_date)
    for index in range(last_index + 1):
        dates = _period_dates(task, rule, index)
        if dates and dates[0] <= through_date:
            yield dates[0], dates[-1]


def next_window_after(task: dict, action_date: date | str) -> tuple[date, date] | None:
    """Return the first fixed recurrence window starting after action_date."""
    rule = parse_recurrence(task.get("recurrence_rule"))
    start_value = task.get("start_due_date")
    if rule is None or not start_value or rule["mode"] != "fixed_interval":
        return None
    start = date.fromisoformat(start_value)
    action = date.fromisoformat(action_date) if isinstance(action_date, str) else action_date
    if action < start:
        first_index = 0
    else:
        first_index = max(0, _period_index_on_or_before(start, rule, action))
    until = date.fromisoformat(rule["until"]) if rule.get("until") else None
    for index in range(first_index, first_index + 10000):
        dates = _period_dates(task, rule, index)
        if dates and dates[0] > action:
            return dates[0], dates[-1]
        if until is not None:
            period_start = _period_dates(task, rule, index)
            if not period_start and date.fromisoformat(start_value) > until:
                return None
            if dates and dates[-1] >= until:
                return None
            if rule["freq"] == "monthly":
                year, month = _month_at(start, index, rule["interval"])
                if date(year, month, 1) > until:
                    return None
            elif rule["freq"] == "weekly":
                if start - timedelta(days=start.weekday()) + timedelta(
                    weeks=index * rule["interval"]
                ) > until:
                    return None
            elif start + timedelta(days=index * rule.get(
                "interval_days", rule.get("interval")
            )) > until:
                return None
    return None


def _window_distance(action: date, window: tuple[date, date]) -> int:
    start, end = window
    if action < start:
        return (start - action).days
    if action > end:
        return (action - end).days
    return 0


def _pick_nearest_window(
    action: date,
    candidates: list[tuple[Any, tuple[date, date]]],
) -> tuple[Any, tuple[date, date]]:
    # Ties select the later window (largest start date).
    return min(
        candidates,
        key=lambda item: (_window_distance(action, item[1]), -item[1][0].toordinal()),
    )


def _next_after_completion_period_start(action: date, rule: dict) -> date:
    if rule["freq"] == "weekly":
        week_start = action - timedelta(days=action.weekday())
        weekdays = sorted(rule["byweekday"])
        candidates = []
        for offset in (-1, 0, 1):
            candidate_week = week_start + timedelta(weeks=offset)
            dates = [
                candidate_week + timedelta(days=weekday - 1)
                for weekday in weekdays
            ]
            candidates.append((candidate_week, (dates[0], dates[-1])))
        anchor_week, _ = _pick_nearest_window(action, candidates)
        target_week = anchor_week + timedelta(weeks=rule["interval"])
        return target_week + timedelta(days=weekdays[0] - 1)

    base_month = date(action.year, action.month, 1)
    candidates = []
    for offset in (-1, 0, 1):
        year, month = _month_at(base_month, offset, 1)
        dates = _month_matches(year, month, rule)
        if dates:
            candidates.append(((year, month), (dates[0], dates[-1])))
    (anchor_year, anchor_month), _ = _pick_nearest_window(action, candidates)
    target_year, target_month = _month_at(
        date(anchor_year, anchor_month, 1),
        1,
        rule["interval"],
    )
    return _month_matches(target_year, target_month, rule)[0]


def next_after_completion_due_date(task: dict) -> str | None:
    """Return the next due date for a supported completion-relative recurrence."""
    rule = parse_recurrence(task.get("recurrence_rule"))
    start_value = task.get("start_due_date")
    if not rule or rule.get("mode") != "after_completion" or not start_value:
        return None

    try:
        start_date = date.fromisoformat(start_value)
    except (TypeError, ValueError):
        return None

    completion_dates = []
    for completion in task.get("_completion_dates", []):
        try:
            completion_dates.append(local_completion_date(completion))
        except (TypeError, ValueError):
            continue

    if not completion_dates:
        initial = recurrence_window(task, start_date)
        if initial is None:
            return None
        next_date = initial[0]
    elif rule.get("freq") == "daily" or "interval_days" in rule:
        interval = rule.get("interval_days", rule.get("interval"))
        next_date = max(completion_dates) + timedelta(days=interval)
    else:
        next_date = _next_after_completion_period_start(max(completion_dates), rule)

    until = date.fromisoformat(rule["until"]) if rule.get("until") else None
    if until is not None and next_date > until:
        return None
    return next_date.isoformat()


def expand(task: dict, date_value: str) -> List[dict]:
    """Return the recurrence window applicable to the given date."""
    target = date.fromisoformat(date_value)
    if task.get("due_date"):
        if date.fromisoformat(task["due_date"]) == target:
            return [{
                "task_id": task.get("id"),
                "due_date": date_value,
                "end_date": date_value,
            }]
        return []

    rule = parse_recurrence(task.get("recurrence_rule"))
    if rule is None:
        return []
    if rule["mode"] == "after_completion":
        next_due_date = next_after_completion_due_date(task)
        if next_due_date is None:
            return []
        task = {**task, "start_due_date": next_due_date}
    window = recurrence_window(task, target)
    if window is None:
        return []
    return [{
        "task_id": task.get("id"),
        "due_date": window[0].isoformat(),
        "end_date": window[1].isoformat(),
    }]
