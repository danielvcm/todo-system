# Data Model

## Overview

The deployed task service stores household members, task definitions, and
completed occurrences in SQLite. `todo_system.config.DB_PATH` (including its
supported override) is authoritative. Never relocate, recreate, or migrate the
configured production database during tests or deployment.

The updated feature requires one additive migration to distinguish individual,
shared, and unassigned tasks and to record who completed an occurrence. Tests
must initialize a separate temporary database and pass its path explicitly.

## Tables

### users

- `id` INTEGER PRIMARY KEY AUTOINCREMENT
- `ha_user_id` TEXT NOT NULL UNIQUE
- `username` TEXT
- `data` TEXT -- JSON metadata, including the current readable HA display name

Projection precedence for user-facing `username`, `assignee_username`, and
`completed_by_username`: prefer `users.username` when non-empty; otherwise
fall back to the display name stored in `users.data`. Never fall back to
`ha_user_id`.

Home Assistant authentication is the identity source. The service maps
`context.user_id` to `ha_user_id`; a user-provided request field is never
trusted as caller identity. The HA ID remains internal and is not included in
frontend task or history projections. Historical display names can be read
from synchronized member metadata.

### tasks

- `id` INTEGER PRIMARY KEY AUTOINCREMENT
- `title` TEXT NOT NULL -- must be non-empty after trimming; no strict max length for MVP
- `description` TEXT NULL
- `assignee_ha_user_id` TEXT NULL -- internal ID, only for individual tasks
- `assignment_scope` TEXT NOT NULL -- `individual`, `shared`, `unassigned`
- `due_date` TEXT NULL -- one-time due date
- `start_due_date` TEXT NULL -- inclusive interval or recurrence anchor
- `end_due_date` TEXT NULL -- inclusive due interval end
- `recurrence_rule` TEXT NULL -- canonical JSON text or a supported legacy rule
- `meta` TEXT NULL

The migration backfills existing tasks with an assignee as `individual` and
tasks without an assignee as `unassigned`. It must not infer shared work from
a null assignee. New individual tasks require a current household member;
shared and unassigned tasks must have no individual assignee.

Task lists expose `assignment_scope` and readable assignee names, not
`assignee_ha_user_id`. Any household member can manage any task; assignment
scope filters only the personal Due Today view.

A task has at most one schedule form: one `due_date`, the pair
`start_due_date`/`end_due_date`, `start_due_date` with `recurrence_rule`, or no
schedule. For recurrence, `start_due_date` is the anchor and optional
`recurrence_rule.until` is the inclusive final eligible date.

### occurrences

- `id` INTEGER PRIMARY KEY AUTOINCREMENT
- `task_id` INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE
- `due_date` TEXT NOT NULL -- scheduled date (or original `tasks.due_date` / `tasks.end_due_date` for overdue one-time/interval completions, or `window_start` for recurring completions)
- `completed_at` TEXT NULL
- `completed_by_ha_user_id` TEXT NULL -- internal HA user ID for new completions
- `data` TEXT NULL -- JSON metadata; Feature 003 stores additive `state: "skipped"`, `skipped_at`, and internal `skipped_by_ha_user_id` keys for skipped recurring occurrences without adding columns

Constraint: `UNIQUE(task_id, due_date)` prevents duplicate persisted
task/date rows. Historical completed rows keep a null completer because the
identity cannot be reconstructed. New completions store the authenticated HA
user ID. History projects this to the member's readable name.

An interval occurrence is one actionable item across its entire inclusive
window. When completed on an eligible date, its persisted completion makes
the task ineligible for every other date in that interval. Completion checks
and writes must be serialized so concurrent requests cannot create a second
completion on another date or overwrite the original actor.

An occurrence is eligible when its date matches a one-time due date (or is an
uncompleted overdue one-time task, recording `occurrences.due_date` as the
original `tasks.due_date`), falls within an inclusive due interval (or is an
uncompleted overdue due interval, recording `occurrences.due_date` as the
original `tasks.end_due_date`), or is produced by the recurrence rule
(recording `occurrences.due_date` as the original scheduled `window_start`).
In all cases, `occurrences.completed_at` records the actual completion
timestamp.
Recurring tasks remain the same task row. Repeated completion of an already
completed occurrence returns an already-completed error and preserves the
first completion time and member.

### meta

- `key` TEXT PRIMARY KEY
- `value` TEXT

The existing migration runner records the current schema version. Add the
assignment/completer migration as a new version; never rewrite or recreate the
configured database.

## Recurrence representation

The `recurrence_rule` column stores JSON text. Legacy rules such as
`{"interval_days": 7}` remain readable as fixed intervals. New rules use the
canonical object defined in `spec.md`, for example:

```json
{
  "freq": "weekly",
  "interval": 1,
  "byweekday": [1],
  "mode": "fixed_interval",
  "until": "2026-12-31"
}
```

Supported `freq` values are `daily`, `weekly`, and `monthly`; `interval` is a
positive integer. Weekly patterns use ISO weekdays. Monthly day patterns use
`bymonthday`; monthly weekday-of-month patterns use `byweekday` and
`bysetpos`. `mode` is `fixed_interval` or `after_completion`; omission means
`fixed_interval`. Completion-relative mode applies to **all** canonical
patterns (`daily`/`interval_days`, `weekly` with any `byweekday`, and
`monthly` with `bymonthday` or `byweekday`+`bysetpos`), mapping the local
completion or skip date to the nearest period window `[earliest, latest]` (ties
select the following window) before advancing by the configured whole-period
interval. Missing month dates and weekday ordinals are **clamped** to the
last/first valid day or matching weekday in the target month rather than
skipped, for both `fixed_interval` and `after_completion`. `until` is
inclusive; an unresolved final occurrence remains actionable after the cutoff,
and resolving it produces no later occurrence. Explicit excluded dates are
outside the MVP.

Matching scheduled dates in a recurrence period form one inclusive occurrence
window `[earliest, latest]`. Incomplete recurring occurrences remain open and
overdue until completed or explicitly skipped (at most one unresolved
occurrence per task). Feature 003 implemented canonical recurrence expansion,
window grouping, clamping, overdue retention, and explicit skip in the
canonical `todo_system` backend.

## Migration strategy

1. Add `tasks.assignment_scope` with a safe default for existing databases.
2. Backfill `individual` where `assignee_ha_user_id` is non-null and
   `unassigned` otherwise; remove any temporary default if the SQLite migration
   strategy permits.
3. Add nullable `occurrences.completed_by_ha_user_id`.
4. Preserve all existing task and completion rows, database path, recurrence
   text, and configured SQLite pragmas.
5. Test migration and backfill against temporary database fixtures only.

## Database and date handling

- Resolve the active path from `todo_system.config.DB_PATH`, including
  `TODO_DB_PATH` when configured for isolated tests. The confirmed live Home
  Assistant production SQLite path is
  `/config/horacio_tailored_components/todo_system_backend/data/todo.sqlite`.
- Store due and completion dates as household-local `YYYY-MM-DD`, resolved
  from Home Assistant's configured `time_zone` (falling back to UTC only when
  unset) to avoid DST shift drift on date boundaries.
- Preserve WAL journaling, configured SQLite pragmas, and short transactions.
- Restrict production database file access and use encrypted storage.
- Do not use the assistant-action package's database path or defaults for this
  feature's recovered backend.
