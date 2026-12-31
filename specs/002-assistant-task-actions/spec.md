# Feature Specification: Assistant Task Actions

**Feature Branch**: `002-assistant-task-actions`

**Created**: 2026-12-20

**Status**: Draft

**Input**: User description: "I have an assistant using Gemini and a Telegram bot integrated with Home Assistant. I want the AI to manage household tasks through specific actions for member lookup, task search, creation, retrieval, completion, update, deletion, and completion history. Tasks may be assigned to one member, shared by both, or left unassigned; either member can manage all tasks."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Create a Task Through the Assistant (Priority: P1)

As a household member, I want to ask the assistant to create a chore for either household member so I can record tasks without using the web frontend.

**Why this priority**: Task creation is the main way to capture new chores, and assigning to either person makes the assistant useful for the whole household.

**Independent Test**: Ask the assistant to look up the available household usernames, create a task for each by username, and verify that each task is saved once with the requested assignee and details.

**Acceptance Scenarios**:

1. **Given** a user asks for a task assigned to a household member, **When** the assistant does not yet know the available members, **Then** it retrieves the household username list before choosing an assignee.
2. **Given** the assistant has the member list and the user identifies one listed username, **When** the assistant creates a task with a title, **Then** the task is assigned to that member and the assistant confirms the task title and assignee.
3. **Given** a task request with an optional due date, due window, or recurrence, **When** the assistant creates it, **Then** the saved task retains the requested supported scheduling details.
4. **Given** a request with a missing title or an assignee that cannot be matched unambiguously to one listed username, **When** the assistant cannot safely determine the task details, **Then** it asks for the missing information and does not create a task yet.
5. **Given** a user requests a task shared by both household members, **When** the assistant creates it, **Then** it is marked shared and either member can complete its occurrence for both.

### User Story 2 - Identify Household Members (Priority: P1)

As a household member, I want the assistant to look up the current usernames that can be assigned a task so it can use the right person instead of guessing or relying on names hardcoded in its instructions.

**Why this priority**: Member discovery is required for reliable task assignment when the assistant does not already know the household's member identities.

**Independent Test**: Ask the assistant who can be assigned; verify it returns the household usernames currently known to the task system, without exposing internal user IDs.

**Acceptance Scenarios**:

1. **Given** the household users have been synchronized to the task system, **When** the assistant requests assignable members, **Then** it receives each member's current username, but not the internal task-system ID or raw Home Assistant user ID.
2. **Given** a member is not returned by the member lookup, **When** the user asks to assign a task to that person, **Then** the assistant asks for clarification or reports that the member is unavailable and does not guess an identity.

### User Story 3 - Retrieve Tasks Through the Assistant (Priority: P1)

As a household member, I want to ask the assistant what chores are due so I can review them in the same conversation where I manage other household tasks.

**Why this priority**: Retrieval lets household members get useful information from the assistant and verify that tasks were recorded or completed.

**Independent Test**: Ask for tasks due today and for a specified date; verify the returned uncompleted tasks match the existing task rules and include assignee information.

**Acceptance Scenarios**:

1. **Given** tasks with single-date, interval, and recurring schedules, **When** a user asks for tasks due on a date, **Then** the assistant returns only tasks applicable to that date.
2. **Given** no date is specified, **When** a user asks what is due, **Then** the assistant uses the household's current local date.
3. **Given** a task occurrence is already completed, **When** the user retrieves tasks for that date, **Then** the completed occurrence is omitted from the due-task list; completion history remains available through the task-history action.

### User Story 4 - Complete a Task Through the Assistant (Priority: P1)

As a household member, I want to tell the assistant that a chore is complete so the household's task list stays current without using the web frontend.

**Why this priority**: Completion is the core follow-through action and should work from the same assistant interface as task creation and retrieval.

**Independent Test**: Complete a specific task occurrence through the assistant, then retrieve tasks for that date and verify it is no longer listed as due while its completion remains persisted.

