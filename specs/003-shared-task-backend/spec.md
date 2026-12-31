# Feature Specification: Shared Task Backend

**Feature Branch**: Not assigned (the feature directory is independent of the Git branch)

**Created**: 2026-12-29

**Status**: Draft

**Input**: User description: "Consolidate the household task system so the Home Assistant panel and assistant actions use one authoritative implementation."

## Clarifications

### Session 2026-12-29

- Q: How are multiple recurrence dates grouped into one occurrence window? → A: Matching dates within each recurrence period form one window bounded by the earliest and latest matching dates, inclusive; a period with one matching date has a one-day window, and a period with none has no occurrence.

### Session 2026-12-30

- Q: What happens when a recurring occurrence's window ends without completion? → A: It remains open and overdue until completed or explicitly skipped; it does not expire automatically. Only one unresolved occurrence is active for a task, so later scheduled dates do not replace it or create concurrent occurrences.
- Q: Which interfaces can skip a recurring occurrence? → A: Both the panel and assistant, through the shared backend.
- Q: What happens after an occurrence is skipped after several schedule dates have passed? → A: Skip the backlog and show the next scheduled occurrence strictly after the local date on which the user skips.
- Q: What date anchors an after-completion recurrence after completion or skip? → A: Use the local date of the completion or skip action as if it were the completion date. For `daily`/`interval_days`, advance by `interval` days. For `weekly` and `monthly` schedules, map that date to the non-empty recurrence period window with the smallest distance to its `[earliest, latest]` span (ties select the following window), anchor on that period, then add the configured whole-period interval. Missing monthly days and ordinals are clamped to the last/first valid day or matching weekday in the target month rather than skipped.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consistent Task Management Across Interfaces (Priority: P1)

As a household member, I want task operations made through the panel or assistant to follow the same rules and affect the same household tasks so that changing interfaces does not change the result.

**Why this priority**: Separate task behavior has caused drift and runtime errors. Consistent task outcomes are the central value of this feature.

**Independent Test**: Using two household members and an isolated test database, create or update equivalent tasks through each interface and retrieve them through the other. Compare the persisted task fields, applicable occurrences, and completion records.

**Acceptance Scenarios**:

1. **Given** the same household and task details, **When** a member creates a task through either interface, **Then** both interfaces retrieve the same task and schedule from the shared task system.
2. **Given** equivalent valid task requests through the two interfaces, **When** each is submitted, **Then** the same assignment, schedule, and domain outcome are persisted even if the interfaces format their responses differently.
3. **Given** an invalid assignment or schedule, **When** either interface submits it, **Then** the request is rejected without partially changing task data.

### User Story 2 - Clear and Consistent Assignment (Priority: P1)

As a household member, I want to choose whether a task is assigned to one member, shared, or unassigned, and understand that assignment in the panel and personal due list.

**Why this priority**: Assignment determines responsibility and due-task visibility, and the panel currently lacks clear assignment controls.

**Independent Test**: With two current household members, create individual, shared, and unassigned tasks through the panel. View the due date as each member and compare those results with assistant retrieval for the same member.

**Acceptance Scenarios**:

1. **Given** a member creating a task in the panel, **When** they choose individual assignment, **Then** they can select a current household member by readable name and the task displays that name rather than an internal identity.
2. **Given** a member creating a task, **When** they choose shared scope, **Then** the task is assigned to the household as a whole and applies to every current household member, while storing no single individual assignee; when they choose unassigned scope, the task has no member assignment. The panel clearly distinguishes the two scopes.
3. **Given** an individual task due on a selected date, **When** either interface retrieves the personal due list, **Then** only its assignee sees it.
4. **Given** a shared task due on a selected date, **When** either household member retrieves the personal due list, **Then** the task appears once and is clearly marked shared.
5. **Given** an unassigned task due on a selected date, **When** either member retrieves the personal due list, **Then** it is omitted from that personal due list but remains available to household task-management operations.

### User Story 3 - Matching Scheduling, Completion, and Skip (Priority: P1)

As a household member, I want due dates, intervals, recurrence, and completion to behave the same whichever interface I use so that one completion or schedule change is reflected throughout the household.

