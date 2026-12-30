# Assistant Action Contract

**Feature**: [Assistant Task Actions](../spec.md)

The assistant uses eight separate Home Assistant scripts exposed to Assist. Each script calls a response-capable service in Pyscript's `pyscript` domain and returns its structured result. The assistant-facing scripts are the public tool surface; the existing `pyscript.handle_request` dispatcher is not exposed as a tool.

## Common Contract

- Script tools have distinct names and concise descriptions that tell the assistant when to use them.
- Every field has a description with its meaning, expected format, and allowed values.
- The script returns a dictionary containing either `status: "ok"` and `data`, or `status: "error"` and a readable `error`.
- The action must not claim success if the service fails or returns an error.
- Assistant-facing results must not expose internal task-system user IDs or raw Home Assistant user IDs; include the current username when an assignee is needed.
- Both household members may invoke all task tools for all household tasks; assignment does not limit task management permissions.
- Date values use ISO `YYYY-MM-DD` in the Home Assistant household timezone.
- Recurrence uses the existing canonical JSON format.

## `script.todo_list_household_members`

**Purpose**: List the current Home Assistant usernames known to the task system. Use this before assigning a task if the assistant does not already have a current member list. Match the user's request to one returned username; ask for clarification instead of guessing.

### Inputs

No inputs.

### Success result

```json
{
  "status": "ok",
  "data": {
    "members": [
      {
        "username": "alex"
      },
      {
        "username": "sam"
      }
    ]
  }
}
```

Only usernames are returned. Task-system IDs, raw Home Assistant user IDs, and other internal user data are not exposed. An empty users table returns `"members": []`.

### Errors

Return `status: "error"` if member retrieval fails.

## `script.todo_create_task`

**Purpose**: Create one household chore when the user asks to add a task. If an assignee is requested, use the exact username from `script.todo_list_household_members` that matches the user's request; ask for clarification if it does not identify one listed username.

### Inputs

| Field | Type | Required | Description |
|---|---|---:|---|
| `title` | string | Yes | Short task title |
| `description` | string | No | Optional details |
| `assignment_scope` | string | No | `individual`, `shared`, or `unassigned`; defaults to `unassigned` |
| `assignee_username` | string | Conditional | Exact username returned by `script.todo_list_household_members`; required for `individual`, omitted for `shared` or `unassigned` |
| `due_date` | date | No | One due date; do not combine with a due window |
| `start_due_date` | date | No | Inclusive start of the due window; supply with `end_due_date` |
| `end_due_date` | date | No | Inclusive end of the due window; supply with `start_due_date` |
| `recurrence_interval_days` | positive integer | No | Interval in days between occurrences. Omit for a non-recurring task. Requires `start_due_date`; do not combine with `due_date` or `end_due_date`. |
| `recurrence_mode` | string | No | `fixed_interval` or `after_completion`; defaults to `fixed_interval` when an interval is supplied. Requires `recurrence_interval_days`. |
| `recurrence_until` | date | No | Inclusive final scheduled date in `YYYY-MM-DD` format. Requires a recurrence interval. |

`shared` assigns the task to both current household members. Results identify both members in `assignee_usernames`; an individual task returns one username and an unassigned task returns an empty list. A single due date is for a one-time task. A due window requires both endpoints and cannot be combined with a single due date or recurrence. A recurring task requires `start_due_date` and `recurrence_interval_days`; it does not create cloned task rows. For `fixed_interval`, due dates remain anchored to `start_due_date` independent of completion. For `after_completion`, the first occurrence is due at `start_due_date`; after completion, the next is due `recurrence_interval_days` after that completion's household-local date. Both household members can manage any task regardless of assignment.

`recurrence_until` is inclusive. Its final occurrence remains actionable after
the cutoff if unresolved; resolving it does not create a later occurrence.

### Success result

```json
{
  "status": "ok",
  "data": {
    "task_id": 42,
    "title": "Clean the kitchen",
    "assignment_scope": "individual",
    "assignee_usernames": ["alex"],
    "due_date": "2026-12-21",
    "start_due_date": null,
    "end_due_date": null,
    "recurrence_rule": null
  }
}
```

### Errors

Return `status: "error"` for a missing title, invalid assignment-scope/username combination, unknown or ambiguous username, invalid date, incomplete/reversed due window, conflicting schedule forms, or invalid recurrence. No task is created on validation failure.

## `script.todo_get_due_tasks`

**Purpose**: Retrieve uncompleted task occurrences applicable to a requested date. Use today in the household timezone when no date is specified. Completed occurrences are available through the task-history action, not this due-task list.

### Inputs

| Field | Type | Required | Description |
|---|---|---:|---|
| `date` | date | No | Date to query in `YYYY-MM-DD`; defaults to the current household-local date |

