# Home Assistant Service Contract

## Service boundary and identity

The frontend calls the existing Pyscript service:

- Domain: `pyscript`
- Service: `handle_request`
- Request: `{ action: string, params: object }`
- Response: the action result, returned directly by the Home Assistant service
  response

The Pyscript entry point is `ha/pyscript/todo_services.py`. The decorated
service accepts Pyscript's injected `context`; `context.user_id` is the
authenticated caller. Resolve it against synchronized Home Assistant users
before executing any user-facing action. Reject missing identities and users
not in the household. Never accept a caller identity from `params`.

All authenticated household members may create, view, update, complete, and
delete any household task. Assignment is not an authorization boundary.
Operational initialization and user synchronization are not panel actions.
The panel does not create app-level users or credentials.

The frontend must not call `todo_system.request`, expect an `id`/`data`
envelope, or wait for a `todo_response` event. Rejected calls remain errors;
the frontend must not turn them into successful empty results. Keep HA user
IDs internal: task, member, and history projections return readable names,
not Home Assistant IDs.

## Actions

### `list_due`

- Params: `{ date: "YYYY-MM-DD" }`
- Uses caller identity to return only open occurrences applicable on `date`:
  - individual tasks assigned to the caller
  - shared tasks, once, for every household member
  - no unassigned tasks
- An interval occurrence completed on any date in its window is omitted for
  the rest of that inclusive window.
- Result:
  `{ date, occurrences: [{ occurrence_id, task_id, due_date, completed_at: null, task }] }`
- `task` includes readable `assignment_scope`, `assignee_name` when
  individual, and readable schedule details; it never includes HA user IDs.

### `create_task`

- Params:
  `{ task: { title, description?, assignment_scope, assignee_name?, due_date?, start_due_date?, end_due_date?, recurrence_rule?, meta? } }`
- `assignment_scope` is required and is one of `individual`, `shared`, or
  `unassigned`.
- Individual tasks require the exact readable name of a current household
  member in `assignee_name`. Shared and unassigned tasks must omit it.
- Schedule fields follow the mutually exclusive forms in Schedule validation.
- Result: `{ created_id, task }`, with readable assignment fields.

### `update_task`

- Params: `{ task_id, fields }`
- Supports task fields including `assignment_scope` and `assignee_name`.
- Omitted fields remain unchanged. Validate the resulting assignment and
  schedule together before persisting; a failed update leaves the task
  unchanged. Individual scope requires a current member; other scopes prohibit
  an assignee.
- Result: `{ updated_id, fields }`, with readable assignment fields.

### `delete_task`

- Params: `{ task_id }`
- Deletes the selected task and its dependent occurrence history according to
  the existing foreign-key behavior.
- Result: `{ deleted_id }`

### `complete_occurrence`

- Params: `{ task_id, due_date: "YYYY-MM-DD" }`
- The caller must be a household member. Reject dates that are not eligible
  under the task schedule.
- For a due interval, any eligible date completes the one interval occurrence
  and suppresses it for every remaining date in the window.
- For shared tasks, completion closes the occurrence for all members.
- A repeated or concurrent completion returns an already-completed error and
  does not add another completion or change the original actor/timestamp.
- Result:
  `{ completed: { occurrence_id, task_id, due_date, completed_at, completed_by_name } }`

### `get_task_history`

- Params: `{ task_id, limit?, offset?, from_date?, to_date? }`
- Returns completed occurrences, ordered by completion date descending.
  `from_date` and `to_date` are inclusive filters on the stored occurrence
  date. `limit` and `offset` bound the result.
- Each occurrence includes `completed_by_name` when available. Legacy records
  without a recorded actor return `null`.
- Result: `{ task_id, total, limit, offset, occurrences }`

### `list_tasks`

- Params:
  `{ assignee_name?, assignment_scope?, date?, recurrence?: "any" | "recurring" | "non_recurring", limit?, offset? }`
- Returns household tasks the caller may manage, using readable assignment
  fields. `date`, when supplied, selects tasks applicable on that household
  local date; completed interval occurrences are not applicable.
- Result:
  `{ total, limit, offset, tasks: [{ id, title, description, assignment_scope, assignee_name, due_date, start_due_date, end_due_date, recurrence_rule, meta }] }`

### `list_users`

- Params: none.
- Returns the current synchronized household member names for assignment
  selection, without Home Assistant IDs:
  `{ users: [{ name, username? }] }`

`create_user` is not a panel action. Home Assistant user synchronization is
the source of household membership.

## Schedule validation

Task create and update accept exactly one schedule form:

- No schedule fields for an unscheduled task.
- `due_date` alone for a one-time task.
- Both `start_due_date` and `end_due_date` for an inclusive interval;
  `start_due_date` must not follow `end_due_date`.
- `start_due_date` and a valid `recurrence_rule` for recurrence. Optional
  `recurrence_rule.until` is an inclusive last eligible date.

Reject incomplete intervals, a recurrence without its start date, and any
combination of schedule forms. Updates validate against the task's existing
schedule, so invalid partial changes do not persist.

## Recurrence

The service accepts recurrence rules as JSON objects and stores them as JSON
text in the existing column. Canonical rules use `freq` (`daily`, `weekly`, or
`monthly`), a positive `interval`, applicable selectors, optional `mode`
(`fixed_interval` or `after_completion`), and optional inclusive `until`.
Weekly selectors use ISO weekdays. Monthly day-of-month rules use
`bymonthday`; monthly weekday-of-month rules use `byweekday` and `bysetpos`.
Missing calendar dates or weekday ordinals are skipped, not clamped.
`after_completion` is supported for custom N-day, N-week, and N-month
intervals, not weekday/monthly calendar selectors. Legacy `interval_days`
rules remain supported as fixed intervals.

The recovered backend currently validates canonical rules but expands only
legacy `interval_days` rules. Do not rely on canonical schedules until
expansion and due-selection tests pass against the recovered backend.

## Storage and privacy guarantees

- `todo_system.config.DB_PATH` is authoritative. All adapters pass the
  resolved path explicitly to storage helpers.
- Task and history results omit HA IDs. The service uses them only for
  internal identity resolution and completion attribution.
- A migration adds assignment scope and nullable completion actor data.
  Existing assigned tasks become individual; unassigned rows remain
  unassigned; historical completion actors remain unknown.
- Tests use temporary databases and never inspect or migrate the configured
  production database.
