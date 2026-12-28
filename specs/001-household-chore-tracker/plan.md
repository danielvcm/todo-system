# Implementation Plan: Household Chore Tracker

**Branch**: `001-household-chore-tracker` | **Date**: 2026-12-28 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/001-household-chore-tracker/spec.md`

## Summary

Deliver the household chore flows in the existing Home Assistant panel using
the recovered task service and backend package. The frontend calls
`pyscript.handle_request` with `{ action, params }` and consumes the action
result directly; `create_task` fields are nested under `params.task`. Keep the
service entry point at `ha/pyscript/todo_services.py` and the backend package
at `ha/horacio_tailored_components/todo_system_backend/todo_system/`.

The recovered backend currently expands only fixed-date tasks and recurrence
rules containing `interval_days`. This does **not** meet the specification's
daily, weekday, monthly, and custom recurrence requirements. Extend recurrence
calculation and its tests using the existing JSON `recurrence_rule` storage
field; do not present unsupported rules as already working.

## Technical Context

**Language/Version**: TypeScript with React 18 for the panel; Python using the
Home Assistant runtime for the Pyscript service and backend. Match the
repository's configured TypeScript and Python tooling.

**Primary Dependencies**: Home Assistant with Pyscript; React, React Router,
Vite, Vitest, and Testing Library; Python standard library `sqlite3` and
`pytest`; Playwright for local browser tests.

**Application Layout**:

- Pyscript service entry point: `ha/pyscript/todo_services.py`, deployed to
  `${HA_CONFIG_DIR}/pyscript/`.
- Backend modules: `ha/horacio_tailored_components/todo_system_backend/todo_system/`,
  deployed to
  `${HA_CONFIG_DIR}/horacio_tailored_components/todo_system_backend/todo_system/`.
- React panel source: `frontend/src/`; built static assets are served from
  Home Assistant's `/local/todo-system/` path.
- Backend unit tests: `tests/unit/`; frontend unit tests:
  `frontend/src/**/*.test.tsx`; browser tests: `tests/e2e/`.

**Service Boundary**: Call Home Assistant's `window.hass.callService` with
domain `pyscript`, service `handle_request`, and data `{ action, params }`.
Consume the returned action result directly. Do not use
`todo_system.request`, request IDs, response envelopes, or `todo_response`
events. A create request has the shape
`{ action: "create_task", params: { task: { ... } } }`. Rejected service calls
remain errors and must not become successful empty results.

**Storage**: `todo_system.config.DB_PATH`, including its supported override,
is authoritative. Do not move, replace, recreate, or migrate the configured
database as part of this feature or its deployment. Backend tests must create
and use a separate temporary database, run the recovered package's migration
setup only against that temporary file, and pass its path explicitly to
storage operations. Recurrence expansion uses the existing JSON-text
`recurrence_rule` field; no production schema change is planned.

**Recurrence**: Keep the spec's JSON rule format as the frontend/backend
contract and reuse the existing `fixed_interval` and `after_completion` mode
names and semantics documented for assistant actions in
`specs/002-assistant-task-actions/data-model.md`. This means the recurrence
mode is separate from the recurrence frequency:

- Recurrence is one schedule form, mutually exclusive with `due_date` and the
  `start_due_date`/`end_due_date` due interval. A recurring task uses
  `start_due_date` as its anchor and optional inclusive `recurrence_rule.until`
  as its end.
- `fixed_interval` calculates dates from `start_due_date`, independent of
  completion. An omitted mode defaults to `fixed_interval` for compatibility.
- `after_completion` starts with an occurrence on `start_due_date`; after
  completion, the next occurrence is calculated from the latest completion
  date in the household timezone. Support it for custom N-day, N-week, and
  N-month intervals. It is not used with weekday or monthly calendar selectors.
- A custom N-week interval advances by N calendar weeks from its anchor. A
  custom N-month interval preserves its anchor day and advances by N calendar
  months; if that day is absent, skip that interval occurrence without
  clamping the date or shifting the anchor.
- Weekly calendar patterns use Monday-based weeks and ISO weekdays
  (Monday = 1 through Sunday = 7). Monthly-by-day and
  monthly-by-weekday-of-month patterns with a requested day/ordinal absent
  from a month skip that month; do not clamp to its last day/weekday.
- `until` is an inclusive last eligible date. A task/date pair produces no
  more than one visible occurrence, even if schedules overlap.
- Explicit excluded dates (`exdates`) are deferred beyond the MVP; do not
  design a payload or UI for them in this feature.
- The frontend/service contract carries `recurrence_rule` as a JSON object.
  Serialize it to JSON text for the existing SQLite `TEXT` column and return
  the documented object shape to callers. Keep legacy `interval_days` rows
  readable as fixed intervals.

The recovered `todo_system` package currently supports only `interval_days`
and does not implement these two modes; those modes currently exist in the
separate assistant-action recurrence utility. Implement the required behavior
in the deployed task backend without changing assistant-action behavior or
claiming unsupported rules already work. Preserve legacy recurrence rules
without a mode as fixed intervals where compatible. Tests must cover each
supported frequency/mode combination, short-month and missing-ordinal skips,
inclusive `until`, completion-relative scheduling, and deduplication.

**Testing**:

- Frontend tests mock the actual `window.hass.callService` boundary and assert
  the service domain, service name, request shape, direct result, and rejected
  call behavior.
- Backend tests import the recovered `todo_system` package (not the separate
  `ha.pyscripts` package) and use a temporary SQLite database for every
  database-dependent case.
- Local Playwright journeys run against Vite with a browser-side Home
  Assistant service mock; they do not require a live Home Assistant instance.
- A deployed Home Assistant smoke test using a dedicated test user is optional
  and must use clearly marked test tasks with cleanup.

**Target Platform**: Home Assistant-hosted static panel and Pyscript services;
local development and automated tests must run without Home Assistant.

**Performance Goals**: Small household (1–6 members); keep database operations
short and panel interactions responsive, consistent with the existing
specification.

**Constraints**: No additional server. Use household-local ISO dates for due
dates and interval boundaries. Preserve the active Home Assistant theme,
including dark mode. Production storage must meet the spec's encryption-at-rest
requirement; tests must never inspect or alter the configured production
database.

**References**: [research.md](./research.md),
[data-model.md](./data-model.md), [contracts/services.md](./contracts/services.md),
[tasks.md](./tasks.md), and [quickstart.md](./quickstart.md).

## Constitution Check

- **Security & privacy**: Keep Home Assistant authentication context and
  validate user input; do not expose credentials or use production data in
  tests. Production database encryption remains a deployment requirement.
- **Simplicity & maintainability**: Reuse the recovered service and backend
  layout; keep the frontend on the existing service boundary and add recurrence
  behavior to the existing backend utility.
- **Test-first & automated QA**: Add focused failing regressions before fixes;
  cover the frontend service boundary, backend package behavior, and critical
  local browser journeys.
- **Compatibility**: Preserve the existing database path, task service
  contract, package deployment path, and existing `interval_days` behavior
  where compatible.

**Gate**: Pass for the planned architecture. No production database operation
or live-HA requirement is part of local implementation or validation.

## Project Structure

```text
frontend/
├── src/
│   ├── components/
│   ├── pages/
│   ├── services/haConnector.ts
│   └── styles/
└── ...

