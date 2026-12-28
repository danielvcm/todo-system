# Tasks: Household Chore Tracker

**Input**: Reviewed `spec.md`, `plan.md`, `data-model.md`, `contracts/services.md`, `research.md`, and `quickstart.md`

**Prerequisites**: Feature 001 reviewed design artifacts

**Tests**: This task list includes focused backend, frontend, integration, and Playwright tests because the reviewed plan makes test-first and automated QA mandatory.

**Organization**: Tasks are grouped by user story so each increment can be implemented and validated independently.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Preserve the deployed source layout and establish reviewable baselines.

- [ ] T001 Verify the deployed Pyscript entry point remains in `ha/pyscript/todo_services.py` and the recovered backend remains in `ha/horacio_tailored_components/todo_system_backend/todo_system/`.
- [ ] T002 Verify `scripts/deploy_todo_services.sh`, `scripts/deploy_to_ha.sh`, and `scripts/deploy_assistant_actions.sh` preserve the configured database path and do not copy, recreate, or migrate the production database.
- [ ] T003 [P] Audit existing frontend package scripts in `package.json` and `frontend/package.json`; add or reuse only scripts needed for focused unit, build, and Playwright validation.
- [ ] T004 [P] Audit existing backend test fixtures and database helpers in `tests/unit/`, `tests/integration/`, and `ha/horacio_tailored_components/todo_system_backend/todo_system/todo_db.py`; require a separate temporary SQLite path for every database-dependent test.
- [ ] T005 [P] Confirm `todo_system.config.DB_PATH` and any `TODO_DB_PATH` override are authoritative; document the test-only override in `specs/001-household-chore-tracker/quickstart.md`.

**Checkpoint**: Repository paths, database ownership, and test commands are understood before behavior changes.

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Establish the reviewed service and recurrence contract shared by every story.

**CRITICAL**: No user-story work should begin until this phase completes.

- [ ] T006 Replace the unsupported event/request transport in `frontend/src/services/haConnector.ts` with `pyscript.handle_request` using `{ action, params }`, consume direct results, and reject call failures.
- [ ] T007 Extend the action union and direct-result types in `frontend/src/services/haConnector.ts` for `list_due`, `create_task`, `update_task`, `delete_task`, `complete_occurrence`, `get_task_history`, `list_tasks`, `list_users`, and `create_user`.
- [ ] T008 Update `ha/pyscript/todo_services.py` to dispatch `handle_request` operations using explicit resolved database paths and direct action results; preserve Pyscript domain `pyscript`.
- [ ] T009 [P] Add a canonical recurrence JSON validator/parser in `ha/horacio_tailored_components/todo_system_backend/todo_system/recurrence.py` for `daily`, `weekly`, `monthly`, positive `interval`, `byweekday`, `bymonthday`, `bysetpos`, `mode`, and inclusive `until`.
- [ ] T010 [P] Add schedule validation helpers in `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py` that enforce exactly one schedule form: `due_date`, inclusive interval, recurrence, or no schedule.
- [ ] T011 [P] Update `frontend/src/pages/CreateTask.tsx` and `frontend/src/services/haConnector.ts` to use JSON-object `recurrence_rule` payloads while serializing only in the backend against the existing SQLite text field.
- [ ] T012 [P] Update `specs/001-household-chore-tracker/contracts/services.md` with final direct-result shapes for `list_tasks`, history date filters, eligible completion, and schedule validation.
- [ ] T013 [P] Update `specs/001-household-chore-tracker/data-model.md` if implementation findings alter task, occurrence, recurrence, or history behavior; do not add a database migration or new production column.

**Checkpoint**: Direct Pyscript transport, schedule validation, recurrence parsing, and temporary-database conventions are established.

## Phase 3: User Story 1 - Due Today (Priority: P1) MVP

**Goal**: Show exactly the task occurrences applicable to the selected household-local date.

**Independent Test**: Seed a single-date task, an inclusive interval, a recurring task, and an unrelated task; verify only eligible occurrences render on the chosen date.

### Tests for User Story 1