**Acceptance Scenarios**:

1. **Given** a task occurrence that has not been completed, **When** the user asks the assistant to complete that task for its due date, **Then** only that occurrence is marked complete and the assistant confirms the result.
2. **Given** a task or occurrence that cannot be uniquely identified, **When** the user asks to complete it, **Then** the assistant requests enough detail to identify the intended occurrence and does not complete another task.
3. **Given** a task occurrence that is already complete, **When** the user asks to complete it again, **Then** it remains completed without creating a duplicate occurrence.
4. **Given** a shared task occurrence, **When** either household member completes it, **Then** it is no longer listed as due for either member and its completion remains part of the task's shared history.
5. **Given** an unscheduled, non-recurring task, **When** the user asks to complete it without providing a date, **Then** the completion is recorded for the household-local current date without asking for a next due date.
6. **Given** a recurring task created with an `after_completion` rule, **When** the current occurrence is completed, **Then** the next occurrence is calculated automatically from that completion and the same task continues without requiring another task or a manually supplied next date.

### User Story 5 - Update a Task Through the Assistant (Priority: P2)

As a household member, I want to change an existing task's details so the task list stays accurate when plans or assignments change.

**Why this priority**: Updating is a common task-management need, but the core create, retrieve, and complete flows can be useful independently.

**Independent Test**: Update one field on an existing task using its task ID, verify the requested field changes, and verify all omitted fields remain unchanged.

**Acceptance Scenarios**:

1. **Given** a task ID returned by an assistant action and a valid field change, **When** the assistant updates the task, **Then** only the requested fields change and the result identifies the updated task.
2. **Given** an optional field such as assignee, due date, due window, or recurrence, **When** the user explicitly asks to clear it, **Then** the assistant clears that field without changing unrelated task details.
3. **Given** an unknown task ID, invalid update, or task that cannot be uniquely identified, **When** the user requests an update, **Then** the assistant reports the problem or asks for clarification and leaves the task unchanged.

### User Story 6 - Delete a Task Through the Assistant (Priority: P2)

As a household member, I want to remove a task that is no longer needed, while preventing accidental deletion.

**Why this priority**: Deletion completes the task-management lifecycle, but it is destructive and must be guarded by an explicit confirmation.

**Independent Test**: Request deletion of an identified task, verify the assistant summarizes the target and asks for confirmation, then confirm and verify only that task is deleted.

**Acceptance Scenarios**:

1. **Given** a task identified by a task ID and readable details, **When** the user requests deletion, **Then** the assistant states which task and completion history will be deleted and asks for explicit confirmation before calling the delete action.
2. **Given** the user confirms deletion of that task, **When** the assistant calls the delete action, **Then** that task is deleted and the assistant confirms the result.
3. **Given** the user declines, does not confirm, or the task ID is unknown, **When** deletion is requested, **Then** the task remains unchanged.

### User Story 7 - View Task Completion History (Priority: P2)

As a household member, I want to review completed occurrences for a task so I can see when it has been done.

**Why this priority**: Completion history adds useful context but is not required for day-to-day creation, due-task retrieval, or completion.

**Independent Test**: Request the history for a task ID with multiple completed occurrences and verify the returned dates and completion timestamps are accurate and paginated.

**Acceptance Scenarios**:

1. **Given** a known task ID with completed occurrences, **When** the user requests its history, **Then** the assistant returns only completed occurrences with their dates and completion timestamps.
2. **Given** a task with no completed occurrences, **When** the user requests its history, **Then** the assistant returns an empty history and a total of zero.
3. **Given** an unknown task ID or invalid pagination values, **When** the user requests history, **Then** the assistant returns an explicit error and no unrelated task history.

### User Story 8 - Find and List Existing Tasks (Priority: P2)

As a household member, I want the assistant to search tasks by title and filters or list tasks using filters alone so I can identify an existing task or review my unscheduled backlog without knowing its title.