**Why this priority**: Recurrence and completion behavior are particularly prone to divergence and must be reliable across interfaces.

**Independent Test**: Through both interfaces, exercise single dates, inclusive due intervals, and supported recurring schedules with and without completion windows in an isolated database. Verify equivalent due results, overdue occurrences remaining actionable, interval-wide completion, explicit skip and recurrence progression, and the recorded completing member.

**Acceptance Scenarios**:

1. **Given** a task with a supported schedule, **When** either interface requests tasks for a date, **Then** both report the same eligible, incomplete occurrence according to the household's existing schedule rules.
2. **Given** a recurring task, **When** either interface creates, updates, retrieves, or completes it, **Then** recurrence validation and subsequent due dates follow the same supported recurrence rules.
3. **Given** a current household member completes an occurrence through either interface, **When** the other interface retrieves due tasks and history, **Then** it sees the same completion state and readable completing-member attribution.
4. **Given** an occurrence in an inclusive due interval has been completed, **When** either interface checks another eligible date in that interval, **Then** the occurrence is closed for the entire interval and repeated completion does not replace its original record.
5. **Given** a recurring task has a completion window, **When** either interface checks any date within that window, **Then** the same incomplete occurrence is eligible throughout the window; if it remains incomplete after the window ends, it remains open and overdue until completed or explicitly skipped. A later scheduled date does not expire or replace that occurrence, and the task does not accumulate multiple unresolved occurrences.
6. **Given** a recurring occurrence is overdue, **When** a household member completes it through either interface, **Then** the occurrence is completed and the next occurrence follows the recurrence mode. A fixed schedule keeps its calendar cadence and selects the next scheduled window after the action date; an after-completion interval uses the completion date as its anchor.
7. **Given** a recurring occurrence is unresolved, whether its window is still active or it is overdue, **When** a household member skips it through either interface, **Then** the occurrence is recorded as skipped and no longer appears as due; the next fixed-schedule occurrence is the first scheduled window strictly after the skip date, so missed dates are not replayed. For an after-completion interval, the skip date is used as the completion date.
8. **Given** an after-completion task recurs every two weekends and its scheduled window was Saturday/Sunday the 5th/6th, **When** it is completed or skipped on Thursday the 10th, **Then** the next window starts Saturday the 26th. **When** it is completed or skipped on Monday the 7th, **Then** the next window starts Saturday the 19th. If the action date is equally close to the preceding and following weekends, use the following weekend.
9. **Given** a recurring rule has an inclusive `until` date, **When** its final scheduled occurrence remains unresolved after that date, **Then** that occurrence remains overdue and can still be completed or skipped; resolving it does not create another occurrence beyond `until`.

### User Story 4 - Reusable Operations and Safe Evolution (Priority: P2)

As a maintainer, I want the panel and assistant to call reusable household task operations without making the panel depend on assistant-specific tools so that the panel can grow into a broader task-management experience.

**Why this priority**: A reusable backend prevents future panel capabilities from creating another set of task rules or being limited by the assistant's interface.

**Independent Test**: Map every current assistant task capability to a reusable operation and verify both interfaces can call the appropriate operations without routing panel behavior through assistant-only response or confirmation logic.

**Acceptance Scenarios**:

1. **Given** the current assistant capabilities, **When** the shared operation inventory is reviewed, **Then** member lookup, task search/list, create, due retrieval, completion, update, deletion, and completion history each have a reusable operation.
2. **Given** a future panel-only capability, **When** it is added, **Then** it can build on shared task rules and operations without requiring a corresponding assistant tool or an assistant-specific request format.
3. **Given** a legacy duplicate implementation or deployment step, **When** its callers are inventoried, **Then** it is retired only after required callers, Pyscript entrypoints, service contracts, and deployment paths are confirmed to remain supported.
4. **Given** deployment documentation is updated, **When** an operator follows it, **Then** it identifies the canonical task backend and required interface adapters while preserving the configured database path and data.

### User Story 5 - Operational Visibility (Priority: P2)

As a maintainer, I want a safe Home Assistant-native way to check service readiness, observe basic operation metrics, and receive critical failure alerts so that I can diagnose backend problems without exposing household data.

