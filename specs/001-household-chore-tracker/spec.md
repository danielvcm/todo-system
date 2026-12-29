# Feature Specification: Household Chore Tracker

**Feature Branch**: `001-household-chore-tracker`

**Created**: 2026-06-13

**Status**: Draft

**Input**: User description: "I want an web app to track me and my wife's house chores. I want to be able to set recurrent tasks and to set a due date or a due interval (like it can be completed from june 14th until june 17th). I'd also like to have a due today view, so I would not be overwhelmed by the backlog."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Due Today (Priority: P1)

As a household member, I want a focused "Due Today" view so I only see tasks I need to address today and am not overwhelmed by older backlog items.

**Why this priority**: Reduces cognitive load and makes daily chores actionable.

**Independent Test**: Open the app on a given date where tasks exist with various due ranges and recur patterns; confirm the Due Today view shows exactly those tasks whose due interval includes the date or whose recurrence yields an occurrence on that date.

**Acceptance Scenarios**:

1. **Given** several tasks (single-date, interval, recurring), **When** viewing "Due Today", **Then** only tasks applicable to today's date are listed.
2. **Given** a task with an interval (start = 2026-06-14, end = 2026-06-17), **When** date is 2026-06-16, **Then** the task appears in Due Today and can be completed.
3. **Given** a shared task due on the current date, **When** any household member views "Due Today", **Then** the task appears once with a shared indicator and can be completed by any member.
4. **Given** an unassigned task due on the current date, **When** a household member views "Due Today", **Then** the task does not appear because it is not assigned to a user.
5. **Given** an individual task due on the current date, **When** the assigned user views "Due Today", **Then** the task appears with the assignee's name and an individual indicator.
6. **Given** an individual task due on the current date, **When** another household member views "Due Today", **Then** the task does not appear in that member's personal due summary.

### User Story 2 - Create Recurrent Task (Priority: P1)

As a household member, I want to create tasks that recur (daily, weekly, monthly, or custom) so I don't have to recreate routine chores.

**Why this priority**: Core time-saver and central to household chore management.

**Independent Test**: Create a recurring task with a simple rule (e.g., every Monday) and verify that occurrences are generated for future Mondays and the Due Today view includes them when appropriate.

**Acceptance Scenarios**:

1. **Given** a recurring task defined as "every Monday", **When** a Monday arrives, **Then** an occurrence is visible in Due Today or calendar views.
2. **Given** a valid task whose due date is today, **When** the user submits it successfully, **Then** the task is saved and appears in Due Today without requiring a manual reload.
3. **Given** the user is on the task creation screen, **When** they choose Back or Cancel, **Then** they return to Due Today and no task is created.

---

### User Story 3 - Flexible Due Interval (Priority: P2)

As a household member, I want to set a due interval (start and end) so a task can be completed anytime within a window rather than a single strict date.

**Why this priority**: Allows flexibility for chores that can be done anytime during a weekend or vacation window.

**Independent Test**: Create a task with a start and end date, confirm it appears in Due Today for each date in the inclusive range.

**Acceptance Scenarios**:

1. **Given** a task with interval 2026-06-14 → 2026-06-17, **When** on any date in that range, **Then** the task is listed as available to complete.
2. **Given** an interval task is completed on an eligible date, **When** a household member views Due Today on a later date in that interval, **Then** the task is not listed again.

### User Story 4 - Assign Tasks (Priority: P1)

As a household member, I want to assign a task to one household member, both members, or no one so that responsibility is clear in my personal due list.

**Why this priority**: Assignment determines which tasks belong in each member's Due Today summary and makes shared responsibility visible.

**Independent Test**: Create individual, shared, and unassigned tasks, then view Due Today as each household member; confirm the correct tasks and assignment labels appear, and any member can complete a shared occurrence for the household.

**Acceptance Scenarios**:

1. **Given** a user creates an individual task, **When** they select a current household member by name, **Then** the task is assigned to that member and the selected name is shown instead of a Home Assistant user ID.
2. **Given** an individual task is due today, **When** its assignee views Due Today, **Then** it appears with an individual indicator; **When** another household member views Due Today, **Then** it does not appear in that member's personal due summary.
3. **Given** a user creates a shared task, **When** any household member views Due Today on an eligible date, **Then** the task appears once in each member's view and any member can complete the occurrence for the household.
4. **Given** a user creates an unassigned task, **When** any household member views Due Today, **Then** the task does not appear in that member's personal due summary.
5. **Given** an authenticated household member manages a task outside the personal Due Today summary, **When** the task is assigned to another member, **Then** household task-management permissions remain unchanged.
6. **Given** a household member completes a shared occurrence, **When** a household member views task history, **Then** the history shows the completing member's readable name.
7. **Given** an occurrence has already been completed, **When** another completion is attempted, **Then** the system reports that it is already completed and preserves the original completion record and completer.