**Why this priority**: Task search grounds later operations in real task IDs and lets household members review tasks by title, member, or schedule status without confusing the unscheduled backlog with tasks due today.

**Independent Test**: Search for a case-insensitive title fragment, list a member's tasks without a title query, and list unscheduled tasks without a title query; verify filters, stable IDs, empty results, ordering, and the ten-result cap.

**Acceptance Scenarios**:

1. **Given** tasks whose titles match the query with different casing, **When** the assistant searches, **Then** matching is case-insensitive and an optional username filter is also case-insensitive.
2. **Given** tasks assigned to a household member, **When** the assistant supplies that member's username without a title query, **Then** it receives that member's tasks, including shared tasks, and no tasks outside the username filter.
3. **Given** tasks with and without a due-date schedule, **When** the assistant requests unscheduled tasks without supplying a title query, **Then** it receives tasks with no single due date, due window, or recurrence schedule, regardless of assignment, and no scheduled tasks.
4. **Given** no title query and no username or unscheduled filter is supplied, **When** the assistant searches, **Then** it receives an explicit validation error rather than an arbitrary page of tasks, even if `schedule_status: any`, a reference date, or `include_completed: true` is supplied.
5. **Given** a task has an open scheduled occurrence and one or more completed occurrences, **When** the assistant searches, **Then** the result describes its nearest open occurrence in `matched_due_date`, including when that date is overdue; with `include_completed: true`, it also includes the completed occurrence nearest the reference date.
6. **Given** a task has completed occurrences but no open occurrence, **When** the assistant searches without `include_completed: true`, **Then** that task is omitted; when it searches with `include_completed: true`, **Then** the completed task is eligible with `matched_due_date: null` and its nearest completed occurrence details.
7. **Given** an unscheduled task has a completed occurrence, **When** the assistant searches with `schedule_status: unscheduled` and `include_completed: true`, **Then** the task is returned with `matched_due_date: null` and its completed occurrence nearest the reference date.
8. **Given** more than ten tasks match the supplied filters, **When** the assistant searches or lists tasks, **Then** it returns no more than ten, prioritizes open work, orders by proximity of the selected `matched_due_date` to the reference day, places tasks without a scheduled date after dated tasks within the same completion group, and indicates that results were truncated.
9. **Given** no tasks match the supplied filters, **When** the assistant searches or lists tasks, **Then** it returns an empty list without treating the result as an error.
10. **Given** multiple similar matching tasks, **When** the user intends to update or delete one, **Then** the assistant asks the user to select the exact task before acting.
11. **Given** the user asks what is due without specifying a date, **When** the assistant retrieves due tasks, **Then** it returns tasks applicable today and does not substitute the unscheduled backlog.
12. **Given** the assistant searches for a task's recurrence or schedule, **When** a matching task is returned, **Then** the result includes its description, assignment, configured schedule fields, recurrence rule, and selected due date so the assistant can answer without a separate due-task lookup.

### Edge Cases

