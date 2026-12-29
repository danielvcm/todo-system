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
React panel under `frontend/src/`. Preserve the configured database path.
Introduce one additive schema migration for explicit assignment scope and the
completing Home Assistant user ID, backfilling existing task assignment from
the current assignee field.

## Implementation Already Completed

The existing plan/task history and checked items T001-T013 record completed
setup and foundational work. The current source also confirms these pieces:

- The frontend connector calls `pyscript.handle_request`, requests a service
  response, consumes direct results, and surfaces rejected calls.
- The task service resolves and passes the configured backend database path.
- Create/update validate mutually exclusive schedule forms; recurrence rules
  are parsed and validated as JSON objects and serialized for the existing
  SQLite text column.
- Current UI flows include Due Today and task creation; recurrence choices
  remain limited to daily, weekly, and monthly defaults.

Do not plan these completed transport/setup tasks again. This is not completion
of the full feature: the current recurrence expander still expands legacy
`interval_days` rules only; canonical recurrence expansion and completion
modes are unfinished. The current UI has no assignment-scope selector, user
lookup, task list, or task history route. The current data schema has neither
`assignment_scope` nor a completion actor, and service requests do not yet
enforce the caller's household membership. Existing task rows and checked
setup tasks must be preserved while planning the remaining work.

## Technical Context

**Language/Version**: TypeScript/React 18 frontend; Python in Home Assistant's
Pyscript runtime. Use the repository's configured Node, TypeScript, and Python
tooling.

**Primary Dependencies**: Home Assistant, Pyscript, React, React Router, Vite,
Vitest, Testing Library, pytest, and Playwright.

**Application Layout**:

- Pyscript service entry point: `ha/pyscript/todo_services.py`.
- Recovered backend package: `ha/horacio_tailored_components/todo_system_backend/todo_system/`.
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

**Storage and Migration**: Keep `todo_system.config.DB_PATH` authoritative,
including its supported override. Never migrate, recreate, copy, or inspect
production data during local tests. Add an additive migration:

- `tasks.assignment_scope`: `individual`, `shared`, or `unassigned`.
  Backfill rows with an assignee as `individual`, and rows without one as
  `unassigned`.
- `occurrences.completed_by_ha_user_id`: nullable until completion; on new
  completions store the authenticated member's HA ID.

Keep dates as household-local `YYYY-MM-DD`. Use temporary databases and pass
their paths explicitly to every storage operation in tests.

**Assignment Contract**: The UI selects a current member by readable username
or name. The service resolves that value to the stored HA user ID, and
assistant/user-facing task results expose readable member names, never HA user
IDs. Individual tasks require one current assignee; shared and unassigned
tasks prohibit one. Existing rows are migrated without changing their current
individual/unassigned meaning.

**Recurrence**: Preserve the canonical JSON rule format in `spec.md` and the
existing `recurrence_rule` column. Implement daily, ISO-weekday weekly,
monthly-by-day and monthly-by-weekday rules, custom N-day/week/month intervals,
fixed and completion-relative modes, inclusive `until`, and skipping absent
calendar dates/ordinals. Retain legacy `interval_days` rows as fixed intervals.
`after_completion` must support custom interval schedules, not calendar
selectors. Expand and test these rules in the deployed backend, not only in the
separate assistant-action package.

**Completion Semantics**: A due interval is one actionable occurrence across
its inclusive window. Completion on any eligible date closes that interval
for all remaining dates. Repeated or concurrent completion must fail as
already completed without changing the original actor or timestamp. Persist
the authenticated completer and return their readable name in history.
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

**Constraints**: Preserve the current entry point, package location, public
service boundary, configured database path, and existing records. Do not add
app-managed passwords, role hierarchy, or an authorization distinction based
on assignment. Production SQLite storage must be encrypted at rest and have
restricted file permissions. Do not treat successful service dispatch as
evidence that an operation's database behavior is correct.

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
7. **Preserve completed work.** The foundational transport, explicit database
   path handling, schedule validation, and recurrence parsing already exist.
   Keep their tests and checked task items; plan only gaps exposed by the
   updated specification and verified source behavior.

## Project Structure

```text
frontend/src/
├── App.tsx
├── components/
├── pages/
└── services/haConnector.ts

ha/
├── pyscript/todo_services.py
└── horacio_tailored_components/todo_system_backend/todo_system/
    ├── config.py
    ├── recurrence.py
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
Pyscript entry point, recovered backend package, and local test suites. Keep
the `handle_request` service boundary and add no new deployment project.

## Execution and Validation

1. Add migration tests and implement the assignment-scope/completion-actor
   migration using only temporary databases; verify existing rows are
   backfilled and the configured database path is untouched.
2. Add entry-point tests for context-derived identity and membership checks;
   enforce access for every household action and return only readable member
   names.
3. Complete recurrence expansion and completion-relative scheduling in the
   recovered backend, retaining legacy behavior and checking the requested
   consecutive occurrences, inclusive `until`, missing-date skips, and
   deduplication.
4. Implement personal Due Today filtering, explicit assignment controls, and
   current-member selection; verify individual/shared/unassigned visibility
   for two or more members and that shared tasks appear once.
5. Make interval completion close the window and make repeated/concurrent
   completion return an already-completed error without changing the first
   completion. Include actor identity in history.
6. Add the task list and details/history routes with required assignment,
   date, recurrence, and history filters; keep service results bounded and
   preserve readable identities.
7. Verify theme behavior and navigation across Due Today, create, task list,
   and task details.
8. Run targeted frontend tests/build, backend tests against temporary
   databases, integration/entry-point tests, and local Playwright journeys.
   Perform the live HA smoke test only when a dedicated test environment is
   available.

**Task alignment**: Keep already checked setup/foundational tasks in
`tasks.md`. The next task-generation/update pass should add the new assignment,
identity, interval-closure, and completion-actor work without repeating
completed connector, path-resolution, schedule-validation, or parser tasks.

## Acceptance Gates

- **SC-001**: Creating a task with a due date or interval makes it visible in
  the applicable view without a manual reload.
- **SC-002**: Achieve 100% pass rate across automated Due Today cases for
  one-time dates, inclusive intervals, recurrence, assignment scope, and
  completed occurrence suppression.
- **SC-003**: Validate at least five successive occurrences for common
  recurrence types, plus custom intervals, missing-date skips, and inclusive
  `until`.
- **SC-004**: A completion is persisted and appears in history within one
  minute, including the readable completing member for new records.
- **SC-005**: Automated assignment acceptance cases show individual tasks
  only to their assignees, shared tasks to all members, no unassigned tasks,
  and shared completion closed for everyone.

## Complexity Tracking

One additive SQLite migration is justified to store explicit task assignment
scope and the completing HA member. No additional service, server, or
database is introduced.