### Success result

```json
{
  "status": "ok",
  "data": {
    "date": "2026-12-21",
    "occurrences": [
      {
        "occurrence_id": null,
        "task_id": 42,
        "title": "Clean the kitchen",
        "description": null,
        "assignment_scope": "individual",
        "assignee_usernames": ["alex"],
        "due_date": "2026-12-21",
        "start_due_date": null,
        "end_due_date": null,
        "recurrence_rule": null,
        "completed": false,
        "completed_at": null
      }
    ]
  }
}
```

An empty result is `"occurrences": []`, including when all occurrences for that date have already been completed. Every returned occurrence is open (`completed: false`, `completed_at: null`). Returned task IDs must be preserved so the assistant can target a completion request without relying on title matching alone.

### Errors

Return `status: "error"` for an invalid date or a task retrieval failure.

## `script.todo_complete_task`

**Purpose**: Complete one specific task occurrence. If the task or occurrence cannot be identified uniquely from the conversation, first retrieve due tasks or search for the task, then ask the user to choose if ambiguous. Do not guess. For a shared task, either household member's completion closes the occurrence for both.

### Inputs

| Field | Type | Required | Description |
|---|---|---:|---|
| `task_id` | integer | Yes | Stable identifier returned by due-task retrieval or task search |
| `due_date` | date | No | Date of the occurrence to complete. If omitted, infer a unique scheduled occurrence; use today's occurrence for fixed-interval or due-window tasks only when one is due today. An unscheduled, non-recurring task is recorded as completed today. This is not the next recurrence date. |

### Success result

```json
{
  "status": "ok",
  "data": {
    "task_id": 42,
    "due_date": "2026-12-21",
    "completed": true,
    "completed_at": "2026-12-21T15:04:05+00:00"
  }
}
```

### Errors

Return `status: "error"` if the task does not exist, the date is invalid, or the task is not due on that date. If an omitted date cannot identify an occurrence unambiguously, return an error requesting the occurrence date. For an `after_completion` task, completing the current occurrence automatically determines the next due date from its completion date and interval; the assistant does not provide that next date and no additional task is created. Do not create or complete an unrelated occurrence.

## `script.todo_skip_occurrence`

**Purpose**: Skip a due or overdue recurring occurrence when the household
member explicitly decides not to complete it. The skipped occurrence is
resolved for the household and is not shown in later due retrieval.

### Inputs

| Field | Type | Required | Description |
|---|---|---:|---|
| `task_id` | integer | Yes | Stable identifier returned by due-task retrieval or task search |
| `due_date` | date | Yes | Scheduled date identifying the occurrence to skip |

### Success result

```json
{
  "status": "ok",
  "data": {
    "task_id": 42,
    "due_date": "2026-12-21",
    "skipped": true,
    "next_due_date": "2026-12-28"
  }
}
```

`next_due_date` is `null` when the recurrence has ended, including when the
skipped occurrence was the final occurrence at its inclusive `until` cutoff.
Fixed schedules skip backlog and resume at the first window after the local
skip date. Completion-relative schedules use the skip date as their anchor.

### Errors

Return `status: "error"` for a non-recurring, future, unknown, completed, or
already-skipped occurrence, or for a missing/non-member caller. A rejected
skip does not change task or occurrence state.

## `script.todo_update_task`

**Purpose**: Update an existing task identified by a `task_id` returned from an assistant action. If the task is not known in the conversation, ask the user to identify it; do not guess based on a similar title.

### Inputs

| Field | Type | Required | Description |
|---|---|---:|---|
| `task_id` | integer | Yes | Stable identifier returned by task creation, due-task retrieval, or task search |
| `title` | string or null | No | New non-empty title; null is invalid |
| `description` | string or null | No | New description; null clears it |
| `assignment_scope` | string | No | `individual`, `shared`, or `unassigned`; include when changing assignment |
| `assignee_username` | string | Conditional | Exact current username from the member-list action; required with `assignment_scope: individual` |
| `due_date` | date or null | No | New single due date; null clears it |
| `start_due_date` | date or null | No | New inclusive due-window start; null clears it |
| `end_due_date` | date or null | No | New inclusive due-window end; null clears it |
| `recurrence_interval_days` | positive integer | No | New or changed recurrence interval; requires a start date if one is not already set |
| `recurrence_mode` | string | No | `fixed_interval` or `after_completion`; omitted mode preserves the current mode, or defaults to `fixed_interval` when adding recurrence |
| `recurrence_until` | date or blank | No | Inclusive cutoff. Omission preserves an existing cutoff; a blank value clears only the cutoff. |
| `clear_recurrence` | boolean | No | Set to `true` to stop recurrence. The next pending occurrence becomes a one-time `due_date` and recurrence fields are cleared; an explicitly supplied `due_date` overrides that date. Cannot be combined with recurrence fields. |