- No listed household member matches the requested assignee.
- A request includes an invalid date, an invalid due window, or unsupported scheduling details.
- An update has no editable fields, an unknown field, or an invalid combination of schedule fields.
- A delete request has not received explicit user confirmation.
- A task ID is not known to the assistant or identifies no current task.
- A completion-history request exceeds a page boundary or has invalid pagination.
- A task search has more than ten matches, no date, or no scheduled due date to use for ordering.
- A task listing omits the title query, filters for unscheduled tasks, and includes tasks with different assignment scopes.
- A task listing omits the title query and uses only a username filter.
- A search has no title query and no username or unscheduled filter and must fail rather than list arbitrary tasks, including when `include_completed: true` or `schedule_status: any` is supplied.
- A recurring or due-window task has no occurrence due on the reference date but still has a schedule and must not be classified as unscheduled.
- An omitted title query and schedule filter match more than ten tasks and require truncation.
- A task has both completed and open occurrences; search should report the nearest open occurrence and, when requested, the nearest completed occurrence.
- A task has only completed occurrences and appears only when `include_completed: true`.
- An open occurrence is overdue and must remain eligible, with a past `matched_due_date`.
- An unscheduled task with completion history is omitted by default and included only with `include_completed: true`.
- Multiple tasks have similar titles and the requested task occurrence is ambiguous.
- The requested date has no applicable tasks.
- A completion request is repeated or refers to an occurrence that does not exist.
- A non-recurring task has no scheduled date when the user completes it.
- The assistant action fails; the user must receive an explicit failure rather than a success confirmation.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The assistant-facing task interface MUST provide separate, clearly described capabilities to list household members, search tasks, create a task, retrieve tasks for a date, update a task, delete a task, retrieve a task's completion history, and mark a task occurrence complete. Users and assistants MUST NOT need to select an operation through a generic free-form action name.
- **FR-002**: The member-list capability MUST return each household member's current username as synchronized to the task system. It MUST NOT expose internal task-system IDs or raw Home Assistant user IDs.
- **FR-003**: The create-task capability MUST accept a title and MUST support the currently available optional task details: description, assignment to an existing household member using a username returned by the member-list capability, shared assignment to both current household members, a single due date or inclusive due window, and recurrence using a positive interval in days plus a recurrence mode. A recurring task MUST receive its recurrence interval at creation and its start date MUST be the first occurrence date.
- **FR-004**: The create-task capability MUST resolve a supplied username to exactly one current household member. It MUST allow assignment to either household member and MUST reject unknown or ambiguous usernames without guessing.
- **FR-005**: A successful create-task request MUST create exactly one task and return enough information for the assistant to confirm its title, assignee username, and scheduling details.
- **FR-006**: The retrieve-tasks capability MUST return only uncompleted task occurrences applicable to a requested date, including their task details, assignment scope, readable assignee username(s), and scheduling details. Completed occurrences MUST be omitted from this due-task list and remain available through task history. If no date is provided, retrieval MUST use the household's current local date. It MUST NOT expose internal task-system IDs or raw Home Assistant user IDs.
- **FR-007**: The complete-task capability MUST identify the target task occurrence by task and due date, persist its completed state, and return a result that can be clearly confirmed to the user. If the date is omitted, it MUST infer a one-time task's stored due date or the active occurrence for `after_completion` recurrence. For fixed-interval and due-window tasks, it MUST use today's occurrence only when one is due today; otherwise it MUST request a date. An unscheduled, non-recurring task MUST record completion for the household-local current date.
- **FR-008**: Repeating a completion request MUST NOT create duplicate occurrences or change which task was completed. For an `after_completion` recurrence, completing an occurrence MUST automatically make the next occurrence due at the household-local completion date plus the configured interval; this MUST continue the same task and MUST NOT require the assistant to provide a next due date or create another task.
- **FR-009**: Missing, invalid, unsupported, or ambiguous inputs MUST produce an explicit, understandable failure or a request for clarification; they MUST NOT be reported as successful or cause an unintended task change.
- **FR-010**: Both household members MUST be authorized to use all assistant task actions on all household tasks; task assignment MUST NOT restrict who can update, delete, or complete a task. Actions MUST use the same household records and MUST NOT expose or modify data outside this household.
- **FR-011**: Each assistant-facing capability MUST describe its purpose, required and optional inputs, successful result, and expected failure cases so an assistant can select and use it reliably.
- **FR-012**: The update-task capability MUST identify its target by task ID and MUST change only explicitly supplied, supported fields. Omitted fields MUST remain unchanged; optional fields MUST be clearable explicitly, including recurrence through a dedicated clear option. Recurrence interval and mode MUST be provided as separate inputs. Assignment scope and assignee username MUST remain consistent. Invalid fields or values MUST leave the task unchanged.
- **FR-013**: The delete-task capability MUST identify its target by task ID, verify the task exists, and MUST NOT be called until the assistant has described the task and the deletion of its completion history and received the user's explicit affirmative confirmation. Cancellation or absence of confirmation MUST leave the task unchanged.
- **FR-014**: The task-history capability MUST identify its target by task ID and return only that task's completed occurrences, including due dates and completion timestamps. It MUST support bounded pagination and MUST NOT expose another task's history.
- **FR-015**: The task-search capability MUST match supplied title text case-insensitively and MAY filter by household username case-insensitively. A supplied title query MUST contain non-whitespace text. When the title query is omitted, at least one narrowing filter MUST be supplied: a household username or `schedule_status: unscheduled`; `schedule_status: any`, `reference_date`, and `include_completed` do not count as narrowing filters. No matches MUST return an empty list. By default, search MUST return scheduled tasks with an open occurrence and unscheduled tasks with no completed occurrence. Past-due open occurrences MUST remain eligible. The result MUST include the task's readable details and configured schedule fields, plus `matched_due_date` for the open scheduled date closest to an optional reference date (default: household-local today); the selected date MAY be in the past. When two scheduled dates are equally close, it MUST select the earlier date. It MUST return at most ten tasks, prioritize open work, order tasks by proximity of the selected due date, place tasks without a scheduled date after dated tasks in the same completion group, and indicate when results were truncated. When `include_completed: true`, it MUST include `completed_occurrence` details for matching tasks that have completed occurrences, whether or not they also have open work; this nested object MUST contain the completed occurrence closest to the reference date and its completion timestamp, with earlier dates breaking ties. It MUST also return completed-only tasks, including completed unscheduled tasks. Completed-only tasks MUST have `matched_due_date: null`; open tasks MUST retain the nearest open date in `matched_due_date`.
- **FR-016**: Recurrence MUST support both fixed intervals anchored to the start date and completion-relative intervals. For completion-relative recurrence, the first occurrence is due on the start date; no subsequent occurrence is due until the current occurrence is completed, after which the next due date is the completion date in the household timezone plus the configured interval.
- **FR-017**: A task MUST have an explicit assignment scope of `individual`, `shared`, or `unassigned`. `shared` means both current household members; completing a shared occurrence by either member MUST mark that single household occurrence complete for both. `individual` requires one existing household username; `unassigned` has no assignee.
- **FR-018**: The task-search capability MUST support a schedule-status filter with `any` as the default and `unscheduled` as an option. `unscheduled` MUST classify tasks with no single due date, due window, or recurrence schedule, independently of assignment and occurrence history; inclusion of completed unscheduled tasks MUST follow `include_completed`. An omitted title query MUST be allowed when a username or `schedule_status: unscheduled` filter is supplied, including when both are supplied. `schedule_status: any`, `reference_date`, and `include_completed` MUST NOT satisfy the narrowing requirement. A task with a due window or recurrence MUST be considered scheduled even when it has no occurrence due on the reference date. This filter MUST NOT change the date-based retrieval capability, whose omitted date continues to mean the household-local current date.

