# Research: Shared Task Backend

## Decision 1: Use the existing `todo_system` package as the only domain authority

- **Decision**: Reuse and extend the current backend modules for task CRUD,
  member lookup, search, recurrence, and SQLite access. Keep the panel and
  assistant layers as adapters.
- **Rationale**: The backend is already deployed separately from Pyscript and
  already stores the task schema used by both interfaces. Existing integration
  tests demonstrate cross-interface reads/writes. A second service or a new
  database would add operational and compatibility risk without satisfying a
  requirement the existing package cannot meet.
- **Alternatives considered**: Make assistant actions the shared API, or move
  all code into the legacy `ha/pyscripts/` package. Both conflict with the
  requirement that panel capabilities not depend on assistant-only behavior
  and with the repository's deployed canonical backend path.
- **Evidence**: `ha/horacio_tailored_components/todo_system_backend/todo_system/`,
  `tests/integration/test_assistant_actions.py`, and the deployment scripts.

## Decision 2: Keep both service contracts in one Pyscript file

- **Decision**: The panel keeps `pyscript.handle_request` with
  `{action, params}` and a direct operation result. The eight assistant
  `script.todo_*` wrappers and their `pyscript.todo_*` response-only services
  retain their existing names and assistant `status/data/error` result shape,
  but all service functions are registered directly in
  `ha/pyscript/todo_services.py`.
- **Rationale**: These are public interfaces already used by the panel and
  Assist. Pyscript autoloads Python files in the top-level
  `/config/pyscript/` directory, and functions within one file can call one
  another. Shared operations return neutral domain values, so the existing
  service contracts can be preserved without a separate adapter package or
  duplicated task rules.
- **Alternatives considered**: Expose an assistant action as the panel's
  backend, replace both interfaces with a new generic API, or keep a separate
  assistant service entrypoint importing an auxiliary Python package. The
  first couples the panel to assistant-specific confirmation/projection; the
  second breaks public behavior; the third retains an unnecessary runtime
  package and deployment dependency.