- [ ] T014 [P] [US1] Add Vitest regressions in `frontend/src/components/DueList.test.tsx` for direct `pyscript.handle_request` `list_due` results, loading/empty/error states, and rejected-call handling.
- [ ] T015 [P] [US1] Add a Playwright journey in `tests/e2e/due-today.spec.ts` with a browser-side HA service mock that returns only one-time, interval, and recurring occurrences eligible for the selected date.
- [ ] T016 [P] [US1] Add temporary-database backend tests in `tests/unit/test_list_due.py` for explicit due dates, inclusive interval boundaries, recurrence matches, deduplication, and unrelated tasks.
- [ ] T017 [P] [US1] Add integration coverage in `tests/integration/test_assistant_actions.py` or a focused task integration test that creates a task through `handle_request` and then reads it through `list_due` using an isolated database path.

### Implementation for User Story 1

- [ ] T018 [US1] Update `frontend/src/pages/DueToday.tsx` and `frontend/src/components/DueList.tsx` to use one household-local `YYYY-MM-DD` date, call `list_due` with it, and avoid UTC `toISOString()` date shifts.
- [ ] T019 [US1] Update `frontend/src/components/DueList.tsx` to consume direct `{ date, occurrences }` results and deduplicate `(task_id, due_date)` items defensively.
- [ ] T020 [US1] Update `frontend/src/components/OccurrenceRow.tsx` to show assignee, task details, recurrence context, and a completion action for eligible occurrences.
- [ ] T021 [US1] Correct `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py:list_due` to select explicit dates, inclusive intervals, and recurrence matches against the requested date without duplicate task/date pairs.
- [ ] T022 [US1] Persist and return occurrence completion metadata in `occurrences` for an eligible date while retaining `occurrence_id: null` for implicitly computed open occurrences.
- [ ] T023 [US1] Run the focused User Story 1 frontend/backend tests and stop if date selection or applicable-task filtering remains inaccurate.

**Checkpoint**: Due Today independently returns only eligible occurrences for the selected household-local date.

## Phase 4: User Story 2 - Create Recurrent Task (Priority: P1)

**Goal**: Create supported recurring tasks once, persist canonical rules, and return to Due Today predictably.

**Independent Test**: Create a weekly Monday task and verify future Mondays are generated and today appears when Monday matches.

### Tests for User Story 2

- [ ] T024 [P] [US2] Add Vitest regressions in `frontend/src/pages/CreateTask.test.tsx` for recurring-rule form state, nested `params.task` submission, successful refresh/navigation, and Back/Cancel side-effect-free navigation.
- [ ] T025 [P] [US2] Add Playwright coverage in `tests/e2e/due-today.spec.ts` for a stateful browser-side create/list round trip and exactly one `create_task` call.
- [ ] T026 [P] [US2] Add recurrence unit tests in `tests/unit/test_recurrence.py` for daily, weekly weekday, monthly day, monthly weekday-of-month, custom N-day, custom N-week, and custom N-month rules.
- [ ] T027 [P] [US2] Extend `tests/unit/test_recurrence.py` for `fixed_interval` independence from completion, `after_completion` completion-relative behavior, inclusive `until`, short-month skips, missing ordinal skips, and duplicate elimination.
- [ ] T028 [P] [US2] Extend `tests/unit/test_tasks_crud.py` for JSON-object recurrence persistence, legacy `interval_days` readability, schedule conflicts, invalid rules, and exactly-one database row.

### Implementation for User Story 2

