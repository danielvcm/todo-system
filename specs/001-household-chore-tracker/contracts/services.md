# Home Assistant Service Contract

## Service boundary and identity

The frontend calls the existing Pyscript service:

- Domain: `pyscript`
- Service: `handle_request`
- Request: `{ action: string, params: object }`
- Response: the action result, returned directly by the Home Assistant service
  response

The Pyscript entry point is `ha/pyscript/todo_services.py`. As consolidated
by [Feature 003](../../003-shared-task-backend/spec.md), this single deployed
file registers both the panel's `pyscript.handle_request` dispatcher and the
nine direct top-level response-only assistant services
(`todo_list_household_members`, `todo_search_tasks`, `todo_create_task`,
`todo_get_due_tasks`, `todo_complete_task`, `todo_delete_task`,
`todo_get_task_history`, `todo_update_task`, and `todo_skip_occurrence`).
Preserve those assistant services and the module's observability
instrumentation (structured identity-free logs, trailing-5-minute metrics, and
deduplicated critical alerts) when making Feature 001 changes.

The decorated service accepts Pyscript's injected `context`; `context.user_id`
is the authenticated caller. Resolve it against synchronized Home Assistant
users before executing any user-facing action. Reject missing identities and
users not in the household. Never accept a caller identity from `params`.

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
- Uses caller identity to return only open occurrences applicable on `date`,
  including uncompleted overdue items:
  - individual tasks assigned to the caller
  - shared tasks, once, for every household member
  - no unassigned tasks
  - one-time tasks with `due_date <= date` and no completion
  - interval tasks with `start_due_date <= date` and no completion in
    `[start_due_date, end_due_date]` (overdue when `end_due_date < date`)
  - recurring tasks with an active or overdue unresolved occurrence
- An interval occurrence completed on any eligible date in its window is
  omitted for the rest of that inclusive window and never appears as overdue.
- Result:
  `{ date, occurrences: [{ occurrence_id, task_id, due_date, completed_at: null, task }] }`
  where overdue items retain their original `due_date` (or window end date for
  overdue intervals) so the UI can distinguish overdue from due-today items.
- `task` includes readable `assignment_scope`, `assignee_username` when
  individual, and readable schedule details; it never includes HA user IDs.

### `create_task`

- Params:
  `{ task: { title, description?, assignment_scope, assignee_username?, due_date?, start_due_date?, end_due_date?, recurrence_rule?, meta? } }`
- `assignment_scope` is required and is one of `individual`, `shared`, or
  `unassigned`.
- Individual tasks require the exact readable username of a current household
  member in `assignee_username`. Shared and unassigned tasks must omit it.
- Schedule fields follow the mutually exclusive forms in Schedule validation.
- Result: `{ created_id, task }`, with readable assignment fields.

### `update_task`

- Params: `{ task_id, fields }`
- Supports task fields including `assignment_scope` and `assignee_username`.
- Omitted fields remain unchanged. Validate the resulting assignment and
  schedule together before persisting; a failed update leaves the task
  unchanged. Individual scope requires a current member; other scopes prohibit
  an assignee.
- Result: `{ updated_id, fields }`, with readable assignment fields.

### `delete_task`

- Params: `{ task_id }`
- Deletes the selected task and its dependent occurrence history according to
  the existing foreign-key behavior.
- Result: `{ deleted_id, title }`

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
  `{ completed: { occurrence_id, task_id, due_date, completed_at, completed_by_username }, already_completed }`

### `skip_occurrence` (Feature 003)

- Params: `{ task_id, due_date: "YYYY-MM-DD" }`
- Skips a due, unresolved recurring occurrence (active window or overdue),
  persisting `state: "skipped"`, `skipped_at`, and internal actor metadata in
  `occurrences.data`. Fixed schedules advance strictly past the local skip
  date (skipping backlog); `after_completion` schedules use the skip date as
  their anchor. Non-recurring, future, unknown, completed, or already-skipped
  occurrences fail explicitly without mutating state.
- Result: `{ skipped: { task_id, due_date, skipped_at }, next_due_date }`

### `get_task_history`

- Params: `{ task_id, limit?, offset?, from_date?, to_date? }`
- Returns completed occurrences, ordered by completion date descending.
  `from_date` and `to_date` are inclusive filters on the stored occurrence
  date. `limit` and `offset` bound the result.
- Each occurrence includes `completed_by_username` when available. Legacy
  records without a recorded actor return `null`.
- Result: `{ task_id, total, limit, offset, occurrences }`

### `list_tasks`

- Params:
  `{ assignee_username?, assignment_scope?, date?, recurrence?: "any" | "recurring" | "non_recurring", limit?, offset? }`
- Returns household tasks the caller may manage, using readable assignment
  fields. `date`, when supplied, selects tasks applicable on that household
  local date; completed interval occurrences are not applicable.
- Result:
  `{ total, limit, offset, tasks: [{ id, title, description, assignment_scope, assignee_username, due_date, start_due_date, end_due_date, recurrence_rule, meta }] }`

### `search_tasks` (Feature 003)

- Shared task search operation exposed directly through `pyscript.handle_request`
  for reuse by the panel without assistant-specific wrappers. See
  [shared-task-operations.md](../../003-shared-task-backend/contracts/shared-task-operations.md)
  for full filter/result details.

### `get_operational_status` (Feature 003)

- Read-only action on `pyscript.handle_request` (not a separate Pyscript
  service). Verifies current membership via a read-only SQLite connection
  first (failing closed without creating the database), then returns
  `{ status: "ready" | "not_ready", metrics }` with trailing-5-minute metrics
  keyed by fixed surface/operation labels. Never exposes the database path or
  household data.

### `list_users`

- Params: none.
- Returns the current synchronized household member usernames for assignment
  selection, without Home Assistant IDs:
  `{ users: [{ username }] }`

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
Missing calendar dates or weekday ordinals are **clamped** to the last/first
valid day or matching weekday in the target month rather than skipped, for
both `fixed_interval` and `after_completion`.
`after_completion` applies to **all** canonical patterns
(`daily`/`interval_days`, `weekly` with any `byweekday`, and `monthly` with
`bymonthday` or `byweekday`+`bysetpos`), mapping the local completion or skip
date to the nearest period window `[earliest, latest]` (ties forward) before
advancing by the configured whole-period interval. Legacy `interval_days`
rules remain supported.

Feature 003 implemented canonical recurrence expansion, period window grouping,
overdue retention (max one unresolved occurrence per task), clamping,
generalized `after_completion`, and explicit skip in the canonical
`todo_system` backend.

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