---

### Edge Cases

- Overlapping intervals and recurrence rules producing duplicate visible occurrences — system must dedupe display.
- Concurrent or repeated completion attempts — reject later attempts as already completed and preserve the original completion record.
- Recurrence rules with end-of-series dates; explicit excluded dates are deferred beyond the MVP.
- Timezone and DST edge cases for start/end boundaries.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Users MUST be able to create tasks with a title, optional description, an assignment scope (`individual`, `shared`, or `unassigned`), and one of the supported optional schedule forms. For an individual task, the user MUST select a current household member by name. Shared and unassigned tasks MUST NOT have an individual assignee.
- **FR-002**: System MUST support recurrence patterns: daily, weekly (by weekday), monthly (by day or by weekday-of-month), and custom interval-based recurrence (every N days/weeks/months).
- **FR-003**: System MUST allow setting a due interval where one task occurrence is eligible for completion on any date from `start_due_date` through `end_due_date` inclusive. Completing it on any eligible date MUST complete the occurrence for the entire interval.
- **FR-004**: System MUST provide a "Due Today" view that lists tasks with explicit due date equal to today, tasks whose interval includes today, and recurring tasks with an occurrence on today.
- **FR-005**: Users MUST be able to mark a task occurrence as completed; the system MUST record which household member completed it. A later completion attempt for the same occurrence MUST return an already-completed error and MUST NOT add another record or overwrite the original completer. For recurring tasks, the system MUST schedule (or leave) the next occurrence according to the recurrence rule.
- **FR-006**: System MUST deduplicate occurrences so that a single actionable item is shown per task per date.
- **FR-007**: The task form MUST let users choose individual, shared, or unassigned scope. Individual assignees MUST be selected from current household members by readable name, and task lists/details MUST show the assignment scope and readable assignee name(s), never a Home Assistant user ID.
- **FR-008**: System MUST allow viewing task history (completion records, including the completing household member's readable name) and basic filtering (by assignee, by date, by recurrence).

*Resolved decision*:

- **FR-009**: System MUST use a separate Home Assistant account for each household member and the authenticated Home Assistant identity for membership and assignment permissions. The app MUST NOT manage separate passwords or app-level login accounts.
- **FR-010**: The panel MUST follow the active Home Assistant theme, including using a dark appearance when Home Assistant is in dark mode.
- **FR-011**: Due Today MUST be a personal summary: show individual tasks only to their assignee, shared tasks to all current household members, and omit unassigned tasks. This presentation rule MUST NOT restrict household members' task-management permissions outside Due Today.

**Schedule validation**: A task has at most one schedule form: a single `due_date`, a due interval (`start_due_date` and `end_due_date`), a recurrence (`start_due_date` and `recurrence_rule`, optionally bounded by `recurrence_rule.until`), or no schedule. These forms MUST NOT be combined. `until` is inclusive.

**Household permissions**: Any authenticated household member may manage any household task outside the personal Due Today summary and assign a task to any current household member. Assignment scope filters the Due Today presentation only; it does not introduce an authorization boundary. No administrator or role hierarchy is required for the MVP.

## Security & Deployment Note

- Production deployments MUST ensure the SQLite database file is stored on encrypted storage (disk-level encryption, encrypted partition, or encrypted container) to meet the project's security requirements for data-at-rest. The implementation must document the required HAOS or host configuration and include a verification checklist in `quickstart.md`.

### Key Entities *(include if feature involves data)*

- **User**: household member identity; attributes: `id`, `name`, `display_name`, `ha_id` for the home assistant user id.
- **Task**: represents a chore template; attributes: `id`, `title`, `description`, `assignment_scope` (`individual`, `shared`, or `unassigned`), `assignee_id` (nullable; set only for individual tasks), `start_due_date` (for tasks with due interval or recurrence, nullable), `end_due_date` (nullable), `recurrence_rule` (nullable), `active`.
- **Occurrence**: a computed or persisted occurrence of a `Task` for a specific date; attributes: `task_id`, `date`, `status` (open/completed), `completed_at`, and `completed_by_user_id` (nullable until completed).
- **RecurrenceRule**: structured recurrence specification: type, interval, byDay/byMonth, endDate (nullable).

**Recurrence representation (MVP canonical format)**

- The `recurrence_rule` field MUST use a simple JSON object for MVP to simplify parsing inside Pyscript. Example:

```
{ "freq": "weekly", "interval": 1, "byweekday": [1], "until": "2026-12-31" }
```

- `freq` MUST be `daily`, `weekly`, or `monthly`; `interval` is a positive integer. Custom intervals use the corresponding frequency with `interval` greater than one. Weekly `byweekday` values use ISO weekdays (Monday = 1 through Sunday = 7). Monthly day-of-month rules use `bymonthday`, and monthly weekday-of-month rules use `byweekday` with `bysetpos` (1 through 5, or -1 for last). `mode` MAY be `fixed_interval` or `after_completion`; omitted mode means `fixed_interval`. `after_completion` is limited to custom intervals without weekday/month-day selectors. A missing calendar date or weekday ordinal is skipped, not clamped.
- Explicit excluded dates (`exdates`) are not part of the MVP rule format. End-of-series uses inclusive `until`.
- RFC-5545 `RRULE` string support MAY be added as an import/export convenience, but the internal canonical format for storage and service contracts is JSON as above. Update the data model and service contracts to reflect this canonical choice.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Users can create a task with either a due date or a due interval and see it appear in appropriate views within one interaction.
- **SC-002**: Due Today view shows only items applicable to the current date; pass-rate: 100% for automated tests covering representative cases (single-date, interval, recurrence).
- **SC-003**: Recurring tasks generate occurrences for future dates according to the rule; automated tests validate at least 5 successive occurrences for common recurrence types.
- **SC-004**: Users can mark an occurrence complete and the completion is persisted and visible in history within one minute.
- **SC-005**: In all assignment acceptance tests, Due Today shows individual tasks only to their assignee, shared tasks to all household members, and no unassigned tasks; a shared occurrence completed by any member is completed for everyone.

## Assumptions

- This feature targets a small household use case (1–6 members) for v1; scaling to large teams is out of scope for initial release.
- Notifications, rich reminders, mobile push, and external calendar integrations are out of scope for v1 and considered optional future work.
- Authentication model: each household member uses a separate Home Assistant account; the app relies on the authenticated Home Assistant identity and does not manage app-level credentials (per FR-009).
- Timezones will be handled by storing dates in local household timezone; cross-household timezone sharing is out of scope for v1.

## Clarifications

### Session 2026-06-13

- Q: Which account model should the MVP use (shared household vs separate logins)? → A: Separate logins for household members, implemented using their individual Home Assistant accounts (clarified 2026-12-29).

### Session 2026-12-28

- Q: Should recurrence rules support explicit excluded dates in the MVP? → A: No; defer exclusions and support inclusive end dates with `until`.
- Q: Can a recurring task also use a single due date or due interval? → A: No; recurring tasks use `start_due_date` and optional `recurrence_rule.until`.
- Q: What baseline household permissions apply? → A: Any household member can view and complete household tasks and assign them to any current household member; no role hierarchy.

### Session 2026-12-29

- Q: How should assignment scope affect Due Today? → A: Due Today is each user's personal summary: individual tasks appear only for their assignee, shared tasks appear for all current household members, and unassigned tasks are omitted. This does not restrict household task-management permissions outside Due Today.
- Q: Which login model should the MVP use? → A: Separate Home Assistant accounts per household member; use authenticated Home Assistant identity and do not manage app-level credentials.
- Q: How does completion work for a due interval? → A: One occurrence may be completed on any eligible date; completion closes it for the rest of the interval.
- Q: Should completion history identify who completed an occurrence? → A: Yes; record the completing household member, including for shared tasks.
- Q: Who can see and complete shared tasks in a household of up to six members? → A: All current household members can see and complete a shared task.
- Q: How should repeated or concurrent completion attempts behave? → A: Return an already-completed error for later attempts without changing the original completion record or completer.

## Readiness

This spec is ready for planning. Core flows (task creation and assignment, recurrence, due intervals, Due Today, and occurrence completion) are specified with testable acceptance scenarios.
