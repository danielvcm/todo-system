# Data Model: Shared Task Backend

This feature reuses the existing SQLite tables. The model below describes
domain meaning and derived behavior; it does not propose a database migration.

## Runtime boundary

- `todo_system` owns reusable domain validation, assignment/schedule rules,
  recurrence, persistence, and domain errors.
- The deployed `ha/pyscript/todo_services.py` file is the sole Pyscript
  service entrypoint. It retains the panel dispatcher and directly registers
  the eight named assistant services.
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
- Missing calendar days and weekday ordinals are skipped rather than clamped.
- Existing `interval_days` records remain fixed-interval compatible.
- `after_completion` applies only to supported custom intervals and uses the
  household-local date of completion for a completed occurrence. For an
  expired incomplete occurrence, the next window anchor advances from the
  missed scheduled window start by the configured interval.

## Occurrence

| Field | Storage | Meaning |
|---|---|---|
| `id` | `occurrences.id` | Stable persisted occurrence identifier |
| `task_id` | `occurrences.task_id` | Parent task |
| `due_date` | `occurrences.due_date` | Scheduled occurrence/window anchor date |
| `completed_at` | `occurrences.completed_at` | Completion timestamp, nullable while open |
| `completed_by_ha_user_id` | `occurrences.completed_by_ha_user_id` | Internal authenticated completer; null for legacy records |

**Derived recurrence window**

- Matching scheduled dates in one recurrence period form one occurrence
  window. Its inclusive start and end are the earliest and latest matching
  dates for that period.
- A period with one matching date is a one-day window; a period with no
  matching date produces no occurrence.
- Every date within the derived inclusive window makes the same incomplete
  occurrence eligible. Completing on one eligible date closes the entire
  window. If not completed, the window expires at its end and a subsequent
  scheduled period becomes eligible independently.
- For one-time due intervals, completion on any date closes the full
  inclusive interval.
- Repeated/concurrent completion preserves the first timestamp and actor and
  reports an already-completed outcome.
- History projects `completed_by_ha_user_id` to a readable member name when
  available; legacy actor-less records project as unknown/null.

## Relationships and state transitions

- One household member may be assigned to many individual tasks.
- A task may have many persisted completion records, with at most one record
  per task and scheduled date under the existing uniqueness constraint.
- An occurrence moves from **open/eligible** to **completed** or, for
  recurrence, **expired**. Expiration is derived from the recurrence period
  and does not require a write or deletion. The next recurrence period can
  become eligible without completing the expired period.
- Household due retrieval returns an individual task only to its assignee, a
  shared task once to every current member, and no unassigned tasks.
  Household-management search/list/history remain independent of assignment
  visibility.

## Persistence and migration

No schema change is planned. Reuse existing migrations for assignment scope
and completion actor. Do not move, recreate, inspect, or migrate the configured
production database as part of this feature.
