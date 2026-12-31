# Tasks: Shared Task Backend

**Input**: Design documents from `/specs/003-shared-task-backend/`

**Prerequisites**: `plan.md`, `spec.md`, `data-model.md`, `contracts/shared-task-operations.md`, and `quickstart.md`

**Tests**: Required by the project constitution and FR-016. Add focused automated tests against temporary databases; never use production data. Cross-interface tests use the complete, enumerated case matrix in `spec.md`.

## Phase 1: Setup

**Purpose**: Establish the compatibility and caller inventory before changing runtime code.

- [X] T001 Record the panel and assistant service names, payload/result contracts, current operation callers, legacy imports, deploy steps, configured notification target, and rollback requirements in `specs/003-shared-task-backend/contracts/shared-task-operations.md`, checking `ha/pyscript/todo_services.py`, `ha/pyscript/assistant_actions.py`, `ha/pyscripts/`, `ha/assistant_actions.yaml`, `scripts/deploy_assistant_actions.sh`, and `scripts/deploy_todo_services.sh`.

## Phase 2: Foundational

**Purpose**: Prepare isolated service-level test infrastructure that all user stories rely on.

- [X] T002 Add or adapt a canonical-entrypoint test fixture with injected Home Assistant caller context, mocked notification delivery, and an explicitly configured temporary SQLite path in `tests/unit/test_pyscript_entrypoint.py`.

**Checkpoint**: Service-level tests can exercise the canonical adapter without contacting Home Assistant or opening the configured production database.

## Phase 3: User Story 1 - Consistent Task Management Across Interfaces (Priority: P1)

**Goal**: Make equivalent panel and assistant task operations share validation, persistence, and outcomes.

**Independent Test**: With two current members and a temporary database, create or update equivalent tasks through each service surface, read each through the other, and verify equivalent persisted fields and atomic rejection of invalid requests.

### Tests for User Story 1

- [X] T003 [P] [US1] Add paired integration cases for the US1 matrix subset expressible through both public adapters: SCH-01, SCH-02, and SCH-09 through SCH-12, CMP-01, UPD-01, UPD-02, and UPD-04. Compare normalized panel/assistant outcomes and verify rejected schedule mutations leave persisted task data unchanged in `tests/integration/test_assistant_actions.py`. Validate SCH-13 at the shared-backend level in `tests/unit/test_tasks_crud.py` because the existing assistant service contract does not expose an `until` input.
- [X] T004 [P] [US1] Add canonical-entrypoint tests for `pyscript.handle_request`, all eight existing named assistant services plus registration/authentication of `todo_skip_occurrence`, direct panel invocation of the reusable operations available in US1, missing/non-member callers, forged request identities, raw-ID redaction across currently implemented member/task/due/search/list/completion/history results, and explicit errors in `tests/unit/test_pyscript_entrypoint.py`. Successful skip-result parity and redaction are covered with the skip implementation in T015.

### Implementation for User Story 1

- [X] T005 [US1] Implement or extract shared create/update validation, schedule validation, and persistence operations with explicit database-path parameters in `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py` and `ha/horacio_tailored_components/todo_system_backend/todo_system/users_utils.py`.
- [X] T006 [US1] Consolidate the panel dispatcher and all eight existing direct top-level assistant service functions into `ha/pyscript/todo_services.py`, add a direct top-level `todo_skip_occurrence` service, preserve existing names/contracts, and pass authenticated context plus the resolved `todo_system.config.DB_PATH` explicitly to storage helpers.
- [X] T007 [US1] Ensure adapter errors preserve invalid/unauthorized outcomes and translate shared domain results without successful-empty fallbacks in `ha/pyscript/todo_services.py`.

**Checkpoint**: Both interfaces can create, update, and retrieve the same tasks, and invalid requests fail without partial writes.

## Phase 4: User Story 2 - Clear and Consistent Assignment (Priority: P1)

**Goal**: Support individual, shared, and unassigned tasks with readable assignment controls and correct personal due visibility.

**Independent Test**: With two current household members, create all three assignment scopes in the panel and verify readable labels and each member's due results through both interfaces.

### Tests for User Story 2

