# Implementation Plan: Assistant Task Actions

> **Superseded architecture notice (2026-12-30)**: The separate
> `ha/pyscript/assistant_actions.py` entrypoint and `ha/pyscripts/` module
> bundle described in this historical plan have been superseded by
> [Feature 003: Shared Task Backend](../003-shared-task-backend/plan.md).
> `ha/pyscript/todo_services.py` is now the sole Pyscript service entrypoint,
> serving `pyscript.handle_request`, the eight preserved assistant services,
> and `pyscript.todo_skip_occurrence` directly against the canonical
> `todo_system` package. This document and its task record are retained for
> historical reference.

**Branch**: `feature/002-assistant-task-actions` *(planned; current checkout remains `feature/001-household-chore-tracker`)* | **Date**: 2026-12-20 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/002-assistant-task-actions/spec.md`

## Summary

Expose eight narrowly scoped Home Assistant scripts as separate AI tools: list household members, search/list tasks, create a task, retrieve tasks due on a date, complete an occurrence, update a task, delete a task, and retrieve a task's completion history. Member lookup returns current usernames; create and update accept an exact username and resolve it internally. Tasks can be individual, shared by both household members, or unassigned. Mutations target task IDs; updates change only explicitly supplied fields, while deletion requires a separate verbal confirmation. Read-only search supports optional case-insensitive title, username, and schedule-status filters, returns full task/schedule details, defaults to open work including overdue tasks, and includes completed-only matches only when explicitly requested. It can list unscheduled tasks without a title query and is capped at ten prioritized results. Recurrence supports fixed-interval and completion-relative modes; recurring tasks receive their rule at creation and completion-relative occurrences continue automatically on the same task. Completing an unscheduled, non-recurring task without a date records it for today. Both household members may manage every task. Use typed Pyscript services behind the scripts and keep the generic dispatcher internal.

## Technical Context

**Language/Version**: Python 3.11 for the existing task logic; Home Assistant Core 2026.7 or newer for native script-to-AI-tool exposure. Confirm the installed Home Assistant version before implementation.

**Primary Dependencies**: Home Assistant scripts and Assist AI tools; HACS Pyscript services; the already configured Google Gemini conversation agent and Telegram-to-assistant route.

**Storage**: Existing SQLite database and `users`, `tasks`, and `occurrences` tables. Add a migration for explicit task assignment scope (`individual`, `shared`, `unassigned`); represent recurrence mode in the existing recurrence-rule JSON.

**Testing**: pytest unit tests for action adapters and validation; deterministic integration tests for each service against a temporary SQLite database; a Home Assistant acceptance run through Gemini and the existing Telegram route.

**Target Platform**: Home Assistant OS with Pyscript, Assist, and the user's existing Gemini and Telegram configuration.

**Project Type**: Home Assistant-embedded application with Python task logic and Home Assistant YAML action definitions.

**Performance Goals**: Keep task operations synchronous and short; persist and return the result in one Home Assistant action invocation. Completion must appear in the next retrieval within the specification's 60-second limit. History queries must return bounded pages. No end-to-end latency target is set for the external Gemini response.

**Constraints**: No additional server; schema change is limited to the assignment-scope migration; only the eight specific task/member scripts are exposed to Assist. Do not expose the generic dispatcher as an AI tool or require the broad administrator-only Home Assistant AI tool set. Validate inputs in the backend because Home Assistant script field requirements are descriptive/UI metadata, not runtime validation. Both household members have authority over all household tasks. Require explicit verbal confirmation before destructive deletion and preserve task data on invalid updates. Keep the broad frontend repair out of scope; assess/document how the existing frontend represents shared assignment. Make action deployment independent of the frontend build.

**Scale/Scope**: One household with two existing Home Assistant users. In scope are member lookup, bounded task search and listing, task creation, date-based retrieval, occurrence completion, task updates, task deletion, completed-occurrence history, shared assignments, and both recurrence modes. Search optionally matches title text case-insensitively and filters by username or schedule status. A title query may be omitted when a username filter, the `unscheduled` schedule filter, or both are supplied; a request without any narrowing criterion is rejected instead of listing an arbitrary page of all tasks. `schedule_status: any`, reference date, and `include_completed` do not count as narrowing criteria. The `unscheduled` filter classifies tasks with no single due date, due window, or recurrence schedule, regardless of assignment or occurrence history. Search defaults to open work, including overdue open occurrences; `include_completed: true` also returns the nearest completed occurrence for matching tasks and makes completed-only tasks eligible. Results include readable task and schedule details, use the matched due date for ranking, are capped at ten, and indicate truncation. Date-based retrieval without a date continues to return tasks due today. Use task IDs returned by assistant actions to identify targets; ask for clarification rather than guessing when a task ID is not known. Broad frontend repair and future non-task features remain out of scope.

**Deployment prerequisite**: Verify the installed Home Assistant version supports exposed scripts as AI tools. The repository's existing deployment script targets `/config/pyscripts/`, while Pyscript's documented load path is `/config/pyscript/`; add an action-only deploy command that uses the supported path without building the frontend or relocating the existing database.

**References**: [research.md](./research.md), [data-model.md](./data-model.md), [contracts/assistant-actions.md](./contracts/assistant-actions.md), and [quickstart.md](./quickstart.md).

## Constitution Check

### Before Phase 0

- **Security & Privacy**: PASS. Expose only the eight member/task scripts through Assist's Device control tools; validate all inputs, omit internal task-system and raw Home Assistant user IDs from assistant-facing results, require explicit verbal confirmation for deletion, and restrict operations to this household's existing records. Both members may operate on all household tasks. Do not log full chat text or credentials.
- **Simplicity & Maintainability**: PASS WITH JUSTIFIED DATA-MODEL CHANGE. Use Home Assistant's built-in script and Pyscript capabilities, reuse existing user/task operations, and add no external service or server. One assignment-scope column is required to distinguish shared tasks from unassigned tasks.
- **Test-First & Automated QA**: PASS WITH VALIDATION PLAN. Add unit and deterministic service-boundary tests before implementation. Exercise action-to-database journeys in automated tests; validate actual Gemini and Telegram routing in the Home Assistant acceptance guide because those require the user's configured external services.
- **Observability & Monitoring**: PASS. Keep structured operation/error logging and return explicit results; never turn action errors into a success response.
- **Semantic Versioning & Compatibility**: PASS. Add new named tools without removing the existing dispatcher or changing task storage. Document stable action inputs and outputs.
- **Technology Stack & Deployment**: PASS. The actions run inside Home Assistant using the project's established Pyscript/SQLite stack; no separate HTTP server is introduced.

### After Phase 1 Design

All gates still pass. The plan limits model access to eight exposed scripts, preserves existing records with one additive assignment-scope migration, validates the Pyscript load/deployment mapping as part of this feature, and includes deterministic tests plus a live Home Assistant acceptance procedure. No constitution exception is required.

## Design Decisions

1. **Use exposed Home Assistant scripts as the AI-facing tools.** Home Assistant exposes each Assist-enabled script as an individual AI tool, including its description, field descriptions, and returned result. This directly supports the user's request for operation-specific tools while using the less-privileged Device control set.
2. **Keep typed Pyscript services behind the scripts.** Register `pyscript.todo_list_household_members`, `pyscript.todo_search_tasks`, `pyscript.todo_create_task`, `pyscript.todo_get_due_tasks`, `pyscript.todo_complete_task`, `pyscript.todo_update_task`, `pyscript.todo_delete_task`, and `pyscript.todo_get_task_history` as response-capable Pyscript services. Pyscript registers functions in its `pyscript` domain; each service adapts named parameters to task functions and validated search/assignment/recurrence logic. The assistant does not receive a generic `action` selector.
3. **Discover members and tasks before mutation.** The member-list action returns current usernames, not internal IDs. Create/update accept an exact username from that list and resolve it internally. The read-only task finder optionally matches a title and filters by username or schedule status; it can list a member's tasks or all unscheduled tasks without a title query. Reject searches without a title query or another narrowing filter to avoid returning an arbitrary page of tasks; schedule status `any`, reference date, and `include_completed` alone do not narrow results. Return full readable task and schedule details, prioritize open work (including overdue occurrences), and when requested include the nearest completed occurrence alongside any open work, including for completed-only tasks. Cap results at ten.
4. **Model assignment scope explicitly.** Use `individual`, `shared`, and `unassigned` states. Migrate existing assigned tasks to `individual` and null-assignee tasks to `unassigned`. A shared task applies to both current household members; the existing task/date occurrence has one global completion state, so either member's completion closes it for both.
5. **Support two recurrence modes with simple assistant inputs.** Expose `recurrence_interval_days` and `recurrence_mode` as separate assistant inputs rather than requiring the assistant to construct JSON. Preserve the existing internal recurrence-rule JSON format, fixed intervals anchored to their start date, and completion-relative scheduling from the household-local date of the previous completion. Do not create duplicate task rows for recurring occurrences, or require the assistant to supply the next date.
6. **Keep completion independent of future scheduling.** Completing a scheduled occurrence may identify its date explicitly; when omitted, infer a unique occurrence from the task schedule and require a date if ambiguous. An unscheduled non-recurring task can be completed without a date and records that completion against today.
7. **Guard task mutations and return structured results.** Updates require a task ID and allowlisted fields; omitted fields remain unchanged, explicit null clears supported optional fields, and invalid updates do not persist. Deletion requires the assistant to identify the task, explain that its completion history will also be deleted, and wait for an explicit verbal yes. User IDs are omitted from assistant-facing results; task IDs and readable usernames are returned as needed. History contains completed occurrences only with bounded pagination.
8. **Preserve existing application paths.** Keep the generic dispatcher separate and do not expose it as an AI tool. Do not perform the broad frontend repair; document the shared-assignment display limitation of the current UI and preserve existing records/data paths.
9. **Keep deployment changes limited to the required action runtime.** Add a Pyscript entry point and script definitions, and an action-only deployment command that loads the existing Python package and entry point from Pyscript's documented paths. Preserve the configured SQLite file path and avoid building or deploying the frontend.

## Project Structure

### Documentation (this feature)

```text
specs/002-assistant-task-actions/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── assistant-actions.md
└── tasks.md                 # Created by /speckit.tasks, not this plan
```

### Source Code (repository root)

```text
ha/
├── assistant_actions.yaml       # Eight script tool definitions; merge into HA scripts config
├── pyscript/
│   └── assistant_actions.py     # Thin Pyscript service entry point
├── horacio_tailored_components/
│   └── todo_system_backend/
│       └── todo_system/          # Canonical task, recurrence, and SQLite backend
└── pyscripts/                   # Assistant validation and compatibility adapters
    ├── todo_services.py          # Public adapter/dispatcher, delegates storage calls
    └── assistant_actions.py      # Assistant validation and response/business logic