Omitted fields remain unchanged. At least one editable field must be provided. To assign to one member, supply `assignment_scope: individual` and an exact username. To assign to both, supply `assignment_scope: shared`; to remove assignment, supply `assignment_scope: unassigned`. A single due date cannot be combined with a due window or recurrence; a due window requires both endpoints and a start not later than its end. When recurrence is added to a one-time task, its existing `due_date` becomes `start_due_date` if no new start is supplied; if a new `start_due_date` is supplied, that date replaces the old one-time date. In either case `due_date` is cleared as part of the same update. A blank date input is treated as an explicit clear. Clearing recurrence converts the next pending scheduled occurrence to a one-time `due_date`, clears the recurrence rule and start date, and leaves completed occurrence history unchanged; an explicitly supplied due date can replace the pending date. Supplying `recurrence_mode` without an interval changes the mode of an existing recurrence and is invalid if none exists. Recurrence requires a start date and a positive interval. Only documented fields may be updated.

When updating recurrence, omitting `recurrence_until` preserves the current
cutoff; submitting a blank value removes only the cutoff.

### Success result

```json
{
  "status": "ok",
  "data": {
    "task_id": 42,
    "updated_fields": ["description"],
    "assignment_scope": "individual",
    "title": "Clean the kitchen",
    "due_date": null,
    "start_due_date": null,
    "end_due_date": null,
    "assignee_usernames": ["alex"]
  }
}
```

### Errors

Return `status: "error"` for an unknown task, no editable fields, unsupported field, invalid assignment scope, unknown or ambiguous username, or invalid schedule combination. No fields are changed on validation failure.

## `script.todo_delete_task`

**Purpose**: Permanently delete one task and its occurrence/completion history. In a separate conversation turn, identify the task to the user and obtain explicit verbal confirmation. State that the task and its completion history will be removed. Do not call the action if the user declines, is ambiguous, or has not confirmed.

### Inputs

| Field | Type | Required | Description |
|---|---|---:|---|
| `task_id` | integer | Yes | Stable identifier returned by task creation, due-task retrieval, or task search |
| `confirmed` | boolean | Yes | Must be `true` only after the user explicitly confirms deletion of this identified task |

### Success result

```json
{
  "status": "ok",
  "data": {
    "task_id": 42,
    "deleted": true
  }
}
```

### Errors

Return `status: "error"` if the task does not exist or `confirmed` is not `true`. A failed or unconfirmed request must not delete the task.

## `script.todo_get_task_history`

**Purpose**: Retrieve completed occurrences for one identified task. This is completion history only, not a history of task edits or deletions.

### Inputs

| Field | Type | Required | Description |
|---|---|---:|---|
| `task_id` | integer | Yes | Stable identifier returned by task creation, due-task retrieval, or task search |
| `limit` | integer | No | Page size from 1 to 100; defaults to 50 |
| `offset` | integer | No | Non-negative number of completed occurrences to skip; defaults to 0 |

### Success result

```json
{
  "status": "ok",
  "data": {
    "task_id": 42,
    "total": 3,
    "limit": 50,
    "offset": 0,
    "occurrences": [
      {
        "occurrence_id": 21,
        "due_date": "2026-12-19",
        "completed_at": "2026-12-19T15:04:05+00:00"
      }
    ]
  }
}
```

Only completed occurrences for the specified task are returned, newest due date first. An empty history returns an empty `occurrences` array and `total: 0`. A shared task has one global completion history; completion by either member is reflected for both.

### Errors

Return `status: "error"` for an unknown task, a page size outside 1-100, a negative offset, or a history retrieval failure.

## `script.todo_search_tasks`

**Purpose**: Find existing tasks by title, household member, or schedule status. Use it to identify a task before updating, deleting, completing, or reviewing its history, and to answer questions about its assignment or schedule without needing a separate due-task lookup. By default, return tasks with open work; set `include_completed` to also return completed-only tasks and completed-occurrence details for matching tasks. This tool is read-only. Do not use partial-title matches to mutate a task without confirming which result the user means.

### Inputs

| Field | Type | Required | Description |
|---|---|---:|---|
| `query` | string | Conditional | Title text to match as a case-insensitive substring. May be omitted only when `assignee_username` or `schedule_status: unscheduled` is supplied. If supplied, it must contain non-whitespace text. |
| `assignee_username` | string | No | Optional case-insensitive exact username filter; shared tasks match either household member |
| `schedule_status` | string | No | `any` (default) or `unscheduled`; unscheduled means no single due date, due window, or recurrence schedule, independent of assignment |
| `reference_date` | date | No | Date used to rank due dates; defaults to today in the household timezone |
| `include_completed` | boolean | No | Defaults to `false`; when `true`, include completed-occurrence details and tasks with no open occurrence, including completed unscheduled tasks |

