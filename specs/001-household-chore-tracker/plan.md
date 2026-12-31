# Implementation Plan: Household Chore Tracker

**Branch**: `001-household-chore-tracker` | **Date**: 2026-12-29 | **Spec**: [spec.md](./spec.md)

**Input**: Updated feature specification at `specs/001-household-chore-tracker/spec.md`

## Summary

Complete the household chore tracker in the existing Home Assistant panel and
Pyscript-backed SQLite service. The updated specification makes Due Today a
personal summary, adds explicit individual/shared/unassigned assignment scope,
requires Home Assistant account identity (not app-managed logins), and records
the completing member. Use the caller's Home Assistant service context for
membership checks; assignment controls Due Today presentation, not household
management permissions.

The existing service boundary remains `pyscript.handle_request` with
`{ action, params }` and a direct result. Keep the Pyscript entry point at
`ha/pyscript/todo_services.py`, the backend at
`ha/horacio_tailored_components/todo_system_backend/todo_system/`, and the
React panel under `frontend/src/`. The `todo_system` package is the sole
authority for task rules and storage for both the panel and assistant actions;
their adapters translate Home Assistant requests and responses without
maintaining separate task behavior. Preserve the configured database path.
The additive migrations for assignment scope and completion actor already
exist. Code consolidation alone does not require another database migration.

## Implementation Already Completed

The existing plan/task history (T001-T017) and implemented
[Feature 003](../003-shared-task-backend/spec.md) establish the current
baseline:

- The frontend connector calls `pyscript.handle_request`, requests a service
  response, consumes direct results, and surfaces rejected calls. It already
  includes `skip_occurrence` (stale `create_user` types remain to be removed).
- `ha/pyscript/todo_services.py` is the **sole** deployed Pyscript entrypoint,
  hosting both `pyscript.handle_request` (including `skip_occurrence`,
  `search_tasks`, and `get_operational_status`) and the nine direct top-level
  assistant `todo_*` services. Legacy `ha/pyscript/assistant_actions.py`,
  `ha/pyscripts/`, and the split deploy scripts were retired and unified into
  `scripts/deploy_to_ha.sh`.
- Canonical recurrence expansion, period-grouped windows `[earliest, latest]`,
  **clamping** of missing monthly dates/ordinals, generalized
  `after_completion` nearest-window anchoring (ties forward), overdue
  retention (max one unresolved occurrence per task), inclusive `until`, and
  explicit skip (stored in `occurrences.data`) are implemented in
  `todo_system`.
- Schema migrations, caller-context enforcement, assignment scope persistence,
  personal Due Today filtering, interval-wide closure, idempotent completion
  with actor attribution, and `list_users`/scope controls in
  `frontend/src/pages/CreateTask.tsx` and `frontend/src/pages/DueToday.tsx`
  are implemented.
- Operational visibility (structured identity-free logs, trailing-5-minute
  bounded metrics, `get_operational_status`, and deduplicated critical alerts)
  is live in `ha/pyscript/todo_services.py`.

**Remaining Feature 001 work**:

- Extend `list_due` (and `complete_occurrence` if needed for overdue
  one-time/interval dates) so uncompleted overdue one-time tasks
  (`due_date < date`) and uncompleted overdue interval tasks
  (`end_due_date < date`) appear in Due Today alongside overdue recurring
  occurrences, and render a clear overdue indicator in `OccurrenceRow.tsx` /
  `DueList.tsx`.
- Extend `CreateTask.tsx` with full canonical recurrence controls (custom
  `interval`, ISO `byweekday`, `bymonthday`/`bysetpos`, `mode`, inclusive
  `until`), explicit single-date vs interval vs recurrence selection,
  Back/Cancel, duplicate-submit prevention, and navigation/refresh after save.
- Add task list, task detail, and completion history routes in
  `frontend/src/App.tsx` and pages under `frontend/src/pages/` (verifying any
  remaining filter/pagination gaps in `list_tasks` / `get_task_history`).
- Clean up `frontend/src/services/haConnector.ts` types (remove stale
  `create_user`, type `completed_by_username`, `search_tasks`, and
  `get_operational_status`).
- Complete light/dark Home Assistant theme polish and E2E assertions across all
  routes, then run full frontend/backend/Playwright validation including
  Feature 003 regressions.

Preserve existing task rows, checked setup tasks, and all Feature 003
guarantees (including the nine named assistant services, skip lifecycle, and
observability instrumentation).

## Technical Context