**Why this priority**: The shared service surface must be operable in Home Assistant, and failures must be diagnosable without logging private task or member details.

**Independent Test**: With a temporary database and mocked Home Assistant notification service, verify the read-only status action reports readiness and bounded metrics, critical failures are alerted, and logs/results contain no raw identities or task details.

**Acceptance Scenarios**:

1. **Given** the canonical database exists and is readable, **When** an authenticated member requests operational status through the existing panel dispatcher, **Then** the response reports readiness and basic metrics without exposing the database path or household data.
2. **Given** operational status is requested, **When** current membership cannot be verified because the configured database is unavailable, **Then** the request fails explicitly without returning status/metrics or creating/modifying a database file, and the critical failure is alerted through the configured Home Assistant channel.
3. **Given** a current member has been verified, **When** the subsequent read-only readiness probe fails, **Then** operational status reports not-ready without exposing the database path or raw exception details.
4. **Given** a critical backend or adapter failure occurs, **When** the service records the failure, **Then** it emits a structured, identity-free log and sends an alert through the configured Home Assistant notification service; ordinary validation and authorization rejections do not alert.

### Edge Cases

- The Home Assistant caller has no identity, is not a current household member, or requests an individual assignment to an unknown member.
- Equivalent requests use invalid, conflicting, or unsupported schedule fields; neither entrypoint may leave partial task changes.
- A completion is repeated or races with another member's completion; the original completion time and actor remain unchanged.
- A recurrence rule includes an inclusive end date or a calendar date/ordinal that does not exist; both interfaces follow the same recurrence contract. A missed recurrence window remains overdue, while explicit skip advances according to the recurrence mode and skips scheduled backlog before the skip date.
- A recurrence is windowed or unwindowed, completion-relative or fixed; neither a window end nor a missed recurrence date automatically completes, expires, or skips its occurrence.
- Skip is requested for a non-recurring task, a future occurrence whose window has not started, an unknown occurrence, or an occurrence already completed/skipped; the operation returns an explicit error and does not alter task state.
- A legacy caller still uses a task service or deployment path considered for retirement.
- A deployment's resolved database path differs from a local Pyscript default; both adapters must use the configured authoritative path.
- Operational status is requested while the configured database is missing or unreadable, or the configured notification service is unavailable; membership verification fails closed, failures remain explicit, and the health check never creates a database.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Before changing task behavior or retiring code, maintainers MUST inventory the panel and assistant entrypoints, their public service contracts, current task operations, duplicate implementations, existing callers, and deployment steps.
- **FR-002**: The existing `todo_system` backend MUST be the sole authority for task domain rules, recurrence behavior, and task storage used by both the Home Assistant panel and assistant actions.
- **FR-003**: The shared backend MUST provide reusable operations for every current assistant capability: household-member lookup, task search/list, task creation, due-task retrieval, occurrence completion, task update, task deletion, and task completion history. It MUST also provide the recurring-occurrence skip operation specified in FR-022.
- **FR-004**: Shared operations MUST support the task filters, result information, and outcomes required by the current assistant task contract while remaining callable without an assistant-specific request or response format.
- **FR-005**: The panel MUST be able to call every shared operation that supports a current assistant task capability directly through its Home Assistant adapter, without an assistant-only wrapper. Panel-specific capabilities MUST be able to extend those operations and domain rules without being constrained by assistant-only actions or response schemas. This does not require adding a panel view for every operation in this feature.
- **FR-006**: Platform adapters MAY translate authenticated Home Assistant requests, operation parameters, results, and errors, and assistant adapters MAY retain assistant-specific interaction behavior such as confirmation and response formatting. Adapters MUST delegate task validation, assignment rules, schedule rules, recurrence calculations, and persistence to the shared backend.
- **FR-007**: Both interfaces MUST apply the same household identity and membership rules. Only a current authenticated household member may perform household task operations; identity supplied as ordinary task parameters MUST NOT be treated as proof of membership.
- **FR-008**: The panel MUST let a user choose individual, shared, or unassigned task scope. Individual assignment MUST select a current household member by readable name. Shared scope MUST mean the task is assigned to the household as a whole and applies to every current member for due visibility and occurrence completion, while storing no single individual assignee ID. Unassigned scope MUST mean that no member is assigned. The panel MUST label shared tasks clearly and distinguish them from unassigned tasks.
- **FR-009**: Personal due-task retrieval MUST show individual tasks only to their assignee, shared tasks once to every current household member, and no unassigned tasks. This presentation rule MUST NOT limit household task-management permissions outside the personal due list.
- **FR-010**: Both interfaces MUST use the same supported schedule validation and recurrence behavior, including daily, weekly, monthly, and custom interval rules; fixed scheduling and valid completion-relative intervals; inclusive due windows and recurrence end dates; clamped missing monthly calendar dates/ordinals (last/first day of the month for `bymonthday`, last/first matching weekday in that month for `bysetpos`, for both `fixed_interval` and `after_completion`); and compatibility with existing supported recurrence data. Recurring tasks MUST support inclusive completion windows, with an occurrence eligible throughout its window. A window end MUST NOT expire or automatically advance an incomplete occurrence; it remains open and overdue until completion or explicit skip. At most one unresolved occurrence may exist per task.
- **FR-011**: Both interfaces MUST use the same occurrence-completion behavior and record the authenticated completing member. Completion history and task results MUST use readable member names and MUST NOT expose internal Home Assistant user IDs. A repeated or concurrent completion MUST report that the occurrence is already completed and MUST preserve the original completion record and actor.
- **FR-012**: Search/list filters, partial updates, explicit field clearing, deletion outcomes, completion history, and invalid-operation handling MUST follow the existing task contracts through shared operations. Assistant-only interaction safeguards MAY be enforced by the assistant adapter without duplicating task-domain behavior.
- **FR-013**: Preserve the panel's `pyscript.handle_request` contract and the existing eight named `pyscript.todo_*` response-only service contracts and assistant script contracts, and add the named `pyscript.todo_skip_occurrence` response-only service for the new shared skip operation. Register the panel and assistant services as direct top-level service functions in the deployed `ha/pyscript/todo_services.py`; do not replace the named assistant services with a generic action selector. The panel's task capabilities MUST NOT be implemented by exposing an assistant-specific interface as its only backend interface.
- **FR-014**: Before retiring any duplicate module, deployment artifact, or test reference, inventory its callers and compatibility requirements. Move assistant service validation/domain behavior into the appropriate `todo_system` domain modules, and keep only interface-specific translation and assistant interaction safeguards in the corresponding service functions in `ha/pyscript/todo_services.py`. The deployed `ha/pyscript/` directory remains required, but the `ha/pyscripts/` Python package MUST NOT be a runtime dependency; migrate its remaining callers and tests, remove its deployment references, and retire stale deployed copies only after the replacement services pass compatibility checks.
- **FR-015**: The configured database path and existing database data MUST be preserved. Consolidation alone MUST NOT move, recreate, or migrate the database. Where a resolved backend `DB_PATH` is authoritative, every adapter MUST pass that resolved path explicitly to storage operations rather than relying on another module's default.
- **FR-016**: Automated tests MUST exercise both interface service surfaces in the canonical Pyscript entrypoint against isolated temporary databases and verify equivalent operation outcomes, persisted results, assignment visibility, identity handling, recurrence, completion and skip attribution, skip progression, and explicit errors. Tests MUST NOT inspect or modify production database data.
- **FR-017**: Deployment documentation and the assistant quickstart MUST describe the canonical backend, the single required Pyscript service entrypoint, deployment and reload/verification steps, compatibility service contracts, and preservation of the existing configured database path. They MUST NOT require deploying importable assistant modules under `/config/pyscript/modules/pyscripts/` and MUST NOT instruct operators to move, copy, recreate, or migrate the database as part of consolidation.
- **FR-018**: This feature MUST establish reusable operations and deliver the explicitly specified panel assignment and shared-task presentation behavior; it MUST NOT require every future panel view or panel-only capability.
- **FR-019**: Features 001 and 002 remain the source of their existing user-facing requirements. This feature adds cross-interface consistency and architecture requirements without rewriting those features' product scope.
- **FR-020**: The implementation MUST remove runtime imports of `pyscripts.assistant_actions`, `pyscripts.todo_services`, and other `ha/pyscripts/` package modules from the assistant service path. The corresponding top-level `ha/pyscript/assistant_actions.py` entrypoint and deployed `pyscripts` module bundle MUST be retired as duplicate service providers only after the migrated `todo_services.py` services and rollback procedure are verified.
- **FR-021**: The canonical Pyscript entrypoint MUST emit structured operation logs
  for both service surfaces with a fixed operation label, outcome, and elapsed
  time, without raw Home Assistant IDs, member/task names, request payloads, or
  other household data. It MUST expose a read-only `get_operational_status`
  action through the existing `pyscript.handle_request` dispatcher; it MUST
  first verify the caller as a current household member using the canonical
  database and then check readiness against the resolved canonical path
  without creating or modifying the database. It MUST NOT reveal the path or
  private data. Only after membership verification succeeds may the result
  contain `status` (`ready` or `not_ready`) and metrics keyed by fixed
  surface/operation labels. If membership cannot be verified, the action MUST
  return an explicit error without status or metrics; it MUST NOT relax the
  current-member rule. The fixed labels MUST use
  `panel:<supported panel action>`, `assistant:<one of the nine named service
  functions>`, or `panel:invalid_action`; labels MUST NOT contain request data.
  For each label, the trailing-five-minute metrics MUST contain request count,
  error count, error rate (`error_count / request_count`, or zero when there
  were no requests), mean and maximum latency in milliseconds, and throughput
  in requests per minute (`request_count / 5`). Error metrics include all
  failed or denied requests, including expected validation and authorization
  rejections; alerts do not. Metrics are process-local and reset on Pyscript
  restart. Critical backend initialization, database availability, or
  unexpected adapter failures MUST be sent to the configured Home Assistant
  notification service with identity-free diagnostic context. Use the fixed
  failure categories `backend_initialization`, `database_unavailable`, and
  `unexpected_operation_failure`. Deduplicate alerts so repeated incidents
  are alerted at most once per category in five minutes; continue logging and
  counting suppressed failures. Expected validation and authorization
  failures MUST NOT alert.
  Notification-delivery failures MUST be logged explicitly and MUST NOT hide
  the original service failure. Operational status adds no Pyscript service;
  `todo_skip_occurrence` is the only new named service in this feature. No new
  database or external observability dependency is introduced.