- [ ] T029 [US2] Implement daily recurrence expansion in `ha/horacio_tailored_components/todo_system_backend/todo_system/recurrence.py`, preserving legacy `interval_days` fixed intervals.
- [ ] T030 [US2] Implement Monday-based weekly recurrence with ISO `byweekday` selectors and inclusive `until` in `ha/horacio_tailored_components/todo_system_backend/todo_system/recurrence.py`.
- [ ] T031 [US2] Implement monthly `bymonthday` and monthly `byweekday` plus `bysetpos` expansion in `ha/horacio_tailored_components/todo_system_backend/todo_system/recurrence.py`, skipping absent dates rather than clamping.
- [ ] T032 [US2] Implement custom N-day, N-week, and N-month fixed and completion-relative modes in `ha/horacio_tailored_components/todo_system_backend/todo_system/recurrence.py`.
- [ ] T033 [US2] Serialize canonical recurrence JSON objects in `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py:create_task` and return the documented object shape to callers.
- [ ] T034 [US2] Add recurrence controls and validation to `frontend/src/pages/CreateTask.tsx` for daily, weekday, monthly day, monthly weekday-of-month, custom intervals, mode, and inclusive until.
- [ ] T035 [US2] Prevent duplicate submissions in `frontend/src/pages/CreateTask.tsx`, use Back/Cancel router navigation to `/` without persistence, and refresh or navigate predictably after success.
- [ ] T036 [US2] Verify `ha/pyscript/todo_services.py` routes `params.task` to `todo_system.tasks_utils.create_task` and returns the direct created-task result.
- [ ] T037 [US2] Run the focused recurrence, task CRUD, frontend, and Playwright tests and correct only failures that leave recurrence unsupported or task creation unreliable.

**Checkpoint**: Supported recurrence types persist once and generate accurate future occurrences; Back/Cancel have no side effects.

## Phase 5: User Story 3 - Flexible Due Interval (Priority: P2)

**Goal**: Let a task be open for every date in an inclusive due interval.

**Independent Test**: Create a task from 2026-06-14 through 2026-06-17 and verify it is visible and completable on each inclusive date.

### Tests for User Story 3

- [ ] T038 [P] [US3] Add Vitest coverage in `frontend/src/pages/CreateTask.test.tsx` for interval entry, start/end validation, exactly-one schedule selection, and rejected submission of conflicting schedules.
- [ ] T039 [P] [US3] Add temporary-database tests in `tests/unit/test_intervals.py` for inclusive lower/upper boundaries, invalid ranges, interval completion, and interval exclusion outside the range.
- [ ] T040 [P] [US3] Add Playwright coverage in `tests/e2e/due-today.spec.ts` for an interval task appearing on each inclusive date and absent before/after the interval.

### Implementation for User Story 3

- [ ] T041 [US3] Add interval-specific start/end fields and mutually exclusive schedule controls to `frontend/src/pages/CreateTask.tsx`.
- [ ] T042 [US3] Validate interval ordering and schedule exclusivity in `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py:create_task` and `update_task`.
- [ ] T043 [US3] Ensure `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py:list_due` applies the interval on household-local dates inclusively and deduplicates an interval/recurrence overlap.
- [ ] T044 [US3] Run the interval frontend, backend, and Playwright tests; verify completion on an eligible interval date and rejection outside the interval.

**Checkpoint**: Due intervals are mutually exclusive with other schedules and open on every inclusive date.

## Phase 6: User Story 4 - Task Completion, History, and Filtering (Priority: P2)

**Goal**: Add task discovery, details/history, eligible completion, and assignee/date/recurrence filtering.

**Independent Test**: Filter the task list, open task details, complete an eligible occurrence, and verify the persisted completion is paginated in history.

### Tests for User Story 4

- [ ] T045 [P] [US4] Add Vitest coverage for a task-list route and direct `list_tasks` response in `frontend/src/pages/` and `frontend/src/components/`.
- [ ] T046 [P] [US4] Add task-detail/history frontend unit coverage for task details, pagination, `from_date`/`to_date` filters, and completion refresh.
- [ ] T047 [P] [US4] Add temporary-database tests in `tests/unit/test_complete_occurrence.py` for eligible one-time, interval, fixed recurrence, and completion-relative recurrence dates plus rejected ineligible dates.
- [ ] T048 [P] [US4] Add history and task-list backend tests in `tests/unit/test_tasks_crud.py` for pagination, inclusive completion-date bounds, assignee filtering, date applicability, and recurrence filtering.
- [ ] T049 [P] [US4] Add Playwright journeys in `tests/e2e/due-today.spec.ts` for task-list filtering, details/history navigation, and completion with a direct service mock.

### Implementation for User Story 4