### Key Entities

- **Household Member**: An existing member who can be assigned a task.
- **Task**: A chore with a title and optional description, assignee, due date or due window, and recurrence.
- **Task Occurrence**: A task scheduled for a particular date, with an open or completed state.
- **Assistant Action**: A clearly described operation for household-member lookup, task search, task creation, due-task retrieval, task update/deletion, task completion-history retrieval, or occurrence completion.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In all acceptance tests for the two registered household members, a valid create request results in exactly one task assigned to the requested member, with a confirmation containing the task title and assignee username.
- **SC-002**: The retrieve action passes 100% of its acceptance tests for single-date tasks, due windows, recurring tasks, omission of completed occurrences, and dates with no uncompleted tasks.
- **SC-003**: A completed occurrence is omitted from the next due-task retrieval for that date within 60 seconds of the completion request and remains available through task history.
- **SC-004**: In all invalid or ambiguous-input tests, no unintended task is created or completed, and the assistant receives an explicit failure or clarification request.
- **SC-005**: For an unambiguous request containing the required details, a household member can find, create, retrieve, complete, update, delete, or inspect a task's completion history through the assistant without opening the web frontend.
- **SC-006**: The member-list action returns each household member's current username known to the task system and never returns internal task-system IDs or raw Home Assistant user IDs.
- **SC-007**: A valid update changes only the requested fields; invalid updates leave the task unchanged.
- **SC-008**: A task is deleted only after explicit user confirmation of the identified task; cancelled or unconfirmed requests do not delete it.
- **SC-009**: Completion-history results contain only completed occurrences for the requested task, with accurate pagination totals and no unrelated task data.
- **SC-010**: Task search matches case-insensitively, returns an empty list for no matches, never returns more than ten results, returns open work by default (including overdue work), and returns completed-occurrence summaries and completed-only tasks only when requested.
- **SC-011**: A shared task is shown as assigned to both current household members, and completing an occurrence as either member marks that occurrence complete for both.
- **SC-012**: Fixed-interval recurrence remains anchored to its start date; completion-relative recurrence creates no subsequent due occurrence before the current one is completed and schedules the next on the same task after the local completion date plus the configured interval, without requiring a next date from the assistant.
- **SC-013**: In all accepted undated, non-recurring completion tests, one completed occurrence is recorded for the household-local current date without requesting a future due date.
- **SC-014**: In all accepted completion tests without a supplied date, one-time and completion-relative tasks resolve to their scheduled occurrence date; fixed-interval and due-window tasks complete only today's occurrence when it is due and otherwise return an explicit request for a date.
- **SC-015**: In all accepted search tests, an omitted title query with a username filter returns only tasks matching that username, and an omitted title query with the `unscheduled` filter returns only tasks without a single due date, due window, or recurrence schedule, including assigned and unassigned tasks; completed unscheduled tasks appear only when `include_completed` is true. Both results are capped at ten with accurate truncation status.
- **SC-016**: A search with no title query, username filter, or `unscheduled` filter returns a validation error and does not return an arbitrary task list, even if `schedule_status: any`, a reference date, or `include_completed: true` is supplied.

