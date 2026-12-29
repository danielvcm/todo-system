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

Home Assistant authentication is the identity source. The service maps
`context.user_id` to `ha_user_id`; a user-provided request field is never
trusted as caller identity. The HA ID remains internal and is not included in
frontend task or history projections. Historical display names can be read
from synchronized member metadata.

### tasks

- `id` INTEGER PRIMARY KEY AUTOINCREMENT
- `title` TEXT NOT NULL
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
- `due_date` TEXT NOT NULL -- scheduled date, or actual completion date for
  an interval occurrence
- `completed_at` TEXT NULL
- `completed_by_ha_user_id` TEXT NULL -- internal HA user ID for new completions
- `data` TEXT NULL

Constraint: `UNIQUE(task_id, due_date)` prevents duplicate persisted
task/date rows. Historical completed rows keep a null completer because the
identity cannot be reconstructed. New completions store the authenticated HA
user ID. History projects this to the member's readable name.

An interval occurrence is one actionable item across its entire inclusive
window. When completed on an eligible date, its persisted completion makes
the task ineligible for every other date in that interval. Completion checks
and writes must be serialized so concurrent requests cannot create a second
completion on another date or overwrite the original actor.

An occurrence is eligible only when its date matches a one-time due date,
falls within an inclusive interval, or is produced by the recurrence rule.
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
`fixed_interval`. Completion-relative mode is for custom N-day, N-week, and
N-month intervals, not calendar selectors. Missing month dates and weekday
ordinals are skipped rather than clamped. `until` is inclusive. Explicit
excluded dates are outside the MVP.

The current backend parser validates canonical rules, but its expansion path
still handles legacy `interval_days` only. Do not treat canonical rules as
operational until the recovered backend expansion and completion tests pass.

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
  `TODO_DB_PATH` when configured for isolated tests.
- Store due and completion dates as household-local `YYYY-MM-DD`.
- Preserve WAL journaling, configured SQLite pragmas, and short transactions.
- Restrict production database file access and use encrypted storage.
- Do not use the assistant-action package's database path or defaults for this
  feature's recovered backend.