- **FR-022**: The shared backend MUST provide an authenticated `skip_occurrence` operation callable through the panel's existing `pyscript.handle_request` dispatcher and a new `todo_skip_occurrence` assistant service. The new assistant service MUST be a direct top-level response-only service in `ha/pyscript/todo_services.py`; all eight existing assistant service contracts MUST remain supported. Skip MUST be limited to a due, unresolved recurring occurrence (its window has started or it is overdue), persist the skipped state and authenticated actor, and return an explicit outcome. Invalid, future, completed, or already-skipped occurrences MUST fail explicitly without changing state.
- **FR-023**: A skipped occurrence MUST stop appearing as due. For fixed recurrence, the next occurrence MUST be the first scheduled window whose start is strictly after the local skip date, skipping any scheduled backlog. For an after-completion recurrence, the skip date MUST be treated as the completion date. Completion-relative progression after actual completion MUST use the same date-anchor rules. All recurrence modes MUST honor inclusive `until`; if resolving an occurrence would leave no scheduled occurrence on or before `until`, there MUST be no next occurrence.
- **FR-024**: Completion-relative (`after_completion`) recurrence MUST support all canonical recurrence patterns: `daily`/`interval_days` (advance by `interval` days from the local completion or skip date), `weekly` (any `byweekday`), and `monthly` (`bymonthday` or `byweekday`+`bysetpos`). For `weekly` and `monthly` rules, map the local completion or skip date to the period window `[earliest, latest]` with the smallest day-distance to its span, anchor on that period, and add the configured whole-period interval. When the date is equally distant from the preceding and following period windows, the following window MUST be selected. Missing monthly days/ordinals clamp to the last/first valid day or matching weekday in the target month. For an every-two-weekends rule, completion or skip on Thursday the 10th after a 5th/6th window produces a 26th next start; action on Monday the 7th produces a 19th next start.