- [ ] T050 [US4] Add `list_tasks` to `ha/pyscript/todo_services.py` and `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py` with assignee, applicable date, recurrence, limit, and offset filters.
- [ ] T051 [US4] Extend `get_task_history` in `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py` and `ha/pyscript/todo_services.py` with inclusive `from_date` and `to_date` filters while preserving pagination.
- [ ] T052 [US4] Add a strict eligible-date check to `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py:complete_occurrence` so arbitrary task/date pairs are rejected.
- [ ] T053 [US4] Extend `pyscript.handle_request` in `ha/pyscript/todo_services.py` to pass `task_id`, eligible date, history bounds, and task-list filters to the backend explicitly.
- [ ] T054 [US4] Add `/tasks` and `/tasks/:taskId` routes in `frontend/src/App.tsx` with navigation from Due Today and task creation.
- [ ] T055 [US4] Add task-list UI in `frontend/src/pages/` for assignee, applicable date, and recurring/non-recurring filters with pagination.
- [ ] T056 [US4] Add task-detail/history UI in `frontend/src/pages/` for task details, assignee, schedule, inclusive history date filters, pagination, and eligible occurrence completion.
- [ ] T057 [US4] Run task-list, history, completion, and Playwright tests using temporary databases and browser mocks; stop if an ineligible completion or history contract is not verified.

**Checkpoint**: Users can discover tasks, inspect history, filter records, and complete only eligible occurrences.

## Phase 7: User Story 5 - Household Identity, Permissions, and Theme (Priority: P2)

**Goal**: Enforce synchronized household membership/assignment boundaries and preserve the active Home Assistant theme.

**Independent Test**: A synchronized household member can view, complete, and assign to any current member; unknown/non-member assignment is rejected; light and dark theme routes remain readable.

### Tests for User Story 5

- [ ] T058 [P] [US5] Add backend tests in `tests/unit/test_users.py` for household user synchronization, lookup, assignment to current members, and rejection of unknown assignees.
- [ ] T059 [P] [US5] Add frontend tests for `list_users`, assignee selection, and rejection of service-call failures in `frontend/src/pages/CreateTask.test.tsx` and task-list/detail tests.
- [ ] T060 [P] [US5] Add Playwright theme and navigation coverage in `tests/e2e/due-today.spec.ts` for light/dark Home Assistant CSS variables across Due Today, create, list, and detail routes.

### Implementation for User Story 5

- [ ] T061 [US5] Verify `ha/pyscript/todo_services.py` synchronizes authenticated Home Assistant users through `sync_users_from_ha` and exposes current members through `list_users`.
- [ ] T062 [US5] Enforce assignee membership in `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py:create_task` and `update_task`; reject assignments to unknown/non-member IDs.
- [ ] T063 [US5] Preserve any authenticated caller context needed for view/complete authorization in `ha/pyscript/todo_services.py`; allow every synchronized household member to view and complete household tasks without roles.
- [ ] T064 [US5] Add assignee population and selection to `frontend/src/pages/CreateTask.tsx` and task filtering/detail UI using `list_users`.
- [ ] T065 [US5] Update `frontend/src/styles/ha-theme.css` to use Home Assistant light/dark CSS variables for surfaces, text, dividers, inputs, success/error states, and primary actions.
- [ ] T066 [US5] Remove fixed page/card colors that conceal dark mode from `frontend/src/styles/ha-theme.css` and verify navigation is consistent in `frontend/src/App.tsx`.
- [ ] T067 [US5] Run the permissions, theme, and route-focused frontend/unit/Playwright suites; verify no fixed fallback colors override active theme tokens.

**Checkpoint**: Household permissions are enforced in the backend and every route follows the active Home Assistant theme.

## Phase 8: Cross-Cutting Documentation and Validation

**Purpose**: Finish contract alignment, deployment verification, and local release checks.