- [X] T008 [P] [US2] Add backend and paired panel/assistant cases for assignment matrix IDs AS-01 through AS-06 and assignment-related PRIV-01 results: current-member name resolution, shared scope applying to every member with readable names in `assignee_usernames`, individual visibility, shared visibility exactly once per member, unassigned omission, and unchanged state on invalid assignment in `tests/integration/test_assistant_actions.py`.
- [X] T009 [P] [US2] Add panel tests for current-member selection, all three assignment scopes, readable assignment labels, and shared-task presentation in `frontend/src/pages/CreateTask.test.tsx`, `frontend/src/components/DueList.test.tsx`, and `frontend/src/components/OccurrenceRow.test.tsx`.

### Implementation for User Story 2

- [X] T010 [US2] Implement current-member name resolution, individual/shared/unassigned persistence, and scope-aware personal due filtering in `ha/horacio_tailored_components/todo_system_backend/todo_system/users_utils.py` and `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py`.
- [X] T011 [US2] Update the task-creation form and Home Assistant connector to load current members, select an assignee by readable name, and submit individual/shared/unassigned scope in `frontend/src/pages/CreateTask.tsx` and `frontend/src/services/haConnector.ts`.
- [X] T012 [US2] Display assignment scope and clearly label shared tasks in due/task results in `frontend/src/pages/DueToday.tsx`, `frontend/src/components/DueList.tsx`, and `frontend/src/components/OccurrenceRow.tsx`.

**Checkpoint**: Individual work is visible only to its assignee, shared work appears once for each current member, and unassigned work remains manageable but is omitted from personal due lists.

## Phase 5: User Story 3 - Matching Scheduling, Completion, and Skip (Priority: P1)

**Goal**: Make due windows, recurrence progression, completion, explicit skip, attribution, and history consistent across both interfaces.

**Independent Test**: Against a temporary database, test single dates, inclusive intervals, every supported recurrence pattern, overdue-window retention, explicit skip/advancement, repeated completion, and readable history via both service surfaces.

### Tests for User Story 3

- [X] T013 [P] [US3] Add panel end-to-end journeys with two household-member contexts: verify individual/shared/unassigned visibility and shared completion attribution; leave a recurring occurrence overdue, skip it, and verify the next scheduled occurrence and readable state through the panel in `tests/e2e/due-today.spec.ts`.
- [X] T014 [P] [US3] Add recurrence tests for schedule matrix IDs SCH-03 through SCH-08 and SCH-14 through SCH-15: cover at least five successive eligible dates per supported pattern, exercise inclusive windows and `until`, keep an unresolved final occurrence actionable, stop generating beyond the cutoff, skip missing calendar dates/ordinals and empty periods, retain open overdue occurrences, and verify fixed/after-completion progression after resolution, including nearest-weekend examples and following-weekend ties, in `tests/unit/test_recurrence.py`.
- [X] T015 [P] [US3] Add paired integration cases for completion matrix IDs CMP-02 through CMP-04, skip IDs SKIP-01 through SKIP-11, history IDs HIST-01 through HIST-02, SCH-15 assistant `recurrence_until` parity, and their PRIV-01 results. Cover interval-wide closure, authenticated actor attribution, repeated/concurrent completion preserving the first record, in-window/overdue skip eligibility and rejection without mutation, skip progression and final-`until` behavior, assistant creation/update with an inclusive cutoff, omission preserving an existing cutoff, explicit cutoff clearing, readable/unknown history actors, and normalized cross-interface outcomes; add focused unit coverage in `tests/unit/test_complete_occurrence.py` and paired cases in `tests/integration/test_assistant_actions.py`.

### Implementation for User Story 3