### Key Entities *(include if data involved)*

- **Household Member**: A current member associated with an authenticated Home Assistant identity and a readable name used for assignment and completion attribution.
- **Task**: A household chore with title, details, assignment scope, optional individual assignee, schedule, and active state.
- **Occurrence**: A task instance eligible throughout its date window, with open, completed, or skipped state. An incomplete recurring occurrence remains open and overdue after its window ends until it is completed or skipped.
- **Recurrence Rule**: The supported schedule pattern governing when a recurring task becomes eligible, including its recurrence mode, completion window, and optional inclusive end date.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: All eight existing assistant task capabilities and the new skip capability map to reusable shared operations that the panel can call without invoking assistant-only interaction logic, and automated adapter tests directly invoke every operation callable from the panel.
- **SC-002**: Cross-interface automated tests pass for 100% of the valid and invalid cases enumerated in the Cross-Interface Test Matrix below. Each case is exercised through both adapters; equivalent normalized outcomes are required, and rejected mutations leave persisted state unchanged.
- **SC-003**: For two or more household members, automated acceptance tests pass for all three assignment scopes, verifying individual visibility, shared visibility exactly once per member, omission of unassigned tasks from personal due lists, readable labels, and completion attribution.
- **SC-004**: Recurrence tests verify at least five successive eligible dates for each supported recurrence pattern and cover fixed and completion-relative behavior, windowed and unwindowed recurrence, overdue occurrences remaining open, explicit skip, fixed-schedule backlog skipping, after-completion date anchoring, nearest-window/tie behavior across daily, weekly, and monthly rules, inclusive end dates, clamped missing monthly dates/ordinals, and existing recurrence compatibility through both interfaces.
- **SC-005**: All cross-interface database tests use isolated temporary databases and explicitly resolved database paths; verification confirms the configured production database path and data are not changed by consolidation.
- **SC-006**: Deployment documentation and the assistant quickstart identify the canonical backend and every required deployed adapter, and contain no instruction to move or recreate the configured database.
- **SC-007**: The `ha/pyscripts/` runtime package and its deploy/test references are removed only after all callers are migrated and automated compatibility tests pass for the panel dispatcher, all eight existing named assistant services, and the new skip service; all existing public service contracts remain available from the canonical entrypoint.
- **SC-008**: In a panel end-to-end acceptance journey with two participating household members, each member can correctly identify individual, shared, and unassigned scope; both see the shared task exactly once, and either member can complete it so it disappears from both due lists with readable completion attribution.
- **SC-009**: Operational-status tests verify the current-member check occurs
  before status/metrics are returned; membership-verification failure returns
  an explicit error with no status payload and never creates/modifies a
  database. After successful membership verification, the action returns the
  `ready`/`not_ready` status and specified per-label request count, error
  count/rate, mean/max latency, and requests-per-minute metrics for the
  trailing five minutes. Tests also verify identity-free structured logs,
  critical alerts at most once per category per five minutes, no alerts for
  expected validation or authorization rejections, and explicit notification
  delivery failure without masking the original failure.