**Language/Version**: TypeScript/React 18 frontend; Python in Home Assistant's
Pyscript runtime. Use the repository's configured Node, TypeScript, and Python
tooling.

**Primary Dependencies**: Home Assistant, Pyscript, React, React Router, Vite,
Vitest, Testing Library, pytest, and Playwright.

**Application Layout**:

- Sole Pyscript service entry point: `ha/pyscript/todo_services.py` (panel
  dispatcher plus nine direct top-level `todo_*` assistant services).
- Canonical backend package: `ha/horacio_tailored_components/todo_system_backend/todo_system/`.
- Unified deployment script: `scripts/deploy_to_ha.sh` (`--all`,
  `--backend-only`, `--assistant-only`, `--frontend-only`, `--rollback`).
- Frontend: `frontend/src/`; built assets served by Home Assistant from
  `/local/todo-system/`.
- Automated tests: `tests/unit/`, `tests/integration/`,
  `frontend/src/**/*.test.tsx`, and `tests/e2e/`.

**Service Boundary and Identity**: Keep the `{ action, params }` request and
direct result contract. Pyscript's `@service` callback supplies the Home
Assistant `Context` as the reserved `context` parameter; use its `user_id` to
resolve the authenticated member from the synchronized `users` table. Reject
calls without a valid household identity. Do not accept an identity supplied
inside `params` as proof of the caller. Enforce membership on all household
operations; any member may manage any household task. Filter only `list_due`
by assignment scope and caller: individual tasks for their assignee, shared
tasks for every current member, and no unassigned tasks.

As part of Feature 003, the assistant adapter must use the same authenticated
household identity rules as the panel. Both adapters must delegate task-domain
behavior to `todo_system`; the assistant may retain its own interaction
confirmation and response projection.

**Storage and Migration**: Keep `todo_system.config.DB_PATH` authoritative,
including its supported override. The confirmed live Home Assistant production
SQLite file is
`/config/horacio_tailored_components/todo_system_backend/data/todo.sqlite`.
Migrations for assignment scope and completion actor are already present in
the canonical backend. Preserve their existing data behavior; do not add
another migration solely to consolidate code. Never move, recreate, copy, or
inspect production data during local tests.

- `tasks.assignment_scope` is `individual`, `shared`, or `unassigned`;
  existing rows are backfilled based on the current assignee.
- `occurrences.completed_by_ha_user_id` is nullable for legacy completions;
  new completions store the authenticated member's HA ID.

Keep dates as household-local `YYYY-MM-DD`. Use temporary databases and pass
their paths explicitly to every storage operation in tests.

**Assignment Contract**: The UI selects a current member by readable username
or name. The service resolves that value to the stored HA user ID, and
assistant/user-facing task results expose readable member names, never HA user
IDs. Individual tasks require one current assignee; shared and unassigned
tasks prohibit one. Feature 003 implemented explicit assignment scope and
current-member username controls in `CreateTask.tsx` and `DueToday.tsx`;
remaining UI work covers full recurrence/schedule controls and task
list/detail/history routes. Existing rows retain their individual or
unassigned meaning.

**Recurrence**: Preserve the canonical JSON rule format in `spec.md` and the
existing `recurrence_rule` column. Maintain daily, ISO-weekday weekly,
monthly-by-day and monthly-by-weekday rules, custom N-day/week/month intervals,
fixed and completion-relative modes, inclusive `until`, **clamping** of absent
calendar dates/ordinals, period-grouped windows `[earliest, latest]`, overdue
retention, and explicit skip. Retain legacy `interval_days` rows.
`after_completion` applies to all canonical patterns using nearest-window
anchoring (ties forward).

**Completion Semantics**: A due interval is one actionable occurrence across
its inclusive window. Completion on any eligible date closes that interval
for all remaining dates. Repeated or concurrent completion must fail as
already completed without changing the original actor or timestamp. Persist
the authenticated completer and return their readable name in history.
Feature 003 enforces interval-wide closure, atomic completion writes, and
already-completed errors preserving the original actor and timestamp.
Recurring tasks continue on the same task according to their recurrence mode.

**Testing**:

- Backend unit and integration tests import the recovered backend package and
  use isolated temporary SQLite files.
- Entry-point tests pass explicit Home Assistant contexts and verify missing,
  unknown, and valid member identities.
- Frontend tests mock `window.hass.callService` with the actual domain,
  service, arguments, and direct response.
- Playwright journeys use a browser-side Home Assistant mock; a live HA smoke
  test is optional and uses a dedicated test user and clearly marked tasks.

