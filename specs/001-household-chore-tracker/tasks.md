# Tasks: Household Chore Tracker

**Input**: Updated design documents in `specs/001-household-chore-tracker/`

**Prerequisites**: `plan.md`, `spec.md`, `data-model.md`,
`contracts/services.md`, `research.md`, and `quickstart.md`

**Progress**: T001-T017 are complete and remain checked. Tasks completed by
[Feature 003](../003-shared-task-backend/spec.md) are marked `[X]` with
`[Done in 003]` so `/speckit-implement` does not redo or undo them. Remaining
unchecked tasks cover only the unfinished Feature 001 UI/routing/theme work
and final verification.

**Tests**: Focused automated tests are required by the project constitution
and the updated implementation plan. All database tests use isolated
temporary SQLite files and pass their paths explicitly.

**Organization**: Remaining work is grouped by the four user stories in
`spec.md`. Foundational migration and caller identity work must precede the
stories.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Preserve the repository and database conventions established by
the completed setup work.

- [X] T001 Verify the deployed Pyscript entry point remains in `ha/pyscript/todo_services.py` and the recovered backend remains in `ha/horacio_tailored_components/todo_system_backend/todo_system/`.
- [X] T002 Verify deployment preserves the configured database path and does not copy, recreate, or migrate the production database. *(Note: legacy `scripts/deploy_todo_services.sh` and `scripts/deploy_assistant_actions.sh` were unified into `scripts/deploy_to_ha.sh` in Feature 003 T033.)*
- [X] T003 [P] Audit existing frontend package scripts in `package.json` and `frontend/package.json`; add or reuse only scripts needed for focused unit, build, and Playwright validation.
- [X] T004 [P] Audit existing backend test fixtures and database helpers in `tests/unit/`, `tests/integration/`, and `ha/horacio_tailored_components/todo_system_backend/todo_system/todo_db.py`; require a separate temporary SQLite path for every database-dependent test.
- [X] T005 [P] Confirm `todo_system.config.DB_PATH` and any `TODO_DB_PATH` override are authoritative; document the test-only override in `specs/001-household-chore-tracker/quickstart.md`.

**Checkpoint**: Repository paths, database ownership, and test commands are
understood before behavior changes.

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Keep the completed transport foundation and add the schema and
authenticated caller context required by every story.

- [X] T006 Replace the unsupported event/request transport in `frontend/src/services/haConnector.ts` with `pyscript.handle_request` using `{ action, params }`, consume direct results, and reject call failures.
- [X] T007 Extend the action union and direct-result types in `frontend/src/services/haConnector.ts` for `list_due`, `create_task`, `update_task`, `delete_task`, `complete_occurrence`, `get_task_history`, `list_tasks`, `list_users`, and `create_user`. *(Note: `create_user` was subsequently removed from backend dispatch in Feature 003 `T035`; stale frontend types are removed in `T056`.)*
- [X] T008 Update `ha/pyscript/todo_services.py` to dispatch `handle_request` operations using explicit resolved database paths and direct action results; preserve Pyscript domain `pyscript`.
- [X] T009 [P] Add a canonical recurrence JSON validator/parser in `ha/horacio_tailored_components/todo_system_backend/todo_system/recurrence.py` for `daily`, `weekly`, `monthly`, positive `interval`, `byweekday`, `bymonthday`, `bysetpos`, `mode`, and inclusive `until` (per `data-model.md`: `tasks.recurrence_rule`).
- [X] T010 [P] Add schedule validation helpers in `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py` that enforce exactly one schedule form: `due_date`, inclusive interval, recurrence, or no schedule (per `data-model.md`: `tasks.due_date`, `tasks.start_due_date`, `tasks.end_due_date`).
- [X] T011 [P] Update `frontend/src/pages/CreateTask.tsx` and `frontend/src/services/haConnector.ts` to use JSON-object `recurrence_rule` payloads while serializing only in the backend against the existing SQLite text field.
- [X] T012 [P] Update `specs/001-household-chore-tracker/contracts/services.md` with final direct-result shapes for `list_tasks`, history date filters, eligible completion, and schedule validation.
- [X] T013 [P] Update `specs/001-household-chore-tracker/data-model.md` to distinguish canonical recurrence validation/storage from pending occurrence expansion; no production schema change is required.
- [X] T014 [P] Add temporary-database migration regression cases in `tests/unit/test_tasks_crud.py` for preserving existing task/occurrence rows, backfilling assigned rows as `individual`, null-assignee rows as `unassigned`, and leaving historical completion actors null.
- [X] T015 Align the schema migrations in `ha/horacio_tailored_components/todo_system_backend/todo_system/todo_db.py`, then add the completion-actor column without touching the configured production database (per `data-model.md`: `tasks.assignment_scope`, `tasks.assignee_ha_user_id`, `occurrences.completed_by_ha_user_id`, `meta.key`). *(Note: legacy `ha/pyscripts/todo_db.py` was retired in Feature 003 T026.)*
- [X] T016 [P] Add `handle_request` context tests in `tests/unit/test_pyscript_entrypoint.py` for missing, unknown, and synchronized Home Assistant users, and verify a caller ID in request params is never trusted.
- [X] T017 Enforce synchronized-member identity before every user-facing action in `ha/pyscript/todo_services.py`; derive it only from Pyscript's injected service context, reject missing/non-member callers, pass the resolved caller ID explicitly to backend operations, and keep user synchronization as the source of membership (per `data-model.md`: `users.ha_user_id`).

