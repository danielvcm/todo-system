# Implementation Plan: Shared Task Backend

**Branch**: Not assigned (setup returned no feature branch) | **Date**:
2026-12-29 | **Spec**:
[spec.md](./spec.md)

**Input**: Feature specification at
`specs/003-shared-task-backend/spec.md`

## Summary

Make the existing `todo_system` package the sole source of task-domain rules
and storage for the Home Assistant panel and assistant actions. Build on its
existing task, user, recurrence, and search modules; add or extract reusable
operations there rather than routing panel work through assistant-only
services. Keep `ha/pyscript/todo_services.py` as the sole Pyscript service
entrypoint for the panel's existing `pyscript.handle_request` contract, the
eight existing named `pyscript.todo_*` services, and the new
`pyscript.todo_skip_occurrence` service. Preserve each existing public contract
and direct top-level service decorator; keep task-domain validation in
`todo_system`, with interface translation and assistant interaction
safeguards in the corresponding service functions. Migrate tests and deploy
references off the legacy `ha/pyscripts/` package, then retire its stale
runtime copies only after compatibility checks. Complete shared assignment,
non-expiring recurrence, completion, and explicit skip semantics in the
canonical backend, then prove parity through isolated databases and explicit
database paths.

## Technical Context

**Language/Version**: Python in Home Assistant Pyscript; TypeScript/React 18
for the Home Assistant custom panel; follow repository-configured runtimes.

**Primary Dependencies**: Home Assistant, Pyscript, SQLite, React, React
Router, Vite, Vitest, Testing Library, pytest, and Playwright.

**Storage**: The one existing production SQLite database is
`/config/horacio_tailored_components/todo_system_backend/todo_system/data/todo.sqlite`,
accessed through `todo_system._utils.DatabaseConnection`. This is separate
from the backend Python package directory at
`/config/horacio_tailored_components/todo_system_backend/todo_system/`.
`todo_system.config.DB_PATH` must resolve to that existing database file in
Home Assistant. The current code default points to a sibling
`todo_system_backend/data/todo.sqlite`, so deployment configuration or the
backend path resolution must ensure it does not open or create a second
database. No new database, relocation, recreation, or consolidation migration
is planned.

**Testing**: pytest unit and integration tests against temporary SQLite files;
Vitest/Testing Library for panel behavior; Playwright for critical panel
journeys; YAML/deployment validation where affected.

**Target Platform**: Home Assistant-hosted Pyscript services and static React
custom panel; local automated tests run without a live Home Assistant.

**Project Type**: Existing multi-part Home Assistant application (Python
backend/adapters plus TypeScript frontend).

**Performance Goals**: Keep household operations synchronous and short.
Persisted task changes, completion, and skip state must be visible on the next
retrieval. Add only the named assistant skip service required by the feature;
no external network dependency is introduced.

**Constraints**:

- Keep `ha/pyscript/todo_services.py` and the eight existing assistant service
  functions plus the new `todo_skip_occurrence` function in it as the sole
  Pyscript service entrypoint, using direct, top-level decorators and the
  `pyscript` domain.
- Do not deploy or import an assistant-specific `ha/pyscript/assistant_actions.py`
  entrypoint or require the `ha/pyscripts/` Python package at runtime. Move
  assistant validation/domain behavior into `todo_system`; keep only
  assistant-specific translation, response formatting, and interaction
  safeguards in the matching service functions in `todo_services.py`.
- Preserve the panel dispatcher and all eight existing named assistant
  service contracts, and add the named skip service. Do not replace assistant
  services with a generic action selector.
- Inventory and migrate all old package imports, deployment copies, tests,
  and documentation references before removing the `ha/pyscripts/` package
  or stale deployed copies. The backend package under
  `ha/horacio_tailored_components/` remains the canonical runtime dependency.
