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

The existing plan/task history and checked items T001-T017 record completed
setup and foundational work. The current source also confirms these pieces:

- The frontend connector calls `pyscript.handle_request`, requests a service
  response, consumes direct results, and surfaces rejected calls.
- The panel service resolves the configured backend database path and derives
  the caller identity from Home Assistant service context before dispatch.
- Create/update validate mutually exclusive schedule forms; recurrence rules
  are parsed and validated as JSON objects and serialized for the existing
  SQLite text column.
- The schema migrations add `assignment_scope` and
  `completed_by_ha_user_id`; task operations persist assignment scope and can
  store a completion actor. The backend has reusable task and search helpers,
  and integration coverage already proves that assistant-created tasks can be
  read through the shared backend and panel-created tasks through assistant
  retrieval.
- The panel currently has Due Today and task creation routes. Its assignee
  field still accepts an opaque value, and it has no scope selector, current
  member lookup, task list, or task history route.

Do not repeat completed transport/setup or schema-migration tasks. This is not
completion of the full feature. The canonical recurrence parser accepts the
current JSON rule forms, but the backend expander still expands only legacy
`interval_days` rules; calendar recurrence expansion and the full
completion-relative contract remain unfinished. The panel-facing
`ha/pyscripts/todo_services.py` still contains task behavior rather than
delegating every operation, and assistant adapters still perform
domain-specific validation/projection in addition to calling shared helpers.
The backend suppresses a completed due window in due retrieval and preserves
the first completion timestamp/actor, but the completion operation does not
yet enforce all window-wide and already-completed error semantics. Existing
task rows and checked setup tasks must be preserved.

## Technical Context

**Language/Version**: TypeScript/React 18 frontend; Python in Home Assistant's
Pyscript runtime. Use the repository's configured Node, TypeScript, and Python
tooling.

**Primary Dependencies**: Home Assistant, Pyscript, React, React Router, Vite,
Vitest, Testing Library, pytest, and Playwright.

**Application Layout**:

- Pyscript service entry point: `ha/pyscript/todo_services.py`.
- Assistant Pyscript entry point: `ha/pyscript/assistant_actions.py`.
- Assistant adapter logic: `ha/pyscripts/assistant_actions.py`.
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

As part of Feature 003, the assistant adapter must use the same authenticated
household identity rules as the panel. Both adapters must delegate task-domain
behavior to `todo_system`; the assistant may retain its own interaction
confirmation and response projection.

**Storage and Migration**: Keep `todo_system.config.DB_PATH` authoritative,
including its supported override. Migrations for assignment scope and
completion actor are already present in the canonical backend and its
compatibility copy. Preserve their existing data behavior; do not add another
migration solely to consolidate code. Never move, recreate, copy, or inspect
production data during local tests.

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
tasks prohibit one. The backend supports explicit assignment scope, but the
current panel still accepts an opaque assignee value and does not yet provide
the specified member/scope controls. Existing rows retain their individual or
unassigned meaning.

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
The schema and persistence path support completion attribution, and due
retrieval suppresses a window after a completion. The completion operation
still needs to enforce interval-wide closure and the specified repeated or
concurrent already-completed error. Recurring tasks continue on the same task
according to their recurrence mode.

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
8. **Consolidate around the canonical backend.** As required by
   [Feature 003](../003-shared-task-backend/spec.md), route both panel and
   assistant task behavior through reusable operations in `todo_system`.
   Keep Pyscript and assistant adapters responsible for platform identity,
   request/response translation, and assistant-only interaction safeguards,
   not domain rules. Preserve the existing service contracts and package
   layout; make only narrow additive changes to
   `ha/pyscripts/todo_services.py`, and retire duplicate code or deployment
   steps only after caller inventory and compatibility tests. Every assistant
   adapter must pass the resolved backend `DB_PATH` explicitly.

## Project Structure

```text
frontend/src/
├── App.tsx
├── components/
├── pages/
└── services/haConnector.ts

ha/
├── pyscript/
│   ├── todo_services.py
│   └── assistant_actions.py
├── pyscripts/
│   └── assistant_actions.py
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

1. Keep the completed migration and identity work; run focused regressions
   against temporary databases to verify current schema backfills, caller
   identity, and the configured production database path remains untouched.
2. Inventory panel/assistant operations, public contracts, callers, duplicate
   behavior, and deployment steps before changing any task service. Route both
   surfaces to the canonical backend without changing required Pyscript
   entrypoints or assistant-facing contracts.
3. Complete recurrence expansion and completion-relative scheduling in the
   recovered backend, retaining legacy behavior and checking successive
   occurrences, inclusive `until`, missing-date skips, and deduplication.
4. Implement personal Due Today filtering, explicit assignment controls, and
   current-member selection; verify individual/shared/unassigned visibility
   for two or more members and that shared tasks appear once through both
   interfaces.
5. Make interval completion close the window and make repeated/concurrent
   completion return an already-completed error without changing the first
   completion. Include actor identity in history.
6. Provide reusable backend operations for every current assistant task
   capability and ensure the panel can call them without depending on
   assistant-specific request, response, or confirmation behavior. Keep later
   panel-only views out of this feature.
7. Retire duplicate task logic or deployment steps only after caller inventory
   proves they are unnecessary; preserve compatibility adapters and service
   contracts. Update deployment documentation and the assistant quickstart
   to describe the shared architecture and unchanged database path.
8. Run targeted frontend tests/build, backend tests against temporary
   databases, cross-interface integration/entry-point tests, and local
   Playwright journeys. Perform the live HA smoke test only when a dedicated
   test environment is available.

**Task alignment**: Keep T001-T017 checked in `tasks.md`. Treat schema
migrations, panel caller-context enforcement, connector/path handling, and
schedule validation/parsing as completed groundwork. Remaining tasks cover
full recurrence expansion, shared-operation delegation and parity, panel
assignment/member controls, interval completion errors, readable completion
history, and the specified panel list/detail behavior. Add Feature 003 work
without repeating the completed migration or transport tasks.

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