**Checkpoint**: The schema migration is verified against temporary databases,
and every panel action requires an authenticated synchronized household member.

## Phase 3: User Story 1 - Due Today (Priority: P1) MVP

**Goal**: Show only open occurrences applicable to the household-local date
(including overdue one-time, due interval, and recurring items), with personal
assignment visibility and canonical fixed recurrence.

**Independent Test**: With two household members and a temporary database,
query a selected date containing a single-date task, an interval task,
matching and non-matching recurrence tasks, an uncompleted overdue
one-time/interval task, individual/shared/unassigned assignments, and an
unrelated task. Verify the exact deduplicated personal result for each member.

- [X] T018 [P] [US1] [Done in 003] Add isolated backend cases in `tests/unit/test_list_due.py` for one-time dates, inclusive interval boundaries, canonical fixed recurrence matches, non-matches, and task/date deduplication.
- [X] T019 [P] [US1] [Done in 003] Add frontend regressions in `frontend/src/components/DueList.test.tsx` for the requested household-local date, direct `list_due` results, loading/empty/error states, and rejected service calls.
- [X] T020 [US1] [Done in 003] Implement canonical fixed recurrence expansion in `ha/horacio_tailored_components/todo_system_backend/todo_system/recurrence.py` for daily, ISO-weekday weekly, monthly day, and monthly weekday-of-month rules; honor inclusive `until`, **clamp** absent monthly dates/ordinals (Feature 003 rule), group period windows `[earliest, latest]`, deduplicate results, and retain legacy `interval_days`.
- [X] T021 [US1] [Done in 003] Update `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py:list_due` to return only open eligible task/date pairs (retaining overdue recurring occurrences until completed or skipped), filter individual tasks to the caller and shared tasks to all members, omit unassigned tasks, and avoid exposing HA IDs (per `data-model.md`: `tasks.assignment_scope`, `occurrences.data`).
- [X] T022 [US1] [Done in 003] Update `frontend/src/pages/DueToday.tsx`, `frontend/src/components/DueList.tsx`, and `frontend/src/components/OccurrenceRow.tsx` to use a household-local `YYYY-MM-DD` date and render the direct response with readable assignment, shared labels, skip control, and recurrence details.
- [X] T023 [US1] [Done in 003] Add a browser-mocked Due Today journey in `tests/e2e/due-today.spec.ts` that verifies date selection, individual/shared/unassigned visibility, recurrence, skip, and one displayed row per applicable task.
- [X] T053 [US1] Extend `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py:list_due` to include uncompleted overdue one-time tasks (`tasks.due_date < date`, emitting original `tasks.due_date`) and uncompleted overdue due interval tasks (`tasks.end_due_date < date`, no completion in window, emitting original `tasks.end_due_date`), retaining personal visibility rules, and verify/extend `complete_occurrence` so overdue one-time/interval completions preserve original `due_date`/`end_due_date` and close the interval window across `date > end_due_date` (per `data-model.md`: `tasks.due_date`, `tasks.start_due_date`, `tasks.end_due_date`, `tasks.assignment_scope`).
- [X] T054 [P] [US1] Add unit/integration regressions in `tests/unit/test_list_due.py` and `tests/unit/test_intervals.py` covering overdue one-time tasks, overdue uncompleted due intervals, completed intervals not reappearing as overdue, completing an overdue one-time/interval task once (recording original `due_date`/`end_due_date`), and personal visibility of overdue tasks.
- [X] T055 [US1] Update `frontend/src/components/OccurrenceRow.tsx` and `frontend/src/components/DueList.tsx` (with tests in `frontend/src/components/DueList.test.tsx` and `tests/e2e/due-today.spec.ts`) to clearly badge overdue one-time, interval, and recurring items with their original due date/window.

