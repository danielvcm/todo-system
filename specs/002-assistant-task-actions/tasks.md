# Tasks: Assistant Task Actions

**Input**: Design documents from `/specs/002-assistant-task-actions/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/

**Tests**: Unit and integration test tasks are included because the specification and constitution require automated QA.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

**Implementation layout (required)**: Keep `ha/pyscript/assistant_actions.py`
as a thin entry point with direct top-level `@service(supports_response="only")`
decorators. Put assistant action logic in
`ha/pyscripts/assistant_actions.py`, using absolute `pyscripts.*` imports for
the deployed Pyscript package. Preserve existing `ha/pyscripts/` modules and
interfaces; changes to `todo_services.py` must be narrow and additive, never a
broad rewrite or relocation. Do not use generator-based `@contextmanager`
helpers in Pyscript modules; use class-based context managers while preserving
the existing `with_db(...)` interface. Use the installed backend's
`todo_system.config.DB_PATH` as authoritative and pass the resolved path
explicitly to storage helpers; do not rely on a local default or pass
`db_path=None`. Preserve the deployed database path. See the required rules in
`specs/002-assistant-task-actions/plan.md`.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Establish the feature structure and deployment inputs.

- [X] T001 Confirm the target Home Assistant Core version supports scripts exposed as AI tools and record the result in `specs/002-assistant-task-actions/quickstart.md`
- [X] T002 Create `ha/pyscript/assistant_actions.py` as the Pyscript service entry point
- [X] T003 Create `ha/assistant_actions.yaml` for the eight Assist-exposed script definitions
- [X] T004 Create `scripts/deploy_assistant_actions.sh` for action-only Pyscript deployment
- [X] T005 Create `tests/unit/test_assistant_actions.py` and `tests/integration/test_assistant_actions.py` test modules

---

## Phase 2: Foundational (Blocking Primitives)

**Purpose**: Implement shared persistence, validation, recurrence, and response adapters required by every user story.

**CRITICAL**: No user story work can begin until this phase is complete.

- [X] T006 Add migration 2 to `ha/pyscripts/todo_db.py` that adds `assignment_scope`, assigns existing assignees to `individual`, and assigns null-assignee tasks to `unassigned`
- [X] T007 Update task reads and writes in `ha/pyscripts/todo_services.py` to include `assignment_scope` in existing task records
- [X] T008 Add recurrence-mode parsing and validation for `fixed_interval` and `after_completion` in `ha/pyscripts/recurrence.py`
- [X] T009 Add completion-relative occurrence expansion to `ha/pyscripts/recurrence.py` using the household-local completion date plus `interval_days`
- [X] T010 Add shared assistant-action helpers for structured `status: ok/error` responses in `ha/pyscripts/assistant_actions.py`
- [X] T011 Add shared input validation helpers for ISO dates, positive recurrence intervals, integer task IDs, and assistant-safe projection in `ha/pyscripts/assistant_actions.py`
- [X] T012 Add exact, unique username resolution helpers that accept only current `users.username` matches in `ha/pyscripts/assistant_actions.py`
- [X] T013 [P] Add unit tests for migration mapping, recurrence validation, date validation, and username resolution in `tests/unit/test_assistant_actions.py`
- [X] T014 [P] Add integration fixtures for assignment scopes and temporary SQLite migration behavior in `tests/integration/test_assistant_actions.py`

**Checkpoint**: Shared persistence and validation are ready; all user-story work can begin.

---

## Phase 3: User Story 1 - Create a Task Through the Assistant (Priority: P1) - MVP

**Goal**: Create individual, shared, or unassigned tasks with supported assignment and scheduling details.

**Independent Test**: Call the create-task service for individual, shared, and unassigned requests and verify exactly one task is persisted with the requested details.

### Tests for User Story 1

- [X] T015 [P] [US1] Add create-task unit tests for title, assignment scopes, unknown usernames, invalid dates, due-window conflicts, and recurrence validation in `tests/unit/test_assistant_actions.py`
- [X] T016 [P] [US1] Add create-task integration tests for individual/shared/unassigned persistence and exact-one-task behavior in `tests/integration/test_assistant_actions.py`

### Implementation for User Story 1

- [X] T017 [US1] Implement create-task validation and persistence in `ha/pyscripts/assistant_actions.py`, exposed by `pyscript.todo_create_task` in the thin entry point
- [X] T018 [US1] Return stable task IDs and readable assignment/schedule details from the create-task helper
- [X] T019 [US1] Define `script.todo_create_task` with complete field descriptions in `ha/assistant_actions.yaml`
- [X] T020 [US1] Add create-task success and explicit validation-error behavior to `ha/pyscripts/assistant_actions.py`

**Checkpoint**: A valid create request persists exactly one task and returns task ID, assignment, and schedule details.

---

## Phase 4: User Story 2 - Identify Household Members (Priority: P1)

**Goal**: Discover current household usernames without exposing internal user identities.

**Independent Test**: Call the member-list service and verify that all and only synchronized usernames are returned.

### Tests for User Story 2

- [X] T021 [P] [US2] Add member-list unit tests covering empty users, normal users, duplicate usernames, and omission of both ID fields in `tests/unit/test_assistant_actions.py`
- [X] T022 [P] [US2] Add member-list integration tests against a temporary SQLite database in `tests/integration/test_assistant_actions.py`

### Implementation for User Story 2

- [X] T023 [US2] Implement member-list logic in `ha/pyscripts/assistant_actions.py` using `list_users` and expose it through `pyscript.todo_list_household_members` in the thin entry point
- [X] T024 [US2] Project member responses to username-only objects and return structured errors for retrieval failures in `ha/pyscripts/assistant_actions.py`
- [X] T025 [US2] Define `script.todo_list_household_members` with no inputs and the public result description in `ha/assistant_actions.yaml`

**Checkpoint**: Member lookup returns current usernames only and never exposes internal or raw Home Assistant user IDs.

---

## Phase 5: User Story 3 - Retrieve Tasks Through the Assistant (Priority: P1)

**Goal**: Retrieve applicable task occurrences for a requested or household-local date.

**Independent Test**: Retrieve single-date, due-window, recurring, completed, and empty-date results through the due-task service.

### Tests for User Story 3

- [X] T026 [P] [US3] Add due-task unit tests for default local dates, single dates, windows, recurrence, omission of completed occurrences, and invalid dates in `tests/unit/test_assistant_actions.py`
- [X] T027 [P] [US3] Add due-task integration tests for all schedule forms and empty-date responses in `tests/integration/test_assistant_actions.py`

### Implementation for User Story 3

- [X] T028 [US3] Implement due-task logic in `ha/pyscripts/assistant_actions.py` with household-local today defaults and expose it through `pyscript.todo_get_due_tasks` in the thin entry point
- [X] T029 [US3] Project uncompleted due-task results to include stable task IDs, assignment scope, readable usernames, and schedule details in `ha/pyscripts/assistant_actions.py`
- [X] T030 [US3] Define `script.todo_get_due_tasks` with optional ISO date input and returned result descriptions in `ha/assistant_actions.yaml`

**Checkpoint**: Due-task retrieval matches applicable occurrences and exposes no internal user IDs.

---

## Phase 6: User Story 4 - Complete a Task Through the Assistant (Priority: P1)

**Goal**: Complete one valid occurrence once and keep shared occurrences globally complete.

**Independent Test**: Complete a due occurrence, retrieve it as completed, repeat the request, and verify no duplicate occurrence is created.

### Tests for User Story 4

- [X] T031 [P] [US4] Add completion unit tests for valid IDs, invalid dates, unrelated occurrences, repeated completion, and shared state in `tests/unit/test_assistant_actions.py`
- [X] T032 [P] [US4] Add completion integration tests for persisted completion, idempotency, and shared-task behavior in `tests/integration/test_assistant_actions.py`

### Implementation for User Story 4

- [X] T033 [US4] Implement completion logic in `ha/pyscripts/assistant_actions.py` using `complete_occurrence` and expose it through `pyscript.todo_complete_task` in the thin entry point
- [X] T034 [US4] Validate task existence and applicability before creating or completing an occurrence in `ha/pyscripts/assistant_actions.py`
- [X] T035 [US4] Define `script.todo_complete_task` with a required task ID and optional due-date field in `ha/assistant_actions.yaml`

**Checkpoint**: Completion is valid only for an applicable occurrence and repeated completion is idempotent.

### Implementation follow-up: Completion-relative recurrence and unscheduled tasks

- [X] T066 [US1] Expose recurrence as separate `recurrence_interval_days` and `recurrence_mode` parameters, and direct the assistant to provide them with the first `start_due_date` in `ha/pyscript/assistant_actions.py` and `ha/assistant_actions.yaml`
- [X] T067 [US4] Infer the date of a unique scheduled occurrence when omitted, while preserving today's completion date for unscheduled non-recurring tasks, in `ha/pyscripts/assistant_actions.py` and `ha/pyscript/assistant_actions.py`
- [X] T068 [US4] Keep completion-relative repeats on the same task, derive the next date from the local completion date, and preserve idempotency for completed occurrences in `ha/pyscripts/recurrence.py` and `ha/pyscripts/assistant_actions.py`
- [X] T069 [P] [US4] Add focused tests for undated non-recurring completion and end-to-end `after_completion` recurrence progression in `tests/unit/test_assistant_actions.py` and `tests/integration/test_assistant_actions.py`

---

## Phase 7: User Story 5 - Update a Task Through the Assistant (Priority: P2)

**Goal**: Apply partial, allowlisted updates atomically while supporting explicit clearing.

**Independent Test**: Update one field and clear optional fields, then verify omitted fields remain unchanged and invalid updates leave the task unchanged.

### Tests for User Story 5

- [X] T036 [P] [US5] Add update unit tests for allowlisted fields, omitted fields, explicit clearing, unknown fields, assignment consistency, and atomic invalid updates in `tests/unit/test_assistant_actions.py`
- [X] T037 [P] [US5] Add update integration tests for partial persistence and schedule/assignment transitions in `tests/integration/test_assistant_actions.py`

### Implementation for User Story 5

- [X] T038 [US5] Implement update logic in `ha/pyscripts/assistant_actions.py` with allowlisted field and schedule validation, exposed through `pyscript.todo_update_task` in the thin entry point
- [X] T039 [US5] Implement explicit null clearing and individual/shared/unassigned assignment transitions in `ha/pyscripts/assistant_actions.py`
- [X] T040 [US5] Define `script.todo_update_task` with optional editable fields, separate recurrence interval/mode inputs, explicit recurrence clearing, and conditional username requirements in `ha/assistant_actions.yaml`

**Checkpoint**: Valid updates are atomic and partial; invalid or empty updates preserve the existing task.

---

## Phase 8: User Story 6 - Delete a Task Through the Assistant (Priority: P2)

**Goal**: Delete only an identified task after explicit affirmative confirmation.

**Independent Test**: Decline or omit confirmation and verify retention, then confirm and verify task and cascade history deletion.

### Tests for User Story 6

- [X] T041 [P] [US6] Add delete unit tests for missing tasks and unconfirmed, declined, and confirmed requests in `tests/unit/test_assistant_actions.py`
- [X] T042 [P] [US6] Add delete integration tests for task removal and cascade deletion of completion history in `tests/integration/test_assistant_actions.py`

### Implementation for User Story 6

- [X] T043 [US6] Implement deletion logic in `ha/pyscripts/assistant_actions.py` with required `confirmed: true`, exposed through `pyscript.todo_delete_task` in the thin entry point
- [X] T044 [US6] Define `script.todo_delete_task` with task ID and confirmation fields and deletion-warning description in `ha/assistant_actions.yaml`

**Checkpoint**: Deletion occurs only after explicit confirmation of the identified task.

---

## Phase 9: User Story 7 - View Task Completion History (Priority: P2)

**Goal**: Return bounded completion history for exactly one requested task.

**Independent Test**: Request first and second pages for a task with completed occurrences and verify totals, offsets, and task isolation.

### Tests for User Story 7

- [X] T045 [P] [US7] Add history unit tests for unknown tasks, empty history, invalid limits/offsets, and task isolation in `tests/unit/test_assistant_actions.py`
- [X] T046 [P] [US7] Add history integration tests for ordered pages and accurate pagination totals in `tests/integration/test_assistant_actions.py`

### Implementation for User Story 7

- [X] T047 [US7] Implement history logic in `ha/pyscripts/assistant_actions.py` with bounded 1-100 limit and non-negative offset, exposed through `pyscript.todo_get_task_history` in the thin entry point
- [X] T048 [US7] Define `script.todo_get_task_history` with task ID, limit, and offset fields in `ha/assistant_actions.yaml`

**Checkpoint**: History returns only completed occurrences for one task with accurate pagination metadata.

---

## Phase 10: User Story 8 - Find and List Existing Tasks (Priority: P2)

**Goal**: Find at most ten matching tasks by optional title and schedule filters in deterministic open-work/due-date order, including unscheduled tasks without requiring a title query and completed-only tasks only when requested.

**Independent Test**: Search mixed-casing titles, list a member's tasks and unscheduled tasks without a title query, and verify that unfiltered query-less requests fail; cover open versus completed results, nearest open dates, full task schedule projection, schedule classification, ten-result cap, truncation, ranking, and empty results.

### Tests for User Story 8

- [X] T049 [P] [US8] Add search unit tests for optional/blank title queries, query-less username filtering, rejection without a narrowing criterion (including `include_completed` alone), case-insensitive matching, schedule validation, open versus completed results, nearest open/completed dates, full task schedule projection, ranking, cap, and truncation in `tests/unit/test_assistant_actions.py`
- [X] T050 [P] [US8] Add search integration tests for query-less username filtering, unscheduled assigned/unassigned tasks, completed unscheduled opt-in, completed occurrence summaries for recurring tasks, exclusion of due-window and recurring tasks from unscheduled results, shared assignments, and stable tie-breaking against temporary SQLite records in `tests/integration/test_assistant_actions.py`

### Implementation for User Story 8

- [X] T051 [US8] Implement the read-only task-search query in `ha/pyscripts/todo_services.py` to select the nearest open scheduled date, optionally project the nearest completed occurrence for any matching task, include completed-only tasks, and rank/cap candidates
- [X] T052 [US8] Implement search adapter validation and assistant-safe task projection in `ha/pyscripts/assistant_actions.py`, including username/schedule filtering, `include_completed`, no-unbounded-search rejection, matched-date metadata, and nested completed-occurrence summaries; expose through the thin Pyscript entry point
- [X] T053 [US8] Define `script.todo_search_tasks` with optional query, username, schedule-status, reference-date, and completed-results fields in `ha/assistant_actions.yaml`

**Checkpoint**: Search is read-only, case-insensitive, capped at ten, and correctly ranked.

---

## Phase 11: Pyscript and Deployment Integration

**Purpose**: Connect all named services and scripts, and deploy the action runtime without the frontend.

- [X] T054 [P] Register all eight named `pyscript.todo_*` services with direct top-level response-capable decorators in the thin entry point `ha/pyscript/assistant_actions.py`
- [X] T055 [P] Make script definitions call only their corresponding named Pyscript services and return the service dictionary in `ha/assistant_actions.yaml`
- [X] T056 Implement `scripts/deploy_assistant_actions.sh` to deploy the Pyscript entry point and modules under `/config/pyscript/`, and the script definitions under `/config/scripts/`, without moving the SQLite database or building the frontend
- [X] T057 Preserve the existing database path and migration behavior in `scripts/deploy_assistant_actions.sh`
- [X] T058 Add deployment verification steps for Pyscript reload, script reload, and Assist exposure in `specs/002-assistant-task-actions/quickstart.md`

---

## Phase 12: Polish and Cross-Cutting Concerns

**Purpose**: Complete security, observability, compatibility, documentation, and acceptance validation.

- [X] T059 [P] Add structured operation/error logging without chat text or credentials to `ha/pyscripts/assistant_actions.py`
- [X] T060 [P] Add assistant-facing privacy assertions that reject or omit internal task-system and raw Home Assistant user IDs in `tests/unit/test_assistant_actions.py`
- [X] T061 [P] Document the existing frontend shared-assignment display limitation in `specs/002-assistant-task-actions/quickstart.md`
- [X] T062 [P] Document the action-only deployment and rollback steps in `docs/deployment.md`
- [X] T063 Run the focused unit suite `pytest tests/unit/test_assistant_actions.py`
- [X] T064 Run the focused integration suite `pytest tests/integration/test_assistant_actions.py`

## Phase 13: Shared Backend Consolidation

**Purpose**: Make the panel and assistant adapters use the same canonical
`todo_system` task, recurrence, migration, and database implementation.

- [X] T070 [P] Add an integration regression proving assistant creation delegates to the panel's canonical task backend and panel-created tasks are visible to assistant retrieval in `tests/integration/test_assistant_actions.py`
- [X] T071 Add assignment-scope persistence, completion-actor persistence, and recurrence-aware due retrieval to `ha/horacio_tailored_components/todo_system_backend/todo_system/tasks_utils.py`
- [X] T072 Move bounded task search into the canonical backend and keep `ha/pyscripts/todo_services.py` compatibility exports delegated to it
- [X] T073 Make assistant actions import the canonical backend and explicitly pass its resolved database path to storage operations in `ha/pyscripts/assistant_actions.py`
- [X] T074 Deploy the canonical backend package with assistant actions and document the shared runtime path without moving the database in `scripts/deploy_assistant_actions.sh` and `specs/002-assistant-task-actions/quickstart.md`
- [X] T075 Run the backend unit/integration suites and validate Python compilation, deployment shell syntax, and `git diff --check`

---

## Dependencies and Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies.
- **Foundational (Phase 2)**: Depends on Setup; blocks every user story.
- **User Stories (Phases 3-10)**: All depend on Foundational completion.
- **Pyscript and Deployment (Phase 11)**: Depends on all required story implementations.
- **Polish (Phase 12)**: Depends on all desired stories and deployment integration.

### User Story Dependencies

- **US1 (P1)**: Can start after Foundational; uses member resolution completed in the shared foundation.
- **US2 (P1)**: No implementation dependency on other stories.
- **US3 (P1)**: Requires assignment projection primitives from Foundational.
- **US4 (P1)**: Depends on due retrieval semantics and recurrence completion behavior.
- **US5 (P2)**: Depends on Foundation and existing task records.
- **US6 (P2)**: Depends on stable task IDs and cascade schema behavior.
- **US7 (P2)**: Depends on the occurrence model and completion implementation.
- **US8 (P2)**: Requires task search foundation and assignment projection.

### Within Each User Story

- Write tests first and confirm they fail before implementation.
- Models/persistence before services.
- Services before Home Assistant script definitions.
- Core implementation before integration and acceptance verification.

---

## Parallel Execution Examples

### User Story 1

```bash
# Run in parallel:
Task: "T015 unit tests for create-task validation"
Task: "T016 integration tests for create-task persistence"
# Then implement T017-T020.
```

### User Story 4

```bash
# Run in parallel:
Task: "T031 unit tests for completion"
Task: "T032 integration tests for shared/idempotent completion"
# Then implement T033-T035.
```

### User Story 8

```bash
# Run in parallel:
Task: "T049 unit tests for search"
Task: "T050 integration tests for shared search"
# Then implement T051-T053.
```

---

## Implementation Strategy

### MVP First (US1-US4)

1. Complete Setup and Foundational phases.
2. Implement US2 member lookup.
3. Implement US1 task creation.
4. Implement US3 due-task retrieval.
5. Implement US4 occurrence completion.
6. Validate create, retrieve, and complete flows before P2 stories.

### Incremental Delivery

1. Foundation plus member lookup and creation.
2. Add due retrieval and completion.
3. Add update and deletion with confirmation safeguards.
4. Add history and bounded search.
5. Complete deployment and live acceptance validation.

### Parallel Team Strategy

- Foundation owner implements migration, recurrence, and shared adapter helpers.
- P1 developer A implements US1 and US2.
- P1 developer B implements US3 and US4.
- P2 developers implement US5-US8 after Foundation; each story keeps its tests and implementation together.
- Deployment work begins after all eight service implementations exist.

---

## Notes

- [P] tasks are parallelizable only when they affect different files or independent test modules.
- [USn] labels are reserved for user-story phases.
- Every task includes a checkbox, sequential task ID, and applicable file path.
- Keep the generic `pyscript.handle_request` dispatcher internal and do not expose it in `ha/assistant_actions.yaml`.