scripts/
├── deploy_assistant_actions.sh  # Deploy action runtime without building the frontend
└── deploy_to_ha.sh              # Existing full application deployment

tests/
├── unit/
│   └── test_assistant_actions.py
└── integration/
    └── test_assistant_actions.py
```

**Structure Decision**: Keep `ha/horacio_tailored_components/todo_system_backend/todo_system/` as the sole task/storage backend for both the panel and assistant actions. Keep `ha/pyscripts/` for assistant validation, projections, and compatibility service adapters; those adapters delegate task operations, recurrence, migrations, and database access to `todo_system`. Deploy both the Pyscript modules and the canonical backend package without moving the configured SQLite database. Add a standalone Home Assistant script-definition file for the eight Assist-exposed tools and an action-only deploy helper. Unit tests cover mapping and validation; integration tests cover both entrypoints against a temporary database, including assignment, recurrence, search ordering/caps, confirmation-gated deletion, partial updates, and history pagination. The quickstart covers live Assist/Gemini and Telegram verification.

### Required Pyscript Implementation Rules

- `ha/pyscript/assistant_actions.py` is the Pyscript-loaded entry point and
  MUST contain direct, top-level `@service(supports_response="only")`
  registrations. Do not use dynamic registration, decorator factories, or
  conditional registration; Pyscript must be able to discover each service
  from its decorated function.
- Keep the entry point thin. Put assistant request validation, response
  projection, and action logic in `ha/pyscripts/assistant_actions.py`, imported
  as `pyscripts.assistant_actions`. Use absolute `pyscripts.*` imports in the
  deployed package because Pyscript does not provide a normal relative-package
  context. Preserve existing local-test import fallbacks.
- Services are registered in the fixed `pyscript` domain; the decorated
  function name determines the service name. Do not introduce a custom
  `todo_system` or `todo_service` domain.
- Preserve the existing `ha/pyscripts/` files and interfaces. In particular,
  do not replace, relocate, or broadly rewrite `ha/pyscripts/todo_services.py`.
  Make narrow, additive changes only when a feature task requires them, reuse
  existing service functions, and preserve their callers and database
  behavior.
- Do not use generator-based `@contextmanager` helpers in Pyscript-loaded
  modules; Pyscript can transform their generators into coroutines. Use
  class-based context managers and preserve the existing `with_db(...)`
  interface.
- Deploy the entry point to `/config/pyscript/` and importable modules to
  `/config/pyscript/modules/pyscripts/`. Keep using the configured SQLite
  database path; action changes must not relocate or recreate the database.
- When the installed custom backend is present, use `DB_PATH` from
  `todo_system.config` as the authoritative database path. Resolve the
  effective path in each assistant adapter and pass it explicitly to every
  storage helper that accepts `db_path`; never rely on that helper's default
  or pass `None`, because the local Pyscript default may be a different
  database.

## Complexity Tracking

No constitution violations or additional external components are introduced. One database migration is justified to distinguish shared assignment from unassigned tasks.