**Checkpoint**: Due Today returns and renders the exact open occurrences for
the authenticated member and selected household-local date.

## Phase 4: User Story 2 - Create Recurrent Task (Priority: P1)

**Goal**: Create recurring tasks using the canonical JSON format, including
fixed and completion-relative custom intervals, without duplicate submission.

**Independent Test**: Create representative daily, weekly, monthly, and
custom interval rules; verify the stored rule and successive generated dates,
including completion-relative behavior and an inclusive `until`.

- [X] T024 [P] [US2] [Done in 003] Extend `tests/unit/test_recurrence.py` for five successive dates of each supported frequency, custom N-day/week/month intervals, generalized `after_completion`, inclusive `until`, clamped missing monthly dates/ordinals, overdue retention, skip anchoring, and legacy compatibility.
- [X] T025 [P] [US2] Add form regressions in `frontend/src/pages/CreateTask.test.tsx` for full canonical recurrence payloads (aligned with Feature 003 clamping and generalized `after_completion`), successful save/navigation, duplicate-submit prevention, and Back/Cancel without persistence.
- [X] T026 [US2] [Done in 003] Implement generalized `after_completion` recurrence expansion in `ha/horacio_tailored_components/todo_system_backend/todo_system/recurrence.py` supporting `daily`/`interval_days`, `weekly` (any `byweekday`), and `monthly` (`bymonthday` or `byweekday`+`bysetpos`) with nearest-window anchoring (ties forward).
- [X] T027 [US2] Extend `frontend/src/pages/CreateTask.tsx` with full recurrence controls (custom N-day/week/month `interval`, ISO `byweekday`, `bymonthday`, `byweekday`+`bysetpos`, `fixed_interval`/`after_completion` mode, inclusive `until`), Back/Cancel returning to Due Today, duplicate-submit prevention, and save refresh/navigation.
- [X] T028 [P] [US2] [Done in 003] Add a create-and-expand integration regression in `tests/integration/test_assistant_actions.py` using a temporary database to verify canonical JSON persistence and the direct created-task result.

**Checkpoint**: Supported recurring tasks are created once and expand correctly
in the backend without breaking legacy recurrence rows.

## Phase 5: User Story 4 - Assign Tasks (Priority: P1)

**Goal**: Assign tasks to current members, shared scope, or unassigned scope;
provide task discovery and readable, attributed completion history.

**Independent Test**: As two synchronized members, create and update all three
assignment scopes, list/filter tasks, complete an eligible occurrence, and
verify readable names and history without HA IDs.