- [X] T016 [US3] Implement recurrence-period grouping into inclusive occurrence windows, missing-date skips, inclusive end-date handling, and after-completion daily/weekend-window anchoring in `ha/horacio_tailored_components/todo_system_backend/todo_system/recurrence.py`.
- [X] T017 [US3] Update due retrieval and occurrence resolution so incomplete recurrence windows remain overdue without automatic expiry, only one unresolved occurrence is active, completion follows fixed/after-completion rules, explicit skip persists state/actor and advances fixed schedules past backlog or after-completion schedules from the skip date, and no occurrence is generated beyond inclusive `until` in `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py`.
- [X] T018 [US3] Make occurrence completion preserve the first timestamp and authenticated actor on repeat/race, and project history actors to readable member names or unknown for legacy records in `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py` and `ha/horacio_tailored_components/todo_system_backend/todo_system/users_utils.py`.
- [X] T019 [US3] Verify every storage call made by both service surfaces receives the resolved canonical database path, and add regression coverage using only temporary paths in `ha/pyscript/todo_services.py` and `tests/unit/test_pyscript_entrypoint.py`.
- [X] T020 [US3] Add the panel `skip_occurrence` action and user control plus the assistant `todo_skip_occurrence` tool/service definition, preserving authenticated caller context and showing the next scheduled date or that the recurrence has ended in `frontend/src/services/haConnector.ts`, the due-task UI, `ha/assistant_actions.yaml`, and the assistant contract.
- [X] T032 [US3] Add optional `recurrence_until` inputs to assistant task creation and update in `ha/pyscript/todo_services.py` and `ha/assistant_actions.yaml`, mapping the date into the shared recurrence rule and preserving existing calls: omission means no cutoff on create and leaves an existing cutoff unchanged on update; a blank value clears only the cutoff. Validate the date and schedule with shared backend rules, and update `specs/002-assistant-task-actions/contracts/assistant-actions.md`, `specs/003-shared-task-backend/contracts/shared-task-operations.md`, and `specs/003-shared-task-backend/quickstart.md`.

**Checkpoint**: Either interface observes the same open/overdue, completed, or skipped occurrence; missed recurrence windows persist until resolved, and explicit skip advances consistently.

## Phase 6: User Story 4 - Reusable Operations and Safe Evolution (Priority: P2)

**Goal**: Ensure all current capabilities use reusable domain operations and retire duplicate runtime modules only after compatibility and rollback are verified.

**Independent Test**: Confirm every assistant capability maps to a reusable backend operation callable directly from the panel adapter without assistant-only logic; verify deployment and rollback preserve the service contracts and database location.

### Tests for User Story 4

- [X] T021 [P] [US4] Add reusable-operation and paired integration coverage for deletion IDs DEL-01 through DEL-02, search/list IDs SRCH-01 through SRCH-04, and history ID HIST-03, including the related PRIV-01 search/list/history results. Prove member lookup, search/list, create, due retrieval, completion, skip, update, deletion, and history invoke reusable operations directly from the panel adapter and preserve explicit results/errors in `tests/unit/test_pyscript_entrypoint.py` and `tests/integration/test_assistant_actions.py`.
- [X] T022 [P] [US4] Update deployment assertions to require the single canonical service entrypoint/backend and reject legacy package copies or database-path changes in `tests/unit/test_assistant_actions.py`.

### Implementation for User Story 4

- [X] T023 [US4] Implement or complete reusable search/list, deletion, and history operations, including existing filters and bounded results, in `ha/horacio_tailored_components/todo_system_backend/todo_system/search_utils.py` and `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py`.
- [X] T024 [US4] Update `scripts/deploy_assistant_actions.sh` to deploy `ha/pyscript/todo_services.py`, the canonical backend, and existing assistant script definitions without deploying `ha/pyscript/assistant_actions.py` or copying `ha/pyscripts/`; include a staged backup, duplicate-provider disable/removal, verification, and rollback sequence that never changes the database.
- [X] T025 [US4] Migrate test imports and patches from `ha.pyscripts.*` to `todo_system` or the canonical service harness in `tests/unit/test_assistant_actions.py`, `tests/integration/test_assistant_actions.py`, `tests/unit/test_users.py`, and `tests/unit/test_tasks_crud.py`.
- [X] T026 [US4] After migrated callers and the panel plus all eight existing assistant service compatibility tests and the skip-service test pass, remove the duplicate `ha/pyscript/assistant_actions.py` entrypoint and the obsolete source package `ha/pyscripts/`.
- [X] T027 [US4] Update `README.md`, `docs/deployment.md`, and `specs/002-assistant-task-actions/quickstart.md` to document the sole Pyscript entrypoint, the eight preserved assistant services plus `todo_skip_occurrence`, canonical backend and configured database path, staged cleanup, service verification, and rollback; mark the superseded architecture in `specs/002-assistant-task-actions/plan.md` while retaining its historical task record.
- [X] T033 [US4] Unify deployment into `scripts/deploy_to_ha.sh` with `--all` (default), `--backend-only`, `--assistant-only`, `--frontend-only`, and `--rollback <remote_backup_dir>` (including `/config/www/todo-system/` backup/restore); remove `scripts/deploy_assistant_actions.sh`, `scripts/deploy_todo_services.sh`, and `scripts/deploy_to_ha.ps1`; update deployment tests in `tests/unit/test_assistant_actions.py`; and fix the documented production SQLite path to `/config/horacio_tailored_components/todo_system_backend/data/todo.sqlite` in `specs/003-shared-task-backend/plan.md`, `docs/deployment.md`, and `specs/002-assistant-task-actions/quickstart.md`.

