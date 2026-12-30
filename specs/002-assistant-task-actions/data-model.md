# Data Model: Assistant Task Actions

**Feature**: [Assistant Task Actions](./spec.md)

## Persistence Decision

This feature reuses the existing SQLite database and `users`, `tasks`, and `occurrences` tables. Add one migration that introduces an explicit task `assignment_scope`; no new tables are required. Store recurrence mode in the existing `recurrence_rule` JSON. Assistant-facing results never expose Home Assistant user IDs or internal user-row IDs.

## Existing Entities

### Household Member (`users`)

An existing Home Assistant user who may be assigned a task.

| Field | Existing representation | Use in assistant actions |
|---|---|---|
| Task-system identity | `id` | Internal only; not returned to the assistant |
| Home Assistant identity | `ha_user_id` | Persistence and internal lookup only; never returned to the assistant |
| Username | `username` | Returned by member lookup and accepted as the assignment value |

The member-list action returns current usernames only. Task creation accepts an exact username from that result and resolves it to a current user record. Unknown or duplicate username matches fail without creating a task. If the user's spoken or typed reference could refer to multiple listed members, the assistant asks for clarification.

### Task (`tasks`)

A chore template with the task details already supported by the system.

| Field | Existing representation | Validation/use |
|---|---|---|
| Identifier | `id` | Stable identifier returned by creation, retrieval, search, update, and other task actions |
| Title | `title` | Required on creation |
| Description | `description` | Optional |
| Assignment scope | `assignment_scope` (new) | `individual`, `shared`, or `unassigned` |
| Assignee | `assignee_ha_user_id` | Optional; references an existing Home Assistant user |
| Single due date | `due_date` | Optional; mutually exclusive with a due window |
| Due window | `start_due_date`, `end_due_date` | Optional inclusive date range; both dates must be valid and start must not follow end |
| Recurrence | `recurrence_rule` | Optional JSON rule with positive `interval_days` and a mode (`fixed_interval` or `after_completion`); absent mode means fixed interval |

#### Assignment scope

- `individual`: assigned to the one user identified by `assignee_ha_user_id`.
- `shared`: assigned to both current household members; `assignee_ha_user_id` is null.
- `unassigned`: assigned to no one; `assignee_ha_user_id` is null.

The migration maps existing tasks with an assignee ID to `individual` and tasks without one to `unassigned`. This keeps existing tasks' meaning unchanged while distinguishing shared tasks from unassigned tasks.

Both household members may create, retrieve, update, delete, complete, and inspect history for all household tasks. Assignment is descriptive and does not impose ownership-based permissions.

### Task Occurrence (`occurrences`)

A task instance on a particular date, persisted when completed or otherwise recorded. Some due occurrences are computed from the task's date/interval/recurrence rather than already stored as rows. There is one occurrence state per `(task_id, due_date)`; a shared task therefore has one global completion state.

| Field | Existing representation | Use in assistant actions |
|---|---|---|
| Identifier | `id` | May be absent for an open computed occurrence |
| Task | `task_id` | Identifies the task |
| Date | `due_date` | Identifies the occurrence date |
| Completion time | `completed_at` | `null` means open; a timestamp means complete |

The completion action must verify that the task exists and is applicable on the requested date before recording completion. A computed but valid occurrence may be persisted on completion; an unrelated date must not create an occurrence.

### Recurrence modes

The recurrence rule remains in the existing JSON column and has a positive `interval_days` plus a `mode`:

- `fixed_interval`: due dates are calculated from the task's start date independent of completion. Existing rules without a `mode` retain this behavior.
- `after_completion`: the first occurrence is due on `start_due_date`. No later occurrence becomes due until the current occurrence is completed; the next due date is the completion date in the household timezone plus `interval_days`. This changes the due schedule for the same task row; it does not create a new task row.

Changing a recurrence rule or start date changes future computed occurrences. Existing completed occurrence rows are retained and are not rewritten.

## Assistant Action Concepts

### List Household Members

Reads the existing users table and returns a list of objects containing only a `username` field. The response omits task-system IDs, raw Home Assistant user IDs, and other internal user data. This lets the assistant ground an assignment in current household records.

### Create Task

Accepts task fields from the user, resolves an optional exact `assignee_username` to its stored `ha_user_id` only when exactly one current user matches, validates assignment scope and date/recurrence combinations, and persists one task. The `assignment_scope` is `individual`, `shared`, or `unassigned`; shared tasks apply to both current household members. The result includes a stable `task_id`, assignment scope, and readable assignee username(s).

### Retrieve Due Tasks

Accepts a local date (default: today), calls the existing due-date logic, and returns only uncompleted occurrences with stable task IDs, readable assignees, and schedule details. Completed occurrences remain persisted for completion history but are omitted from due-task results. Empty results use an empty occurrence list.

### Complete Task Occurrence

Accepts a `task_id` and `due_date`, verifies that this occurrence is valid for the task, and returns the persisted completion timestamp. Repeating the operation must not create another occurrence.

### Update Task

Accepts a `task_id` and an allowlisted set of optional task fields. Omitted fields remain unchanged; explicit `null` clears a supported optional field. Assignment changes use `assignment_scope`; setting it to `individual` also requires one exact username, while `shared` and `unassigned` clear the individual assignee. The operation must reject an empty update, unknown fields, invalid values, and conflicting or incomplete schedule fields without changing the task. Changing the recurrence rule or start date recalculates future computed occurrences; completed occurrence rows remain unchanged. Clearing recurrence converts the next pending scheduled occurrence to a one-time task `due_date`, and clears the recurrence rule and start date.

### Delete Task

Accepts a `task_id` only after the assistant has identified the task and received explicit user confirmation. Deleting a task also deletes its related occurrence records through the existing foreign-key cascade, including completion history. An unconfirmed, unknown, or ambiguous request must not delete anything.

### Task Completion History

Accepts a `task_id` and bounded `limit`/`offset` values. It returns only completed occurrences for that task, ordered by due date with total count and pagination metadata. This is completion history, not an audit log of task edits or deletions.

### Search Tasks

Accepts a required title-text query, an optional case-insensitive username filter, and an optional reference date (default: household-local today). Matching is case-insensitive substring matching on task titles, not fuzzy matching. Return no more than ten matching tasks. Order tasks with an uncompleted relevant occurrence first, then by the closest scheduled due date to the reference date; place tasks with no scheduled date after dated tasks within the same completion group, with `task_id` as a stable tiebreaker. Set `truncated` when additional matches exist. No matches return an empty list. Shared assignments match either member's username and return both readable usernames.

## Data Flow

```text
Gemini via Assist / existing Telegram route
  -> one of eight exposed Home Assistant script tools
  -> list members when current usernames are not already known
  -> named Pyscript service
  -> assistant-boundary validation/mapping
  -> canonical todo_system task operation
  -> existing SQLite records
  -> structured service response
  -> script result returned to assistant
```

The generic dispatcher is not part of this assistant-facing data flow.