ha/
├── pyscript/todo_services.py
└── horacio_tailored_components/todo_system_backend/todo_system/
    ├── config.py
    ├── recurrence.py
    ├── tasks_utils.py
    └── todo_db.py

tests/
├── e2e/
├── integration/
└── unit/

specs/001-household-chore-tracker/
├── contracts/services.md
├── data-model.md
├── plan.md
├── quickstart.md
├── research.md
└── tasks.md
```

**Structure Decision**: Retain the repository's existing split between the
React panel, thin Pyscript entry point, recovered backend package, and local
test suites. Do not relocate the package or service entry point.

## Frontend Screen and Flow Coverage

The current frontend has `/` (Due Today) and `/create` (Create Task). The
following coverage maps the spec's user-facing requirements to those screens
and to the additional screens needed for history and filtering:

- **Due Today (`/`)**: Show occurrences for the selected household-local date,
  including assignee and recurrence details. Provide assignee and recurrence
  filters, and a completion action for each eligible occurrence. Use
  `list_due` and `complete_occurrence`; refresh the selected date after
  completion.
- **Create Task (`/create`)**: Capture title, description, optional assignee,
  exactly one of a single due date, inclusive due interval, or recurrence
  schedule (recurrences use a start date and optional `until`). Also allow an
  unscheduled task if no schedule is supplied. Populate assignees from
  synchronized Home Assistant users. Cover all recurrence types and the modes
  defined above. Submit through `create_task`; Back and Cancel return to Due
  Today without a service call.
- **Task List (`/tasks`)**: Provide a way to find tasks across dates and filter
  by assignee, applicable scheduled date, and recurrence status. Selecting a
  task opens its details and history. The deployed service currently has no
  all-task listing action, so add an additive `list_tasks` action to
  `pyscript.handle_request`; it must use the same `{ action, params }` request
  and direct-result response contract. Define its filters and pagination in
  `contracts/services.md` before implementation.
- **Task Details and History (`/tasks/:taskId`)**: Show task details, assignee,
  schedule, and paginated completion history; allow filtering history by
  completion date and completing an eligible occurrence. Use
  `get_task_history` and `complete_occurrence`; extend the history action with
  inclusive completion-date bounds if needed, documenting the additive
  parameters in `contracts/services.md`.
- **Household identity and assignment**: Do not add a separate app login
  screen. Use the authenticated Home Assistant user session and synchronized
  household members. Any household member may view and complete household
  tasks and assign tasks to any current member. The task service must enforce
  membership and assignment boundaries; UI filtering alone is not
  authorization. Do not invent administrator roles.
- **Theme and navigation**: Keep Home Assistant theme behavior consistent
  across all routes, and provide navigation among Due Today, task list, and
  task creation. A separate calendar screen is not required by the spec.

The list and history service additions are planned, not capabilities of the
recovered service today. They must remain under the existing `pyscript`
domain and `handle_request` action dispatcher, with no request IDs, event
responses, or production database migration.

## Execution and Validation

1. Audit actual backend behavior before assuming a service or operation meets
   the spec. Tests must import the recovered `todo_system` package, use a
   temporary database, and pass its path explicitly. Exercise service
   operations, validation, returned shapes, persisted rows, and error cases;
   do not treat tests of the separate `ha.pyscripts` package as proof of the
   deployed backend behavior.
2. Correct the frontend connector and Due Today date/result handling; preserve
   explicit loading, empty, and error states.
3. Implement and test the required recurrence forms in the recovered backend,
   alongside explicit due dates, inclusive intervals, deduplication, and
   completion persistence where covered by the feature.
4. Add the task-list and task-detail/history routes and their additive service
   contract; verify assignee/date/recurrence filters and history pagination
   using temporary-database backend tests.
5. Correct task creation request shape and return/cancel navigation; verify
   create/list behavior through the local mock and isolated backend database.
6. Add occurrence completion and household membership/assignment enforcement;
   verify permission failures as errors and valid completion in task history.
   Check non-recurring, interval, and recurring tasks, and ensure a completion
   date that is not an eligible occurrence is rejected.
7. Apply Home Assistant theme tokens and verify light/dark behavior on every
   route.
8. Run targeted frontend unit tests and build, targeted backend tests against
   temporary databases, and local Playwright journeys through Due Today,
   creation, filtering, task details, history, and completion. Run the live-HA
   smoke test only when a test instance and dedicated test user are available.

**Task alignment note**: `tasks.md` is intentionally not changed by this
planning update. Its current scope emphasizes Due Today, task creation and
navigation, and theme regressions; it does not yet include all routes and
service additions listed above. Before implementation is treated as complete
against the full specification, reconcile tasks for task listing/details,
occurrence completion, assignment and household permissions, task history and
filtering, and the complete recurrence requirements. In particular, keep the
optional live-HA smoke test separate from required local validation.

**Backend verification and documentation gate**: For each backend operation
used by the UI, verify its real behavior against the recovered package before
describing it as supported. Cover task creation/update/deletion, due-list
selection, completion, history, user lookup/listing, recurrence, assignment,
and invalid inputs. Use isolated temporary databases and verify both result
values and stored state. Compare observed behavior with `contracts/services.md`,
`data-model.md`, and `quickstart.md`; update those documents when findings
change the documented contract or reveal a missing capability. In particular,
verify that completion accepts eligible one-time tasks as well as intervals
and recurrences, and rejects dates on which the task is not due. Do not run
these checks against or migrate the configured database.

## Complexity Tracking

No additional projects, services, or database migrations are planned.