- **Evidence**: `specs/001-household-chore-tracker/contracts/services.md`,
  `specs/002-assistant-task-actions/contracts/assistant-actions.md`,
  `ha/pyscript/todo_services.py`, `ha/pyscript/assistant_actions.py`, and
  the Pyscript
  [script/module loading reference](https://hacs-pyscript.readthedocs.io/en/latest/reference.html).

## Decision 3: Derive authorization from Home Assistant service context

- **Decision**: Each user-facing service function resolves its injected
  `context.user_id` against current household membership. It passes the
  resolved identity only as trusted internal context to backend operations;
  caller identity from `params` or assistant task fields is never proof of
  membership.
- **Rationale**: Home Assistant already authenticates the invoking user, and
  the panel contract and tests establish context-based membership checks.
  Assignment is a due-list visibility rule, not an authorization boundary.
- **Alternatives considered**: Trust a supplied HA ID, or add application
  credentials/roles. Both add security risk and are outside the feature scope.
- **Evidence**: Feature 001 service contract and
  `tests/unit/test_pyscript_entrypoint.py`.

## Decision 4: Pass the canonical database path explicitly

- **Decision**: Resolve `todo_system.config.DB_PATH` in each adapter and pass
  that resolved path to every storage helper it calls.
- **Rationale**: `ha/pyscripts/config.py` has its own default, which may not
  match the deployed custom backend's configured path. Explicit propagation
  prevents two interfaces from silently reading different SQLite files.
- **Alternatives considered**: Let each helper load its own default, or add a
  second path setting. Neither preserves the authoritative deployed
  configuration.
- **Evidence**: Backend `config.py`, assistant adapter code, and the
  repository-specific deployment constraints.

## Decision 5: Keep recurrence state without schema changes

- **Decision**: Reuse existing task schedule fields, recurrence-rule JSON,
  completion records, and schema migrations. Group generated dates within
  each recurrence period as one inclusive occurrence window bounded by the
  earliest and latest matching scheduled dates. One scheduled date means a
  one-day window; a period with no matching date produces no occurrence.
  Incomplete occurrences remain open and overdue after their window and do
  not expire automatically. Persist explicit skip state and skip actor in the
  existing occurrence `data` JSON field. A task has only one unresolved
  occurrence; fixed schedules resume at the first window after the action
  date, while after-completion schedules use the completion/skip date. For
  weekend-window after-completion rules, map the action date to the weekend
  span with the smallest day-distance, anchor on its Saturday, add the
  configured number of weeks, and select the following weekend on a tie.
- **Rationale**: This preserves the clarified multi-date recurrence case
  (for example, weekend Saturday/Sunday), keeps missed work actionable, and
  gives users an explicit way to skip irrecoverable or outdated work without
  creating a catch-up backlog or relocating/migrating existing data.
- **Alternatives considered**: Treat each matching selector date as a
  distinct occurrence, which does not satisfy the clarified weekend example;
  automatically expire a missed occurrence, which conflicts with the desired
  explicit user decision; or add schema columns, which are unnecessary while
  the existing occurrence metadata field can persist skip state.
- **Evidence**: Feature 003 clarifications, Feature 001 recurrence contract,
  `todo_system/recurrence.py`, and `todo_system/tasks_utils.py`.

## Decision 6: Migrate callers, then remove the runtime package

- **Decision**: Keep the deployed `/config/pyscript/` directory, but remove
  the `ha/pyscripts/` Python package as a runtime dependency. Preserve the
  `handle_request` and eight existing named `todo_*` service contracts, and
  add `todo_skip_occurrence` in the single `ha/pyscript/todo_services.py`
  file. Migrate tests and deployment helpers away from imports/copies of the
  old package before removing its source and stale deployed modules.
- **Rationale**: Pyscript autoloads top-level files in `/config/pyscript/`;
  importable modules and packages are separately loaded from
  `/config/pyscript/modules/`, and a package directory is recognized by its
  `__init__.py`. The current deployment script copies a separate
  `assistant_actions.py` entrypoint and the `ha/pyscripts/` package to that
  module path. Current tests also import the old package directly, so tests
  and deployment operations are migration callers—not evidence that the
  package must remain a runtime dependency. Staged cleanup avoids leaving
  both old and new service providers active.
- **Alternatives considered**: Delete the package and deployed copy before
  migrating tests and deploy tools (unsafe); retain the package indefinitely
  as a compatibility runtime (contrary to the accepted architecture); or
  preserve both service entrypoints (risks duplicate service registration).
- **Evidence**: `docs/deployment.md`,
  `scripts/deploy_todo_services.sh`,
  `scripts/deploy_assistant_actions.sh`, `ha/pyscript/assistant_actions.py`,
  tests importing `ha.pyscripts.*`, and the Pyscript
  [script/module loading reference](https://hacs-pyscript.readthedocs.io/en/latest/reference.html).

## Caller and deployment inventory

- The panel's `frontend/src/services/haConnector.ts` calls
  `pyscript.handle_request`; keep that service contract in the canonical
  entrypoint.
- `ha/assistant_actions.yaml` calls the eight existing named
  `pyscript.todo_*` services; keep each named service and its existing
  response contract, and add the skip service/tool.
- `ha/pyscript/assistant_actions.py` currently registers those services and
  imports `pyscripts.assistant_actions`. Retire that separate service
  entrypoint after its decorators and interface behavior are migrated into
  `ha/pyscript/todo_services.py`.
- `ha/pyscripts/assistant_actions.py` imports `pyscripts.todo_services`;
  the package also includes legacy `todo_services.py`, `todo_db.py`,
  `_utils.py`, `config.py`, and `recurrence.py`. Remove these runtime package
  files only after domain behavior and test fixtures use canonical
  `todo_system` modules.
- `tests/unit/test_assistant_actions.py`,
  `tests/integration/test_assistant_actions.py`, and
  `tests/unit/test_users.py` contain imports from `ha.pyscripts.*`; migrate
  their imports, patches, and deployment assertions. Keep behavior coverage
  against isolated databases.
- `scripts/deploy_assistant_actions.sh` currently deploys a separate top-level
  assistant entrypoint and copies `ha/pyscripts/` to
  `/config/pyscript/modules/pyscripts/`. Update it to deploy the canonical
  service file, backend, and existing assistant script definitions only.
  `scripts/deploy_todo_services.sh` and `scripts/deploy_to_ha.sh` already
  deploy the canonical panel service file/backend and remain on that path.
- `docs/deployment.md`, `README.md`, and the Feature 002 plan/quickstart
  describe the old assistant-module deploy location and need an
  implementation-phase documentation update. The Feature 003 quickstart
  specifies the intended deployment validation and cleanup sequence.
- Deployment is staged: save the currently deployed service files and module
  bundle for rollback. After offline compatibility tests pass, disable the
  stale `assistant_actions.py` top-level provider, deploy the merged
  `todo_services.py` and backend, remove only the obsolete
  `/config/pyscript/modules/pyscripts/` bundle, then reload Pyscript and
  verify the panel, all eight existing assistant services, and the new skip
  service. This prevents two
  active providers from registering identical services. Rollback restores
  the prior service files/module bundle and reloads Pyscript. Neither forward
  deployment nor rollback changes database path or data.

## Technology and platform notes

- Keep SQLite transactions short and use the existing database connection
  helper; test with isolated temporary files.
- Keep React behavior behind the existing Home Assistant connector and use
  the current Vitest/Testing Library setup.
- Pyscript configuration and reload behavior are documented in the
  [Pyscript reference](https://hacs-pyscript.readthedocs.io/en/latest/reference.html).
  It documents top-level script autoload, module/package loading from the
  optional `modules` directory, and change/reload behavior for deleted files.
  The repository's service contracts remain the source of truth for this
  project's service names, response handling, identity, and deployment paths.
- No technical unknowns remain for planning. The user clarified that matching
  recurrence dates in a recurrence period form one occurrence window; its
  end does not expire the occurrence.