**Target Platform**: Home Assistant-hosted static panel and Pyscript services;
local development and automated tests run without a live Home Assistant.

**Performance Goals**: Keep household operations short and synchronous.
Completion is visible in the next retrieval, within the specification's
one-minute limit. No external service or additional server.

**Constraints**: Preserve the current sole entry point
(`ha/pyscript/todo_services.py`), package location, public service boundary,
all nine named `todo_*` assistant services, Feature 003 observability
instrumentation (structured identity-free logs, bounded metrics,
`get_operational_status`, deduplicated critical alerts), configured database
path, and existing records. Do not add app-managed passwords, role hierarchy,
or an authorization distinction based on assignment. Production SQLite storage
must be encrypted at rest and have restricted file permissions. Do not treat
successful service dispatch as evidence that an operation's database behavior
is correct.

**Scale/Scope**: One household with 1–6 Home Assistant members; task creation,
assignment, schedule expansion, personal Due Today, task listing, completion,
history, filtering, and theme behavior. Notifications, calendar integration,
external servers, and app-level account management are out of scope.

**References**: [research.md](./research.md), [data-model.md](./data-model.md),
[contracts/services.md](./contracts/services.md), [quickstart.md](./quickstart.md),
and [tasks.md](./tasks.md).

## Constitution Check

### Before Phase 0

- **Security & Privacy**: PASS WITH IMPLEMENTATION GATE. Use Home Assistant's
  service context as the identity source; reject unauthenticated and
  non-household callers on every user-facing action. Keep HA user IDs internal
  to storage/adapters and do not treat assignment scope as authorization.
  Preserve the required encrypted-storage deployment checklist.
- **Simplicity & Maintainability**: PASS. Retain the existing HA/Pyscript,
  SQLite, and React architecture. One additive migration supports assignment
  scope and completion attribution; no external service is introduced.
- **Test-First & Automated QA**: PASS WITH VALIDATION PLAN. Add focused
  regressions for authorization, assignments, interval closure, recurrence,
  and idempotent completion before implementation; test backend behavior
  against temporary databases and cover critical frontend journeys.
- **Observability & Monitoring**: PASS. Log operation failures without
  suppressing them or logging chat text, credentials, or raw user data;
  return actionable errors for invalid or unauthorized requests.
- **Semantic Versioning & Compatibility**: PASS WITH ADDITIVE MIGRATION.
  Preserve existing schedule data, service domain/action dispatcher, legacy
  `interval_days` rules, and task assignment meaning. Document the additive
  contract changes.
- **Technology Stack & Deployment**: PASS. Continue using the repository's
  Home Assistant/Pyscript and static React deployment.

### After Phase 1 Design

All gates still pass. The schema migration is additive and backfills existing
assignment meaning; database-path configuration remains unchanged. Service
identity is derived from Pyscript's injected context rather than request
payload. Automated tests use temporary databases, and deployment documentation
retains the encryption and file-permission checks. No constitution exception
is required.

## Design Decisions

1. **Use HA service context for identity.** Pyscript's `@service` callback
   injects the Home Assistant `Context`; resolve `context.user_id` against
   synchronized household users. Never accept a caller identity from request
   parameters. This avoids adding app login or password state.
2. **Separate task assignment from authorization.** Store assignment scope
   explicitly. Any authenticated household member may manage any task;
   individual/shared/unassigned scope affects only Due Today visibility.
3. **Resolve human-readable assignment at the service boundary.** Accept a
   selected current member's readable name for individual assignment, resolve
   it to the internal HA ID, and return readable names in task and history
   results. Reject unknown members and prohibit an assignee for shared or
   unassigned tasks.
4. **Represent one interval occurrence across its entire window.** When a
   member completes an interval task on an eligible date, persist that
   completion date and suppress the same task for the rest of the window.
   Serialize completion writes/checks so concurrent requests cannot create
   multiple completions or overwrite the original actor.
5. **Keep recurrence in the existing rule column.** Implement the canonical
   JSON shapes in the recovered backend and preserve legacy `interval_days`
   compatibility. Do not add an excluded-date format or new recurrence table.
6. **Keep read and history results bounded and useful.** Add only the task
   listing and history filters required by the user scenarios. History returns
   completed records with the readable completer; filter and paginate without
   exposing HA IDs.
7. **Preserve completed work.** See **Implementation Already Completed**
   above for the authoritative baseline (T001-T017 and Feature 003 tasks).
   Keep their tests and checked task items; plan only the remaining UI,
   routing, theme, and verification gaps.