- **SC-010**: Skip tests pass through both service surfaces for windowed and
  unwindowed recurrences, fixed and completion-relative rules, overdue
  occurrences, the final occurrence after `until` producing no successor, and
  the specified nearest-weekend examples; invalid skip attempts leave
  persisted task and occurrence state unchanged.

### Cross-Interface Test Matrix (SC-002)

Every listed case is part of the SC-002 denominator. For each case, run equivalent requests through the panel dispatcher and the named assistant operation using separate, identically seeded temporary databases. Compare normalized outcomes and persisted state. For invalid mutations, assert explicit equivalent error categories and unchanged state. Concurrency cases use both surfaces against an isolated shared database and verify the same first-write-wins invariant.

| Case IDs | Valid cases | Invalid cases |
|---|---|---|
| Assignment | AS-01 individual assignment to a current member; AS-02 shared task assigned to the household as a whole, applies to every current member, and has no individual assignee ID (the assistant result lists all current member names); AS-03 unassigned task has no member assignment and is omitted from personal due lists | AS-04 unknown assignee; AS-05 non-member assignee; AS-06 shared or unassigned scope with an individual assignee |
| Schedule | SCH-01 single date; SCH-02 inclusive date interval; SCH-03 daily recurrence; SCH-04 weekly recurrence with multiple matching dates in one window; SCH-05 monthly recurrence by day; SCH-06 monthly recurrence by weekday/ordinal, including skipped missing dates; SCH-07 fixed custom interval; SCH-08 completion-relative interval; SCH-14 after-completion Saturday/Sunday windows anchor Thursday the 10th after a 5th/6th window to the 26th and Monday the 7th to the 19th, with equal-distance ties selecting the following weekend; SCH-15 the inclusive `until` occurrence is generated, remains actionable if unresolved after the cutoff, and resolving it produces no later occurrence | SCH-09 incomplete date interval; SCH-10 end date before start date; SCH-11 malformed recurrence; SCH-12 unsupported recurrence; SCH-13 inclusive `until` earlier than the schedule start |
| Completion | CMP-01 first completion of an eligible occurrence; CMP-02 repeat returns already-completed and preserves the original record; CMP-03 concurrent attempts preserve the first actor and timestamp | CMP-04 missing or non-member authenticated caller |
| Skip | SKIP-01 skip an overdue windowed occurrence and keep it visible until skip; SKIP-02 skip an unresolved occurrence while its window is active; SKIP-03 skip an unwindowed recurring occurrence; SKIP-04 fixed recurrence skips all scheduled backlog and selects the first window after the skip date; SKIP-05 after-completion daily recurrence uses the skip date; SKIP-06 every-two-weekends recurrence maps Thursday the 10th after a 5th/6th window to the 26th and Monday the 7th to the 19th, with ties mapped forward; SKIP-07 successful skip records the authenticated actor and hides raw IDs; SKIP-08 skipping the final occurrence after `until` returns no next occurrence | SKIP-09 reject a non-recurring task; SKIP-10 reject future, completed, already-skipped, or unknown occurrences without mutation; SKIP-11 missing or non-member authenticated caller |
| Update | UPD-01 partial update preserves omitted fields; UPD-02 explicit field clearing | UPD-03 unknown/non-member assignee; UPD-04 invalid resulting schedule, with no partial update |
| Deletion | DEL-01 delete an existing task and its dependent data according to the existing contract | DEL-02 unknown task returns the existing explicit not-found outcome |
| Search/list | SRCH-01 matching supported filters return the same bounded result; SRCH-02 valid query with no matches returns the same empty result | SRCH-03 malformed query returns an explicit validation error; SRCH-04 non-positive limit returns an explicit validation error |
| History | HIST-01 completed records show a readable current member name; HIST-02 legacy actor-less records show unknown attribution | HIST-03 unknown task returns the existing explicit not-found outcome |
| Privacy (applies to all valid result cases above) | PRIV-01 member, task, due, search/list, completion, and history responses contain no raw Home Assistant user IDs | — |

## Assumptions

- The existing `todo_system` package and configured database are the source of truth; code consolidation does not require a new service, database, login system, or database relocation.
- Features 001 and 002 define existing product behavior and public contracts. Any necessary cross-interface consistency updates are limited to the behavior explicitly covered here.
- The assistant may keep its own user-facing response format and confirmation flow, provided task-domain rules remain in the shared backend.
- Skip is an explicit resolution of an overdue recurring occurrence, not a completion; its authenticated actor and date are retained with the occurrence for audit and schedule progression.
- The panel may expose additional operations and views later; this feature does not require implementing all future panel capabilities.
- A source and caller inventory will be completed before implementation removes or retires any existing service, module, or deployment step. The accepted target architecture is one deployed Pyscript service file, not preservation of the `ha/pyscripts/` package.
- The Home Assistant deployment provides a configured notification service for critical operational alerts. Metrics are process-local, bounded to the trailing five-minute window, and reset when the Pyscript service process restarts; they are diagnostic rather than durable audit data.