At least one narrowing criterion is required: `query`, `assignee_username`, or `schedule_status: unscheduled`. `schedule_status: any`, `reference_date`, and `include_completed` do not count as narrowing criteria. In particular, setting `schedule_status: any` or `include_completed: true` does not permit a query-less, username-less search unless `schedule_status: unscheduled` is also supplied. The query may be omitted when filtering by username alone, by unscheduled status alone, or by both.

### Success result

```json
{
  "status": "ok",
  "data": {
    "reference_date": "2026-12-21",
    "truncated": false,
    "tasks": [
      {
        "task_id": 42,
        "title": "Clean the kitchen",
        "description": null,
        "assignment_scope": "shared",
        "assignee_usernames": ["alex", "sam"],
        "due_date": null,
        "start_due_date": "2026-12-21",
        "end_due_date": null,
        "recurrence_rule": {
          "interval_days": 7,
          "mode": "fixed_interval"
        },
        "matched_due_date": "2026-12-21",
        "completed_occurrence": {
          "due_date": "2026-12-14",
          "completed_at": "2026-12-14T15:04:05+00:00"
        }
      }
    ]
  }
}
```

Each result includes the task's readable details and full schedule configuration (`due_date`, `start_due_date`, `end_due_date`, and `recurrence_rule`) so the assistant can answer task questions, such as the recurrence rule, from the search result alone. By default, include scheduled tasks that have an open occurrence and unscheduled tasks with no completed occurrence. A scheduled occurrence is open when it has not been completed; its due date may be in the past, so overdue work remains searchable. `matched_due_date` is the scheduled date of the open occurrence closest to `reference_date`, or `null` when the task has no open scheduled occurrence. If two open scheduled dates are equally close, select the earlier date.

When `include_completed` is true, include `completed_occurrence` as the completed occurrence whose due date is closest to `reference_date`, for any matching task with completed occurrences, whether or not it also has open work. Use the earlier due date to break ties. The object has `due_date` and `completed_at`; use `null` when no completed occurrence is available or `include_completed` is false. A completed unscheduled task has `matched_due_date: null`; its `completed_occurrence` describes the recorded completion nearest to `reference_date`.

No matches return `"tasks": []` and `truncated: false`. Return at most ten tasks; set `truncated: true` when additional tasks match the supplied filters. Sort tasks with open work first. Within each group, sort dated results by the absolute distance between the applicable date (`matched_due_date` for open work or `completed_occurrence.due_date` for completed-only work) and `reference_date`; undated tasks sort after dated tasks in the same group. Break remaining ties by `task_id`. The `unscheduled` filter classifies tasks with no single due date, due window, or recurrence schedule independently of assignment or occurrence history; `include_completed` controls whether completed unscheduled tasks are returned. A due-window or recurring task remains scheduled even when it has no occurrence due on `reference_date`. The assistant should ask the user to choose if multiple candidates match, and should ask to refine a query when results are truncated.

### Errors

Return `status: "error"` for a supplied query containing only whitespace, when no narrowing criterion is supplied, an invalid schedule-status value, invalid reference date, invalid username filter, a non-boolean `include_completed` value, or search failure.

## Internal Pyscript Services

The exposed scripts call these response-capable services. They are implementation boundaries, not additional assistant tools.

| Service | Inputs | Result |
|---|---|---|
| `pyscript.todo_list_household_members` | None | Structured member-list success/error; never includes raw HA user IDs |
| `pyscript.todo_search_tasks` | `query` or at least one of username / `unscheduled` schedule filter; optional remaining filters, reference date, and `include_completed` | Structured search result, capped at ten candidates |
| `pyscript.todo_create_task` | The create-task fields above, including separate `recurrence_interval_days` and `recurrence_mode` inputs | Structured create success/error |
| `pyscript.todo_get_due_tasks` | `date` (optional) | Structured due-list success/error |
| `pyscript.todo_complete_task` | `task_id`, optional `due_date` | Structured completion success/error; omitted date is inferred when unambiguous |
| `pyscript.todo_skip_occurrence` | `task_id`, `due_date` | Structured skip success/error; returns the next scheduled date or `null` |
| `pyscript.todo_update_task` | The update-task fields above | Structured update success/error; changes only allowlisted supplied fields |
| `pyscript.todo_delete_task` | `task_id`, `confirmed` | Structured delete success/error; confirmation required |
| `pyscript.todo_get_task_history` | `task_id`, `limit`, `offset` | Structured completed-history page/error |