**Checkpoint**: The canonical service file provides the complete public surface, all tests/deploy references use the shared backend, and the legacy package can be retired with rollback available.

## Phase 7: User Story 5 - Operational Visibility (Priority: P2)

**Goal**: Expose safe service readiness and bounded metrics, emit structured identity-free logs, and alert on critical failures using Home Assistant-native mechanisms.

**Independent Test**: With a temporary database and mocked notification service, verify the status action fails closed when membership cannot be checked, returns readiness/metrics only after member verification, and handles redaction, critical alerts, and notification-delivery failures explicitly.

### Tests for User Story 5

- [X] T028 [P] [US5] Add tests for `get_operational_status` readiness against the explicit temporary database path, fail-closed membership verification with missing-database non-creation and no status payload, fixed per-surface operation labels, trailing-five-minute request/error counts and rate, mean/max latency and requests-per-minute formulas, identity-free structured logs, critical versus expected-error alerting, five-minute per-category alert deduplication, and notification-delivery failure preserving the original error in `tests/unit/test_pyscript_entrypoint.py`.

### Implementation for User Story 5

- [X] T029 [US5] Add the authenticated read-only `get_operational_status` action to the existing dispatcher, and instrument panel and assistant operations with bounded process-local metrics, structured identity-free logs, and critical-failure notifications through the configured Home Assistant notification service in `ha/pyscript/todo_services.py`.
- [X] T030 [P] [US5] Document the status action, metric window/reset behavior, redaction rules, critical-alert behavior, and notification-service deployment prerequisite in `specs/003-shared-task-backend/contracts/shared-task-operations.md` and `specs/003-shared-task-backend/quickstart.md`.

**Checkpoint**: Readiness is checked without creating or modifying a database; status and logs reveal no household data; critical failures alert, while expected validation/authorization errors do not.

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Run focused verification after all story changes.

- [X] T031 Run the focused backend, entrypoint, integration, and panel test suites plus the two-member shared-task and recurrence-skip Playwright journeys and deployment validation documented in `specs/003-shared-task-backend/quickstart.md`; confirm every case ID in the `spec.md` cross-interface matrix passes, tests use temporary databases, operational status/alerting checks pass, and no legacy runtime imports or duplicate service providers remain.

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies; caller, contract, and notification-target inventory precedes implementation and retirement.
- **Foundational (Phase 2)**: Depends on setup; isolated service testing and notification mocking block all user-story validation.
- **US1 (Phase 3)**: Depends on Phase 2; establishes the canonical service surface and cross-interface task behavior.
- **US2 (Phase 4)**: Depends on Phase 2; assignment backend/UI work can proceed independently, while paired adapter acceptance uses the US1 service surface.
- **US3 (Phase 5)**: Recurrence and completion domain work depends on Phase 2 and can proceed separately; the two-member panel journey integrates US1, US2, and US3 behavior.
- **US4 (Phase 6)**: Operation coverage may proceed after Phase 2; duplicate-provider/package retirement depends on US1–US3 compatibility and rollback preparation.
- **US5 (Phase 7)**: Depends on Phase 2 and the canonical dispatcher from US1; final validation depends on both service surfaces being present.
- **Polish (Phase 8)**: Depends on all selected stories and final compatibility/deployment changes.

