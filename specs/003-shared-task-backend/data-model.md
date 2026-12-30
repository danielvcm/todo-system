# Data Model: Shared Task Backend

This feature reuses the existing SQLite tables. The model below describes
domain meaning and derived behavior; it does not propose a database migration.

## Runtime boundary

- `todo_system` owns reusable domain validation, assignment/schedule rules,
  recurrence, persistence, and domain errors.
- The deployed `ha/pyscript/todo_services.py` file is the sole Pyscript
  service entrypoint. It retains the panel dispatcher and directly registers
  the eight existing named assistant services plus `todo_skip_occurrence`.
- Service functions in that file resolve trusted Home Assistant identity and
  the canonical database path, then translate inputs/results for their
  specific interface. Assistant confirmation and response formatting remain
  specific to the corresponding assistant service functions.
- The source `ha/pyscripts/` package and deployed
  `/config/pyscript/modules/pyscripts/` bundle are not runtime dependencies.
  Remove their remaining test/deploy callers and stale deployed copies only
  after compatibility and rollback checks.

## Household Member

| Field | Storage | Meaning |
|---|---|---|
| `id` | `users.id` | Internal task-system identity |
| `ha_user_id` | `users.ha_user_id` | Internal Home Assistant identity, used only for authentication, assignment, and attribution |
| `username` | `users.username` | Readable current member name for selection and result projection |

**Rules**

- A member is authorized only when the HA identity injected by the service
  context resolves to a current synchronized member.
- Request parameters containing an HA ID or task-system ID do not establish
  caller identity.
- User-facing panel/assistant task and history results expose readable names,
  never raw HA user IDs.

## Task

| Field | Storage | Meaning |
|---|---|---|
| `id` | `tasks.id` | Stable task identifier |
| `title`, `description` | `tasks.title`, `tasks.description` | Readable task details |
| `assignment_scope` | `tasks.assignment_scope` | `individual`, `shared`, or `unassigned` |
| `assignee_ha_user_id` | `tasks.assignee_ha_user_id` | Internal member identity; populated only for individual tasks |
| `due_date` | `tasks.due_date` | Single-date schedule |
| `start_due_date`, `end_due_date` | `tasks.start_due_date`, `tasks.end_due_date` | Inclusive due interval when both are set |
| `recurrence_rule` | `tasks.recurrence_rule` | Canonical JSON rule or compatible legacy `interval_days` rule |
| `meta` | `tasks.meta` | Existing optional task metadata |

**Validation and assignment rules**

- A task has at most one schedule form: none, one `due_date`, a complete
  inclusive start/end interval, or a recurrence with a start date.
- Individual scope requires one current member. Shared scope assigns the task
  to the household as a whole and applies to every current member, despite
  having no single `assignee_ha_user_id`; unassigned scope has no member
  assignment. The explicit scope value distinguishes shared from unassigned.
- Assistant task results list every current member's readable name in
  `assignee_usernames` for shared scope, one name for individual scope, and
  no names for unassigned scope.
- A shared task appears once in each current member's personal due list, and
  completion by any member closes the same household occurrence for everyone.
- Assignment controls personal due-list visibility, not household management
  permissions.
- Existing rows retain their migrated individual/unassigned meanings.

## Recurrence Rule

Rules remain JSON stored in the existing recurrence column.

- Supported patterns: daily, ISO-weekday weekly, monthly by day,
  monthly by weekday/ordinal, and custom N-day/week/month intervals.
- `until`, when present, is an inclusive final scheduled date.
- `until` stops generation of new occurrences after the cutoff; it does not
  expire an unresolved final occurrence. That occurrence remains overdue and
  actionable after the cutoff, but resolving it produces no occurrence beyond
  `until`.
- Missing monthly calendar days and weekday ordinals are clamped for both
  `fixed_interval` and `after_completion`: out-of-range `bymonthday` clamps
  to the last/first day of the month (e.g., Jan 31 -> Feb 28/29 -> Mar 31),
  and out-of-range `bysetpos` clamps to the last/first matching weekday in
  that month.
- Existing `interval_days` records remain compatible.
- `after_completion` applies to all supported recurrence patterns:
  `daily`/`interval_days`, `weekly` (any `byweekday`), and `monthly`
  (`bymonthday` or `byweekday`+`bysetpos`). It uses the Home Assistant-local
  date of completion or skip as its anchor. Daily intervals advance from that
  date by the configured number of days. Weekly and monthly rules map the
  action date to the period window `[earliest, latest]` with the smallest
  day-distance to its span, anchor on that period, and advance by the
  configured number of weeks or months; equal-distance ties choose the
  following window.
- Weekend-window after-completion rules include an every-two-weekends
  schedule. If the prior window was the 5th/6th, an action on Thursday the
  10th anchors to the following weekend and produces the 26th; an action on
  Monday the 7th anchors to the preceding weekend and produces the 19th.

## Occurrence

| Field | Storage | Meaning |
|---|---|---|
| `id` | `occurrences.id` | Stable persisted occurrence identifier |
| `task_id` | `occurrences.task_id` | Parent task |
| `due_date` | `occurrences.due_date` | Scheduled occurrence/window anchor date |
| `completed_at` | `occurrences.completed_at` | Completion timestamp, nullable while open |
| `completed_by_ha_user_id` | `occurrences.completed_by_ha_user_id` | Internal authenticated completer; null for legacy records |
| `data` | `occurrences.data` | Existing JSON metadata; additive `state: "skipped"`, `skipped_at`, and internal `skipped_by_ha_user_id` keys record skip state without adding columns |

**Derived recurrence window**

- Matching scheduled dates in one recurrence period form one occurrence
  window. Its inclusive start and end are the earliest and latest matching
  dates for that period.
- A period with one matching date is a one-day window; a period with no
  matching date produces no occurrence.
- Every date within the derived inclusive window makes the same incomplete
  occurrence eligible. Completing on one eligible date closes the entire
  window. If not completed, the occurrence remains open and overdue after the
  window ends; it does not expire or get replaced by a later scheduled date.
- A task has at most one unresolved recurrence occurrence. Later matching
  dates do not accumulate as concurrent occurrences while it remains open.
- Explicitly skipping an unresolved recurring occurrence records skipped
  state and the authenticated actor in the existing `occurrences.data` JSON
  metadata, preserving any unrelated metadata. The occurrence no longer
  appears as due. A fixed recurrence
  resumes at the first scheduled window strictly after the local action date,
  skipping schedule backlog. An after-completion recurrence uses the local
  skip date as its completion date.
- For one-time due intervals, completion on any date closes the full
  inclusive interval.
- Repeated/concurrent completion preserves the first timestamp and actor and
  reports an already-completed outcome.
- History projects `completed_by_ha_user_id` to a readable member name when
  available; legacy actor-less records project as unknown/null.

## Relationships and state transitions

- One household member may be assigned to many individual tasks.
- A task may have many persisted occurrence records, including completion and
  skip records, with at most one record per task and scheduled date under the
  existing uniqueness constraint.
- A recurring occurrence moves from **open/eligible** (and may become
  **overdue** after its window) to **completed** or **skipped**. Window end
  alone never changes its state. Completion or skip resolves the one open
  occurrence and permits the next schedule occurrence to become eligible.
- Household due retrieval returns an individual task only to its assignee, a
  shared task once to every current member, and no unassigned tasks.
  Household-management search/list/history remain independent of assignment
  visibility.

## Persistence and migration

No schema change is planned. Reuse existing migrations for assignment scope
and completion actor, and the existing occurrence `data` JSON field for skip
metadata. Do not move, recreate, inspect, or migrate the configured production
database as part of this feature.