8. **Consolidate around the canonical backend.** Both panel and assistant task
   behavior route through reusable operations in `todo_system` inside the sole
   `ha/pyscript/todo_services.py` entrypoint (implemented in
   [Feature 003](../003-shared-task-backend/spec.md)). Keep service functions
   responsible for platform identity, request/response translation, and
   assistant-only interaction safeguards, not domain rules. Every service
   function must pass the resolved backend `DB_PATH` explicitly.

## Project Structure

```text
frontend/src/
├── App.tsx
├── components/
├── pages/
└── services/haConnector.ts

ha/
├── pyscript/
│   └── todo_services.py
└── horacio_tailored_components/todo_system_backend/todo_system/
    ├── config.py
    ├── recurrence.py
    ├── search_utils.py
    ├── tasks_utils.py
    ├── todo_db.py
    └── users_utils.py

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

**Structure Decision**: Retain the current split between the React panel,
Pyscript entry points/adapters, recovered backend package, and local test
suites. Keep the panel's `handle_request` service boundary and assistant
service contracts. Both surfaces use the same `todo_system` operations; the
panel is not limited to assistant actions or response schemas. Add no new
service, database, or deployment project.

## Execution and Validation

1. *(Done groundwork / Feature 003)* Migration, identity, caller-context
   enforcement, and backend consolidation into `todo_system` and
   `ha/pyscript/todo_services.py` are complete; legacy duplicate modules and
   split deploy scripts are retired, and the production database path remains
   unchanged.
2. *(Done groundwork / Feature 003)* Canonical recurrence expansion,
   generalized `after_completion`, clamped missing monthly dates/ordinals,
   inclusive `until`, deduplication, personal Due Today filtering, interval
   closure, atomic already-completed errors, and readable actor attribution
   are implemented.
3. *(Remaining)* Complete `CreateTask.tsx` canonical recurrence and
   single-date/interval schedule controls, Back/Cancel, duplicate-submit
   prevention, and save navigation/refresh.
4. *(Remaining)* Verify/extend `list_tasks` and `get_task_history` filters,
   add task list/detail/history routes, and clean up `haConnector.ts` types.
5. *(Remaining)* Finish light/dark Home Assistant theme polish and E2E
   assertions across all routes, then run targeted frontend tests/build,
   backend tests against temporary databases, cross-interface regressions,
   and local Playwright journeys. Verify CI gates cover these checks. Perform
   the live HA smoke test only when a dedicated test environment is available.

**Task alignment**: Keep T001-T017 and all `[Done in 003]` tasks checked in
`tasks.md`. Remaining tasks cover overdue one-time/interval Due Today support
and badges (`T053`–`T055`), full `CreateTask.tsx` recurrence and schedule
controls (`T025`, `T027`, `T039`, `T041`), `list_tasks` / `get_task_history`
filter/pagination verification (`T033`–`T034`), task list/detail/history routes
(`T037`–`T038`), `haConnector.ts` type cleanup (`T056`), light/dark theme polish
and E2E assertions (`T045`–`T046`), docs reconciliation (`T047`), final
test/build/CI validation (`T048`–`T050`, `T052`), and the optional HA smoke
test (`T051`).

## Acceptance Gates

- **SC-001**: Creating a task with a due date or interval makes it visible in
  the applicable view without a manual reload.
- **SC-002**: Achieve 100% pass rate across automated Due Today cases for
  one-time dates, inclusive intervals, recurrence, assignment scope, and
  completed occurrence suppression.
- **SC-003**: Validate at least five successive occurrences for common
  recurrence types, plus custom intervals, clamped missing monthly
  dates/ordinals, and inclusive `until`.
- **SC-004**: A completion is persisted and appears in history within one
  minute, including the readable completing member for new records.
- **SC-005**: Automated assignment acceptance cases show individual tasks
  only to their assignees, shared tasks to all members, no unassigned tasks,
  and shared completion closed for everyone.

### Cross-Interface Architecture Gate (Feature 003)

- Every current assistant capability has a reusable backend operation callable
  by the panel without assistant-specific request, response, or confirmation
  logic.
- Paired panel/assistant tests verify common assignment, identity, recurrence,
  due visibility, completion attribution, persistence, and error outcomes
  against isolated databases.
- Deployment documentation describes the shared backend and required
  adapters; no duplicate task implementation or deployment step is retired
  before its callers and compatibility requirements are verified.

## Complexity Tracking

The additive SQLite migrations for explicit task assignment scope and the
completing HA member already exist. No additional migration is required for
consolidation; no additional service, server, or database is introduced.