### User Story Dependencies

- **US1 (P1)**: Starts after Phase 2; establishes consistent task behavior and the canonical service surface.
- **US2 (P1)**: Starts after Phase 2; assignment work can proceed independently, with paired-service acceptance using the US1 service surface.
- **US3 (P1)**: Domain recurrence/completion/skip work starts after Phase 2; the end-to-end panel acceptance depends on assignment UI from US2 and service behavior from US1.
- **US4 (P2)**: Reusable-operation coverage may proceed after Phase 2; legacy package and duplicate provider retirement must wait for US1–US3 compatibility tests and rollback readiness.
- **US5 (P2)**: Operational implementation uses the US1 canonical entrypoint and must be verified with isolated storage and mocked notifications.

### Within Each User Story

- Write and run the story tests before implementation; verify the new cases fail for the missing behavior.
- Complete backend domain operations before dependent adapter/UI integration.
- In US3, implement T032 only after T015's assistant `recurrence_until` parity tests and T020, because T020 and T032 modify the assistant action YAML and contract files.
- Do not retire legacy callers, entrypoints, or packages until service compatibility and rollback readiness have been verified.
- Implement and validate the operational contract against a temporary database before enabling the configured notification service in a deployment.

## Parallel Opportunities

- T003 and T004 can be authored in parallel because they target separate integration and unit test files.
- In US2, T008 and T009 can be authored in parallel; UI implementation follows the assignment behavior and connector contract.
- In US3, T013, T014, and T015 can be authored in parallel because the end-to-end, recurrence, and integration tests target separate files; T017 depends on the window semantics from T016. T032 follows T015 and T020; it must not run in parallel with T020 because both modify the assistant action YAML and contract.
- In US4, T021 and T022 can be authored in parallel. Documentation task T027 can proceed alongside T024 after the staged deployment sequence is agreed, but T025 must wait for migrated callers and verified compatibility.
- In US5, T028 and T030 can be authored in parallel because tests and documentation target separate files; T029 follows the test contract.

## Parallel Example: User Story 1

```text
Task T003: Add paired operation integration tests in tests/integration/test_assistant_actions.py
Task T004: Add service contract, identity, direct-panel-call, and privacy tests in tests/unit/test_pyscript_entrypoint.py
```

## Parallel Example: User Story 3

```text
Task T013: Add the two-member panel journey in tests/e2e/due-today.spec.ts
Task T014: Add recurrence-window tests in tests/unit/test_recurrence.py
Task T015: Add completion/skip/history tests in tests/unit/test_complete_occurrence.py and tests/integration/test_assistant_actions.py
```

## Implementation Strategy

### MVP First (User Story 1)

1. Complete the caller/contract inventory and isolated service fixture.
2. Implement US1's paired tests, shared create/update behavior, and canonical service entrypoint.
3. Validate cross-interface task persistence and atomic errors using a temporary database.
4. **STOP and validate** the independently testable US1 slice before expanding to assignment and recurrence.

### Incremental Delivery

1. Complete setup and foundational test isolation.
2. Deliver US1 for core cross-interface consistency.
3. Deliver US2 for assignment selection, scope display, and due visibility.
4. Deliver US3 for non-expiring recurrence windows, overdue completion, explicit skip, readable history, and the two-member panel completion/skip journeys.
5. Deliver US4 reusable-operation coverage and only then staged duplicate-provider/package retirement and documentation.
6. Deliver US5 status, bounded metrics, structured logs, and critical-failure alerts through Home Assistant.
7. Run the focused quickstart checks and relevant browser journeys before completion.

## Notes

- `[P]` indicates tasks that can proceed concurrently without editing the same files or depending on incomplete tasks.
- User-story labels map directly to the stories in `specs/003-shared-task-backend/spec.md`.
- Use only temporary SQLite databases for tests. Never inspect, migrate, move, copy, recreate, or mutate the configured production database.