- [X] T029 [P] [US4] [Done in 003] Add user synchronization and safe-projection cases in `tests/unit/test_users.py` for current-member lookup, readable names, stale/unknown users, and results that do not expose HA IDs.
- [X] T030 [P] [US4] [Done in 003] Add isolated task CRUD cases in `tests/unit/test_tasks_crud.py` for valid individual/shared/unassigned assignments, unknown assignee rejection, and failed updates leaving stored values unchanged.
- [X] T031 [US4] [Done in 003] Update `ha/horacio_tailored_components/todo_system_backend/todo_system/users_utils.py` and `ha/pyscript/todo_services.py` to synchronize readable member names and return only readable username fields from `list_users` (per `data-model.md`: `users.ha_user_id`, `users.data`).
- [X] T032 [US4] [Done in 003] Extend `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py:create_task` and `update_task` to persist explicit assignment scope, resolve individual assignees to current internal IDs, reject invalid scope/assignee combinations, and project only readable assignment values (per `data-model.md`: `tasks.title`, `tasks.description`, `tasks.assignee_ha_user_id`, `tasks.assignment_scope`, `tasks.meta`).
- [X] T033 [US4] Verify/extend `list_tasks` in `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py` and add focused filter/pagination tests in `tests/unit/test_tasks_crud.py` covering `assignment_scope`, `assignee_username`, applicable `date`, `recurrence`, `limit`, and `offset`, returning readable task projections (per `data-model.md`: `tasks.assignment_scope`, `tasks.recurrence_rule`).
- [X] T034 [US4] Verify/extend `get_task_history` in `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py` and add focused filter/pagination tests in `tests/unit/test_complete_occurrence.py` covering inclusive `from_date`/`to_date` filters, bounded pagination, readable `completed_by_username`, and null actors for legacy rows (per `data-model.md`: `occurrences.completed_at`, `occurrences.completed_by_ha_user_id`).
- [X] T035 [US4] [Done in 003] `ha/pyscript/todo_services.py:handle_request` dispatches panel actions with authenticated caller context and explicit resolved `db_path`, omits `create_user`, and preserves all nine named `todo_*` assistant services plus observability instrumentation.
- [X] T036 [US4] [Done in 003] Add current-member assignment selection and scope controls in `frontend/src/pages/CreateTask.tsx`; submit readable `assignee_username` values and render scope/name labels without requesting or displaying HA IDs.
- [X] T037 [US4] Add task list and task detail/history routes in `frontend/src/App.tsx` and pages under `frontend/src/pages/` with assignment/date/recurrence filters, pagination, readable `completed_by_username`, and completion refresh.
- [X] T056 [P] [US4] Clean up `frontend/src/services/haConnector.ts` to remove stale `create_user` / `CreateUserResult` types and add types for `completed_by_username`, `search_tasks`, and `get_operational_status`.
- [X] T038 [US4] Extend browser-mocked journeys in `tests/e2e/due-today.spec.ts` to cover the new task list/detail/history routes, filters, pagination, readable completion actors, and absence of HA IDs.

**Checkpoint**: Any authenticated household member can manage tasks; assignment
controls personal Due Today visibility only, and task/history results stay
readable and bounded.

## Phase 6: User Story 3 - Flexible Due Interval (Priority: P2)

**Goal**: Treat an inclusive due interval as one actionable occurrence that
can be completed once on any eligible date.

**Independent Test**: Create an interval from 2026-06-14 through 2026-06-17;
verify it appears on each inclusive date, can be completed on any one of them,
is absent for the rest of the window, and rejects out-of-range or repeated
completion without modifying the first record.

- [X] T039 [US3] Add interval form cases in `frontend/src/pages/CreateTask.test.tsx` for start/end validation, mutually exclusive schedules, and invalid-range rejection. *(Sequential note: edit `CreateTask.test.tsx` after `T025`.)*
- [X] T040 [P] [US3] [Done in 003] Add temporary-database interval regressions in `tests/unit/test_intervals.py` and `tests/unit/test_complete_occurrence.py` for inclusive boundaries, completion on any eligible date, window-wide suppression, repeated/concurrent attempts, and preservation of the first completion.
- [X] T041 [US3] Extend `frontend/src/pages/CreateTask.tsx` with explicit single-date and inclusive interval schedule selection and validation while keeping schedule forms mutually exclusive. *(Sequential note: edit `CreateTask.tsx` after `T027`.)*
- [X] T042 [US3] [Done in 003] Update `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py:list_due` to suppress an interval task after any occurrence in its inclusive window has been completed.
- [X] T043 [US3] [Done in 003] Make `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py:complete_occurrence` validate schedule eligibility and atomically persist the authenticated caller; complete one interval occurrence across its window and reject repeats/concurrent attempts without changing the first timestamp or actor (per `data-model.md`: `occurrences.task_id`, `occurrences.due_date`, `occurrences.completed_at`, `occurrences.completed_by_ha_user_id`).
- [X] T044 [US3] [Done in 003] Wire the eligible occurrence completion action and refresh behavior in `frontend/src/components/OccurrenceRow.tsx` and `frontend/src/pages/DueToday.tsx`; add the inclusive-window browser journey in `tests/e2e/due-today.spec.ts`.

**Checkpoint**: Completing an interval occurrence closes the whole window and
preserves the first completion record.

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Align theme behavior, documentation, and final automated validation.

