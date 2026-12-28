"""Pyscript service registrations for assistant-facing task actions."""
from typing import Any

from pyscripts.assistant_actions import (
    complete_assistant_task,
    create_assistant_task,
    delete_assistant_task,
    get_due_assistant_tasks,
    get_task_history_assistant,
    list_household_members,
    search_assistant_tasks,
    update_assistant_task,
)


@service(supports_response="only")
def todo_list_household_members() -> dict[str, Any]:
    """List current household usernames without internal user IDs."""
    return list_household_members()


@service(supports_response="only")
def todo_search_tasks(
    query: str | None = None,
    assignee_username: str | None = None,
    schedule_status: str = "any",
    reference_date: str | None = None,
    include_completed: bool = False,
) -> dict[str, Any]:
    """Search existing tasks with bounded, read-only results."""
    return search_assistant_tasks({
        "query": query,
        "assignee_username": assignee_username,
        "schedule_status": schedule_status,
        "reference_date": reference_date,
        "include_completed": include_completed,
    })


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
) -> dict[str, Any]:
    """Create one validated household task."""
    return create_assistant_task(
        {
            "title": title,
            "description": description,
            "assignment_scope": assignment_scope,
            "assignee_username": assignee_username,
            "due_date": due_date,
            "start_due_date": start_due_date,
            "end_due_date": end_due_date,
            "recurrence_interval_days": recurrence_interval_days,
            "recurrence_mode": recurrence_mode,
        }
    )


@service(supports_response="only")
def todo_get_due_tasks(date: str | None = None) -> dict[str, Any]:
    """Retrieve task occurrences for an ISO date or household-local today."""
    return get_due_assistant_tasks(date)


@service(supports_response="only")
def todo_complete_task(
    task_id: int, due_date: str | None = None
) -> dict[str, Any]:
    """Complete an occurrence; infer its date when the schedule is unambiguous."""
    return complete_assistant_task(task_id, due_date)


@service(supports_response="only")
def todo_delete_task(
    task_id: int,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Delete a task only after explicit affirmative confirmation."""
    return delete_assistant_task(task_id, confirmed)


@service(supports_response="only")
def todo_get_task_history(
    task_id: int,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Retrieve bounded completion history for one task."""
    return get_task_history_assistant(task_id, limit, offset)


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
    clear_recurrence: bool = False,
) -> dict[str, Any]:
    """Apply an allowlisted partial update atomically."""
    fields: dict[str, Any] = {"task_id": task_id}
    optional_fields = {
        "title": title,
        "description": description,
        "assignment_scope": assignment_scope,
        "assignee_username": assignee_username,
        "due_date": due_date,
        "start_due_date": start_due_date,
        "end_due_date": end_due_date,
        "recurrence_interval_days": recurrence_interval_days,
        "recurrence_mode": recurrence_mode,
    }
    for name, value in optional_fields.items():
        if value is not None:
            fields[name] = value
    if clear_recurrence:
        fields["clear_recurrence"] = True
    return update_assistant_task(fields)
