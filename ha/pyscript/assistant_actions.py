"""Pyscript service registrations for assistant-facing task actions."""
from typing import Any

from pyscripts.assistant_actions import (
    create_assistant_task,
    get_due_assistant_tasks,
    list_household_members,
)


@service(supports_response="only")
def todo_list_household_members() -> dict[str, Any]:
    """List current household usernames without internal user IDs."""
    return list_household_members()


@service(supports_response="only")
def todo_create_task(
    title: str,
    description: str | None = None,
    assignment_scope: str = "unassigned",
    assignee_username: str | None = None,
    due_date: str | None = None,
    start_due_date: str | None = None,
    end_due_date: str | None = None,
    recurrence_rule: dict[str, Any] | str | None = None,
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
            "recurrence_rule": recurrence_rule,
        }
    )


@service(supports_response="only")
def todo_get_due_tasks(date: str | None = None) -> dict[str, Any]:
    """Retrieve task occurrences for an ISO date or household-local today."""
    return get_due_assistant_tasks(date)