- [ ] T045 [P] Add light/dark Home Assistant theme assertions across Due Today, create, list, and detail routes in `tests/e2e/due-today.spec.ts`.
- [ ] T046 Update `frontend/src/styles/ha-theme.css` and `frontend/src/App.tsx` to use active Home Assistant theme tokens consistently across all routes.
- [ ] T047 [P] Reconcile implemented behavior and final service shapes in `specs/001-household-chore-tracker/contracts/services.md`, `specs/001-household-chore-tracker/data-model.md`, and `specs/001-household-chore-tracker/quickstart.md`; retain the encrypted-storage and restricted-permissions checklist.
- [ ] T048 [P] Run `npm --prefix frontend test -- --run` and resolve regressions in `frontend/src/` tests for the completed user stories.
- [ ] T049 [P] Run `python3 -m pytest tests/unit/test_list_due.py tests/unit/test_tasks_crud.py tests/unit/test_intervals.py tests/unit/test_recurrence.py tests/unit/test_complete_occurrence.py tests/unit/test_users.py tests/unit/test_pyscript_entrypoint.py tests/unit/test_assistant_actions.py tests/integration/test_assistant_actions.py` with temporary databases (includes Feature 003 cross-interface, skip, observability, and deploy regressions).
- [ ] T050 [P] Run `npm --prefix frontend run build` and `npm run test:e2e`; verify the frontend compiles and the critical local journeys use only browser-side Home Assistant mocks.
- [ ] T051 Perform the optional deployed Home Assistant smoke test only with a dedicated test user and clearly marked tasks, following `specs/001-household-chore-tracker/quickstart.md`; do not use production data.
- [ ] T052 Verify CI pipeline configuration runs the automated test suites from `T048`–`T050` and blocks merges on failing gates (Constitution Principle III).

**Checkpoint**: Contracts, tests, theme behavior, deployment notes, and
implementation agree; optional live validation does not touch production data.

## Dependencies & Execution Order

### Phase Dependencies

- Phase 1 and completed tasks T001-T017 (plus `[Done in 003]` tasks) remain closed; no setup or transport work is reopened.
- Phase 2 migration (T014-T015) and caller identity enforcement (T016-T017) block all user stories.
- User stories proceed in priority order after Phase 2; work within a story follows test → implementation → independent validation.
- Polish tasks depend on the implementation they validate; T051 is optional and requires a dedicated HA test environment.

### User Story Dependencies

- **US1 (P1)** starts after T015 and T017. T020 supplies canonical fixed recurrence matching used by the due view; T021-T023 then complete the personal summary.
- **US2 (P1)** starts after T020 and Phase 2. Completion-relative expansion in T026 uses the occurrence data completed by US3; validate that path after T043 as well.
- **US4 (P1)** starts after T015 and T017. T031-T035 establish safe assignment/task/history service behavior before the related UI and journeys in T036-T038.
- **US3 (P2)** uses the assignment/authenticated completion path from US4, especially T035, and completes interval-wide closure after the due-list behavior in US1.

### Parallel Opportunities

- T014 and T016 are independent foundational regression work; T015 follows T014 and T017 follows T016.
- T018 and T019 cover independent backend/frontend Due Today behavior and can be authored in parallel.
- T024 and T025 can be authored in parallel; T029 and T030 can also be authored in parallel.
- T039 and T040 cover separate frontend/backend interval tests and can be authored in parallel.
- T045, T047, T048, T049, and T050 affect separate files or validation targets and can run independently once their implementation dependencies are complete.

## Parallel Example: User Story 1

```text
T018 backend Due Today regression cases in tests/unit/test_list_due.py
T019 frontend Due Today regression cases in frontend/src/components/DueList.test.tsx
```

## Implementation Strategy

### MVP First (User Story 1)

1. Preserve completed work T001-T017 (plus `[Done in 003]` tasks).
2. Complete the schema and identity prerequisites T014-T017.
3. Implement and validate canonical fixed recurrence and personal Due Today in T018-T023.
4. Validate the MVP independently with the temporary-database backend cases and browser-mocked Due Today journey.

### Incremental Delivery

1. Deliver the personal Due Today view.
2. Add recurring task creation and completion-relative custom intervals.
3. Add assignment controls, task discovery, and attributed history.
4. Complete inclusive interval closure and idempotent completion.
5. Finish theme, documentation, frontend/backend tests, build, and Playwright validation.

## Notes

- `[P]` marks tasks that can proceed independently in different files or validation targets.
- `[US1]` through `[US4]` map directly to the four stories in `specs/001-household-chore-tracker/spec.md`; setup, foundational, and polish tasks have no story label.
- Preserve `[X]` on T001-T017 and `[Done in 003]` tasks to retain completed progress. All new task lines use sequential IDs, checklist status, story labels where required, and concrete repository paths.
- Keep `todo_system.config.DB_PATH` authoritative; tests and migrations must never use or inspect the configured production database.