- Resolve the caller from injected Home Assistant service context, never from
  ordinary request parameters. Keep raw Home Assistant IDs out of user-facing
  task, member, and history results.
- Every adapter must resolve the canonical `DB_PATH` and pass it explicitly
  to storage helpers. Do not rely on a local Pyscript default or pass
  `db_path=None`.
- Preserve these distinct deployed locations:
  - Pyscript entrypoint directory: `/config/pyscript/`.
  - Backend Python package directory:
    `/config/horacio_tailored_components/todo_system_backend/todo_system/`.
  - The only production SQLite database file:
    `/config/horacio_tailored_components/todo_system_backend/todo_system/data/todo.sqlite`.
  Ensure the resolved `todo_system.config.DB_PATH` points to that file; do not
  use or create a second database at the code's current sibling-directory
  default.
- Test only with temporary databases; do not read or mutate production data.

**Scale/Scope**: One household with 1–6 current Home Assistant members; eight
existing assistant task capabilities plus recurring-occurrence skip, shared
operations callable from both interfaces, explicit assignment scope in the
panel, supported schedule, completion, history, and search behavior, plus a
read-only operational status action. Operational metrics are bounded and
process-local; critical failures use the configured Home Assistant
notification service. Later panel-only views remain out of scope.

**Known gaps from source review**: The shared backend already provides task
CRUD, due retrieval, history, member lookup, recurrence parsing, and bounded
search, but assistant-facing validation/projection still lives in
`ha/pyscripts/assistant_actions.py`. The panel's create form still accepts an
opaque assignee and has no scope/member selector. Canonical recurrence
expansion does not yet cover all validated calendar rules, overdue occurrence
retention, explicit skip, or all completion-relative behavior. Both service
surfaces must enforce the same authenticated membership rule. Tests and deploy
tooling currently import or copy the old package and need migration before
removal. Do not repeat already
completed setup, transport, migration, or explicit panel caller-context work
recorded in [Feature 001's plan](../001-household-chore-tracker/plan.md).

## Constitution Check

### Before Phase 0

- **Security & Privacy — PASS**: All user-facing operations require a current
  member resolved from authenticated HA context; assignment is not
  authorization. User-facing results omit HA IDs. Tests use temporary
  databases.
- **Simplicity & Maintainability — PASS**: Reuse the existing Python package,
  SQLite store, service boundaries, and frontend. Do not add another service,
  database, or broad backend abstraction.
- **Test-First & Automated QA — PASS**: Add focused backend and entrypoint
  regressions for parity, validation atomicity, identity, assignment,
  non-expiring recurrence windows, overdue completion, explicit skip and
  recurrence anchoring, readable history, operational status, metrics, and
  notification behavior; retain frontend and e2e coverage for completion and
  skip.
- **Observability & Monitoring — PASS**: Instrument both service surfaces
  with structured, identity-free operation logs and bounded
  request/error/latency/throughput metrics. Expose readiness and metrics
  through a read-only action on the existing panel dispatcher, only after
  current membership has been verified. If membership cannot be checked,
  fail closed without returning status/metrics; check the resolved canonical
  database without creating or modifying it. Send critical
  backend/adapter failures to the configured Home Assistant notification
  service, while expected validation and authorization rejections do not
  alert. Tests cover notification delivery failure without masking the
  original error.
- **Semantic Versioning & Compatibility — PASS**: Keep the panel action
  dispatcher, assistant scripts/services, configured database path, and
  existing task data compatible. Retire only the obsolete assistant module
  deployment path through the documented staged rollout and rollback. No
  database migration is expected.
- **Technology Stack & Deployment — PASS**: Continue with Home Assistant,
  Pyscript, SQLite, and the existing React panel.

No constitution exception is required. The Home Assistant deployment must
provide a notification service for critical alerts; its service name is
deployment configuration, not a new task-system service contract.

## Design Decisions

1. **Canonical domain boundary**: Keep reusable validation and task rules in
   the existing `todo_system` modules (`tasks_utils.py`, `users_utils.py`,
   `search_utils.py`, and `recurrence.py`). Extend or extract focused
   operations there when the current API is insufficient. Operations accept
   domain parameters and return domain results, not the panel envelope or the
   assistant's `status/data/error` envelope.
2. **One Pyscript entrypoint, two service surfaces**: Keep the panel's
   `pyscript.handle_request` contract in `ha/pyscript/todo_services.py` and
   register each of the eight existing named assistant `todo_*` services and
   the new `todo_skip_occurrence` service as direct, top-level
   `@service(supports_response="only")` functions in that same
   deployed file. Keep the `pyscript` domain and existing response contracts.
   Each function resolves authenticated identity and the configured database
   path, invokes shared operations, and translates results/errors. Assistant
   confirmation and response shaping stay in their respective service
   functions; shared task validation and decisions do not.
3. **Identity and assignment**: Resolve the caller's injected
   `context.user_id` against current household members before every
   user-facing operation. Resolve a selected readable member name to the
   internal HA ID at the adapter/domain boundary, and return readable names.
   Individual scope targets one member. Shared scope assigns responsibility
   to the household as a whole, applies to every current member, and has no
   single individual HA ID stored. Unassigned scope has no member assignment.
   The explicit scope distinguishes shared work from unassigned work; shared
   tasks appear once to every current member and share one completion state.
4. **Recurrence windows**: Derive one occurrence window per recurrence
   period by grouping that period's matching scheduled dates. Its inclusive
   boundaries are the earliest and latest matching dates; a period with one
   scheduled date has a one-day window, and a period with no matching date has
   no occurrence. An incomplete window remains open and overdue after its end;
   it never expires automatically, and only one unresolved occurrence exists
   per task. Completion resolves it; explicit skip records the skipped state
   and advances. Fixed rules resume at the first scheduled window strictly
   after the action date. After-completion rules use the completion/skip local
   date; weekend-window rules anchor on the Saturday of the weekend span
   nearest the action date, with ties going forward, then add the configured
   whole-week interval. Preserve inclusive `until`, skipped missing calendar
   dates/ordinals, and legacy
   `interval_days` rules.
5. **Completion and history**: Treat an occurrence as one window-wide
   completion, persist the authenticated completing member, and preserve the
   first completion timestamp/actor on repeated or concurrent attempts.
   Return an explicit already-completed result/error on repeats. History
   exposes readable completer names, with unknown attribution for legacy
   records.
6. **Compatibility-first package retirement**: Inventory public services,
   callers, package imports, duplicate modules, tests, and deployment scripts
   before retirement. Preserve all public service names and the panel
   dispatcher, but migrate tests and deployment to the single
   `ha/pyscript/todo_services.py` entrypoint and remove `ha/pyscripts/` as a
   runtime dependency. After tests and rollback are ready, back up the old
   service file/module bundle, disable the stale `assistant_actions.py`
   Pyscript entrypoint, install the merged service file/backend, and remove
   only the obsolete `/config/pyscript/modules/pyscripts/` bundle before
   reloading Pyscript. Verify the complete service set after reload; this
   avoids keeping two active providers for identical service names. Record a
   rollback that restores the prior service files/module set without touching
   the database.
7. **No consolidation migration**: Reuse the existing schema and migrations
   for assignment scope and completion actor. Derive recurrence windows from
   the existing recurrence rule and scheduled dates; store skip state and
   audit metadata in the existing occurrence `data` JSON field. Add no schema
   solely to consolidate implementations or support skip.
8. **Home Assistant-native observability**: Keep the existing
   `ha/pyscript/todo_services.py` as the only Pyscript service entrypoint and
   expose `get_operational_status` as a read-only action of the existing
   `pyscript.handle_request` dispatcher, not as a new Pyscript service. The
   action requires the same authenticated current-member context and verifies
   membership before returning status/metrics. If membership cannot be
   verified, fail explicitly without relaxing authorization. After
   membership verification, check that the configured
   `todo_system.config.DB_PATH` already exists and can answer a read-only
   readiness query; it never creates the file or returns its path. Return a
   `ready`/`not_ready` status and metrics keyed only by
   `panel:<supported action>`, `assistant:<named service>`, or
   `panel:invalid_action`. Instrument both service surfaces with identity-free
   structured logs. Keep request count, error count/rate, mean/max latency,
   and requests-per-minute throughput over a trailing five-minute window in
   bounded process-local metrics exposed by the status action; document that
   the window resets on Pyscript restart and is not audit data. Send only
   critical initialization, database-availability, and unexpected
   adapter/backend failures to the configured Home Assistant notification
   service. Invalid requests and membership denials are expected outcomes,
   not alerts. Use the fixed categories `backend_initialization`,
   `database_unavailable`, and `unexpected_operation_failure`; deduplicate
   notifications to one alert per category in five minutes while continuing
   to log/count failures. A
   notification delivery failure is logged explicitly and cannot replace or
   hide the original service error. Use temporary databases and mocked
   notification calls in automated tests; introduce no new schema, Pyscript
   service, or external observability dependency.

## Project Structure

### Documentation (this feature)

```text
specs/003-shared-task-backend/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    └── shared-task-operations.md
```

### Source Code (repository root)

```text
frontend/src/
├── pages/CreateTask.tsx
├── components/
└── services/haConnector.ts

ha/
├── pyscript/
│   └── todo_services.py          # panel dispatcher + nine assistant services
└── horacio_tailored_components/todo_system_backend/todo_system/
    ├── config.py
    ├── recurrence.py
    ├── search_utils.py
    ├── tasks_utils.py
    ├── todo_db.py
    └── users_utils.py

tests/
├── unit/
├── integration/
└── e2e/

scripts/
├── deploy_assistant_actions.sh  # service file/backend/scripts; no package copy
└── deploy_todo_services.sh
```

**Structure Decision**: The `todo_system` package under
`ha/horacio_tailored_components/` is the canonical domain/storage layer.
`ha/pyscript/todo_services.py` is the sole deployed Pyscript service file and
exposes both the panel dispatcher and the named assistant service contracts.
The source `ha/pyscripts/` package and its deployed `/config/pyscript/modules/
pyscripts/` copy are not runtime dependencies and are removed only after
imports, tests, deploy tooling, service registration, and rollback have been
verified. The panel continues to use its existing service contract rather
than assistant-specific actions.

## Execution and Validation

1. **Inventory before edits**: Record panel and assistant service names,
   payload/result contracts, all operation callers, imports, duplicate
   implementations, configured database resolution, and deploy/rollback
   steps. Current source inventory: the frontend connector calls only
   `pyscript.handle_request`; `ha/assistant_actions.yaml` calls the eight
   existing named `pyscript.todo_*` services; current assistant service decorators
   are in `ha/pyscript/assistant_actions.py`, which imports
   `pyscripts.assistant_actions`; that module imports the legacy
   `pyscripts.todo_services`; deployment copies that module bundle to
   `/config/pyscript/modules/pyscripts/`. The integration/unit tests also
   import `ha.pyscripts.assistant_actions`, `todo_services`, `todo_db`, and
   `recurrence`. Migrate those callers to `todo_system` or the canonical
   service file/test harness before package removal. Preserve the eight
   existing service names and add `todo_skip_occurrence`; preserve the panel
   contract, assistant YAML scripts, configured database,
   and canonical backend deploy path.
2. **Shared operation parity**: Map each of the eight existing assistant
   capabilities and the new skip capability to callable canonical operations.
   Move domain validation, search filters,
   assignment resolution, schedule behavior, and persistence into/reuse the
   shared backend; keep wrappers to platform identity, translation, and
   assistant interaction safeguards.
3. **Authentication and path propagation**: Enforce injected HA context and
   current membership at both service surfaces. Verify every adapter passes
   `todo_system.config.DB_PATH` (resolved) explicitly to all storage helpers,
   including member lookup, migration, history, and search.
4. **Scheduling and completion**: Complete canonical recurrence expansion
   for daily, weekly, monthly, custom interval, and legacy rules. Apply
   recurrence-period occurrence windows, inclusive `until`, missing-date
   skips, overdue occurrences, explicit skip and advancement for all
   recurrence modes. Validate inclusive due intervals, window-wide
   completion, completion-relative and weekend anchoring, preserved first
   completion, authenticated actors, and readable history.
5. **Assignment and panel**: Add current-member lookup and readable selection
   to task creation/update; expose individual, shared, and unassigned scope.
   Ensure shared tasks are clearly labeled and Due Today filters by
   assignee/scope without hiding unassigned tasks from household management.
6. **Compatibility and deployment**: Change the assistant deploy helper to
   deploy `ha/pyscript/todo_services.py`, the canonical backend, and the
   existing assistant script definitions, without copying
   `ha/pyscript/assistant_actions.py` or `ha/pyscripts/`. Before activating
   the merged entrypoint, back up the old entrypoint/module bundle and disable
   the old assistant service provider; install the merged file/backend and
   remove only the obsolete `/config/pyscript/modules/pyscripts/` bundle,
   then reload Pyscript and verify all services with no duplicate
   registrations or missing imports. Retain a tested rollback to the previous
   service files/module bundle. After migrating callers/tests, retire the
   source `ha/pyscript/assistant_actions.py` duplicate and remove the obsolete
   `ha/pyscripts/` package. Migrate tests off imports from `ha.pyscripts.*`
   and remove package-specific deploy assertions. Update `README.md`,
   `docs/deployment.md`, and
   `specs/002-assistant-task-actions/quickstart.md` to show one required
   service file, the backend path, staged cleanup, and unchanged configured
   DB path. Mark obsolete architecture references in the Feature 002 plan as
   superseded; retain completed-task history as historical record. Never
   clean paths by broad wildcard outside the obsolete package directory and
   never touch database files.
7. **Operational visibility**: Add the read-only `get_operational_status`
   panel action, readiness check using the explicit canonical path, bounded
   process-local metrics, structured identity-free logs for both service
   surfaces, and critical-failure notification behavior. Do not expose
   database paths or household data in logs, status results, or alerts.
8. **Verification**: Run focused Python tests for shared operations and both
   entrypoints with temporary databases; run panel tests/build and relevant
   Playwright journeys; validate deployment YAML/scripts as applicable.
   Confirm all case IDs in the specification's cross-interface test matrix
   execute through both adapters, panel tests cover shared-task completion by
   both members, operational tests cover status/metrics/alerting, no test
   opens the production database, and no deployment instruction moves or
   recreates it. A live HA smoke test is optional and requires a dedicated
   test instance with the configured notification service.

## Post-Design Constitution Check

All gates continue to pass, with the feature-scoped observability work and
tests now included. Contracts preserve both public service surfaces;
reusable operations remain independent of assistant request/response formats.
The data model requires no new persistent schema; recurrence windows are
derived from the task schedule, and skip state uses existing occurrence
metadata. Identity
is sourced from trusted HA context; user-facing projections omit internal
IDs. Operational status uses the existing panel dispatcher, bounded
process-local metrics, and the deployment's configured Home Assistant
notification service; tests use temporary databases and mocks. Deployment
keeps the configured database path unchanged. No constitution exception is
required.

## Complexity Tracking

No constitution violations. No additional database, schema migration,
package boundary, or external observability dependency is introduced. The
existing panel dispatcher gains skip and read-only operational-status
actions; the canonical entrypoint adds the named assistant skip service.