## Assumptions

- Home Assistant, the Gemini assistant, and the Telegram bot are already configured; this feature provides task capabilities for the existing assistant integration rather than setting up those products.
- The two household members already exist in Home Assistant and have been synchronized to the task system's existing users table.
- Task creation and retrieval use the existing task fields while supporting the defined fixed-interval and completion-relative recurrence modes and existing due-window behavior.
- A retrieval request without a date means tasks applicable today in the household's local date.
- A completion request without a date infers a unique scheduled occurrence where possible. Completing an unscheduled, non-recurring task records that task's completion for today; a completion date is never a request to supply the next recurrence date.
- Both registered household members are authorized to use all assistant task actions for all household tasks.
- Existing recurrence rules without a `mode` use fixed-interval behavior. Completion-relative recurrence computes the next due date from the prior occurrence's local completion date; it does not create a new task row.
- A shared assignment applies to both current household members and has one global completion state per occurrence.
- Task search uses optional case-insensitive title substring matching, optional username and schedule-status filters, a maximum of ten results, and due-date proximity to a reference date that defaults to today locally. A query may be omitted only when at least one narrowing filter is supplied: a username or `schedule_status: unscheduled`. `unscheduled` means no single due date, due window, or recurrence schedule and is independent of assignment.
- The web frontend is not part of this feature; fixing or redesigning it is deferred.
- Task IDs from assistant create/retrieve/search results are the target identifiers for update, delete, completion, and history actions. The assistant must ask for clarification rather than infer an ID when the target is unknown.
- Existing recurrence rules without a `mode` are interpreted as fixed-interval rules for compatibility.
- Completion history means completed task occurrences only; it is not an audit log of task edits or deletions.
- Notifications and additional future system features remain out of scope.