- [ ] T068 [P] Update `specs/001-household-chore-tracker/contracts/services.md` to match verified implemented actions and remove "planned" or "not implemented" wording.
- [ ] T069 [P] Update `specs/001-household-chore-tracker/data-model.md` and `specs/001-household-chore-tracker/quickstart.md` with verified recurrence and encrypted-storage procedures.
- [ ] T070 [P] Add the required production encryption-at-rest verification checklist and restricted database-permission check to `specs/001-household-chore-tracker/quickstart.md`.
- [ ] T071 [P] Update `playwright.config.ts` to use a platform-independent Vite command that starts `frontend` on Linux and Windows.
- [ ] T072 [P] Run `npm --prefix frontend test -- --run` and resolve only regressions in Due Today, create, recurrence, task list/detail/history, completion, or theme behavior.
- [ ] T073 [P] Run `npm --prefix frontend run build` and verify all 001 routes compile.
- [ ] T074 [P] Run `python3 -m pytest tests/unit/test_list_due.py tests/unit/test_tasks_crud.py tests/unit/test_intervals.py tests/unit/test_recurrence.py tests/unit/test_complete_occurrence.py tests/unit/test_users.py` with temporary databases.
- [ ] T075 [P] Run `npm run test:e2e` with the local browser-side Home Assistant mock and confirm the critical user journeys require no live Home Assistant instance.
- [ ] T076 Perform an optional deployed HA smoke test only with a dedicated test user and clearly marked test tasks; verify direct service calls and cleanup all test data.

**Checkpoint**: 001 contracts, code, tests, deployment notes, and optional live validation are consistent.

## Dependencies and Execution Order

- Phase 1 setup and Phase 2 foundational work must complete before story implementation.
- T006-T013 are shared prerequisites for all user stories.
- US1 (T014-T023) is the MVP and should be validated independently before further frontend expansion.
- US2 (T024-T037) and US3 (T038-T044) depend on the recurrence/schedule foundation but can proceed in parallel after foundational work.
- US4 (T045-T057) depends on US1 completion eligibility and the shared direct service transport.
- US5 (T058-T067) depends on `list_users` and route infrastructure, and can proceed in parallel with final documentation once its base UI exists.
- T068-T076 are final cross-cutting validation tasks.

## Parallel Opportunities

- T001-T005 setup and audit tasks can run concurrently across source layout, scripts, and tests.
- T009-T013 recurrence, schedule, and contract tasks touch separate files and can proceed in parallel.
- T014-T017, T024-T028, T038-T040, T045-T049, and T058-T060 test each story independently and can be authored in parallel.
- US2 recurrence implementation (T029-T32) can proceed in parallel with CreateTask form work (T034-T35) after T009-T11.
- US4 backend additions (T050-T53) and frontend routes/components (T54-T56) can proceed in parallel after their contract is fixed.
- US5 permissions (T061-T64) and theme work (T65-T67) can proceed in parallel.

## Parallel Example: User Story 1

```text
T014 frontend DueList Vitest regression
T015 Playwright Due Today journey
T016 backend temporary-database due-list tests
T017 integration create-then-list_due test
```

## Implementation Strategy

### MVP First (User Story 1)

1. Complete Phase 1 setup and Phase 2 foundational work.
2. Complete Phase 3 User Story 1.
3. Stop and validate T014-T023 independently.
4. Deploy/demo only the accurate Due Today MVP.

### Incremental Delivery

1. Deliver Due Today as the P1 MVP.
2. Add recurring task creation and recurrence modes.
3. Add inclusive due intervals.
4. Add task list, detail/history, filtering, and eligible completion.
5. Finish household permissions and theme behavior.
6. Complete contract, documentation, and local validation.

### Parallel Team Strategy

1. One developer completes foundational transport and schedule validation.
2. Developer A implements and verifies User Story 1.
3. Developer B implements recurrence and User Story 2.
4. Developer C implements intervals and User Story 3.
5. Developer D implements task discovery/completion/history and User Story 4.
6. A final pass completes household identity/theme work and cross-cutting validation.

## Notes

- [P] tasks = different files or independent workstreams with no dependency on an incomplete task.
- [US1] through [US5] labels are required only in user-story phases.
- Setup and polish tasks have no [US] label.
- Every task description uses exact repository paths and the strict checklist format.
- Keep `todo_system.config.DB_PATH` authoritative; never run migrations or tests against a production database.
