# Quickstart: Validate Assistant Task Actions

## Repository verification result

- **Target:** Home Assistant Core 2026.7 or newer, because this repository does not include a live Home Assistant instance or credentials.
- **Installed version:** Not verifiable from the repository environment; confirm it in the live instance under Settings > System > Repairs or About before deployment.
- **Action:** The deployment prerequisite is only satisfied after the installed Core version is 2026.7 or newer and exposes scripts as Assist AI tools.

This guide validates the task tools through the user's existing Home Assistant, Gemini, and Telegram setup. It does not configure a new bot, change the frontend, or move the SQLite database.

## Prerequisites

- Home Assistant Core 2026.7 or newer, with Assist available.
- Pyscript installed and the existing todo-system database and two household users available.
- Google Gemini configured as a Home Assistant conversation agent with **Device control** AI tools enabled.
- The existing Telegram bot route forwards messages to that Gemini conversation agent.
- An administrator can merge the scripts and expose them to Assist. Do not enable the broad administrator-only **Home Assistant** AI tool set just for these chore actions.

## Install the action definitions

1. Back up the Home Assistant configuration and the existing todo-system SQLite file.
2. Copy `.env.example` to `.env` in the repository root, set `HA_SSH_TARGET` to your SSH destination, and optionally set `HA_CONFIG_DIR`. Then run `./scripts/deploy_to_ha.sh --assistant-only` (or `./scripts/deploy_to_ha.sh` to also build and deploy the panel). Confirm that the sole Pyscript entry point `ha/pyscript/todo_services.py` is installed at `/config/pyscript/todo_services.py`, the canonical backend is under `/config/horacio_tailored_components/todo_system_backend/todo_system/`, and the script definitions are installed at `/config/scripts/assistant_actions.yaml`. Legacy `/config/pyscript/assistant_actions.py` and `/config/pyscript/modules/pyscripts/` copies are removed after backup. The authoritative database path remains `todo_system.config.DB_PATH` (`/config/horacio_tailored_components/todo_system_backend/data/todo.sqlite` or any existing `TODO_DB_PATH` override); neither deploy nor rollback moves, copies, or modifies the database. To roll back, run `./scripts/deploy_to_ha.sh --rollback /config/.todo_system_backups/<timestamp>` and reload Pyscript and scripts.
3. Configure `configuration.yaml` to load the deployed script file with `script: !include_dir_merge_named scripts/`. The deployed file defines the eight preserved assistant scripts plus `todo_skip_occurrence` at the top level and intentionally has no enclosing `script:` key. If using a single `scripts.yaml` included under `script:`, merge those entries into that file; the deploy helper does not overwrite it.
4. Reload Pyscript and Home Assistant scripts. Confirm `pyscript.handle_request`, the eight preserved `pyscript.todo_*` services, `pyscript.todo_skip_occurrence`, and their corresponding scripts are available.
5. Under **Settings > Automations & scenes > Scripts > [script] > Settings > Voice assistants**, expose only the nine todo-system scripts to Assist.
6. Verify that the Gemini conversation agent uses **Device control** and can see the script tools. Verify the Telegram route uses that same agent.

The `pyscript.todo_*` services are response-only and must be called with a
`response_variable`. For manual testing and Assist exposure, call the
corresponding `script.todo_*` wrapper (for example,
`script.todo_list_household_members`), which captures and returns the service
response. Calling a raw `pyscript.todo_*` service directly without a response
variable fails by design.

## Create-task smoke test

After reloading, run `script.todo_list_household_members` from **Developer Tools > Actions** and note one exact username. Then run `script.todo_create_task` first with:

```yaml
action: script.todo_create_task
data:
  title: "Assistant action smoke test"
  assignment_scope: unassigned
```

Confirm the script response has `status: ok`, one stable `task_id`, `assignment_scope: unassigned`, and an empty `assignee_usernames` list. Run it again with an individual assignment using a listed username and a valid `due_date`; confirm the returned username and date, and that each invocation created exactly one row. Also test a shared task and a valid recurrence created once with `start_due_date`, `recurrence_interval_days: 7`, and `recurrence_mode: after_completion`. Completing its first occurrence must expose the next due date automatically, without creating another task or asking for that next date. Finally try a nonexistent username, invalid date, and a one-sided due window; each must return `status: error` and leave task count unchanged.

## Validate the task flows

Use the actual Home Assistant usernames in the examples.

1. Ask Gemini who can be assigned a task.
   - Expected: the assistant calls the member-list tool and returns the current usernames. The tool result contains neither task-system IDs nor raw Home Assistant user IDs.
2. Ask Gemini to create an unassigned task with only a title.
   - Expected: one new task is saved, and the response includes its stable task ID and title.
3. Create one task for each household member by username, including a due date or due window.
   - Expected: the assistant uses the exact usernames from the lookup; each task is assigned to the requested member and the response identifies the assignee and schedule.
4. Create a shared task for both members and retrieve it as each household user.
   - Expected: both usernames are shown as assignees. When either member completes the occurrence, it is no longer returned as due for either member; its completion is available in shared task history.
5. Request tasks due today, then request them for a date containing a known single-date, interval, and recurring task.
   - Expected: only applicable uncompleted occurrences are returned, with IDs and readable assignees. An empty date, or a date whose occurrences are all complete, returns an empty list.
6. Complete one returned task by task ID, with or without the current occurrence's due date, then retrieve that date again. Also complete an unscheduled, non-recurring task without a date.
   - Expected: an omitted date is inferred from a unique task schedule; when ambiguous, the action requests a date instead of guessing. An unscheduled task records its completion for today. Repeating the completion does not create another occurrence. The date identifies the occurrence being completed, not a future recurrence. A completed occurrence no longer appears in due-task retrieval; review it through task history.
7. Try both recurrence modes.
   - Expected: fixed-interval occurrences remain anchored to the start date regardless of completion. For completion-relative recurrence, no next occurrence is due until the current one is completed, then the next due date is the household-local completion date plus the configured interval. The same task continues; no new task or manually provided next date is required.
   - Existing recurrence rules without an explicit mode continue using fixed-interval behavior.
   - Clear recurrence from a recurring task. Expected: recurrence stops, the next pending occurrence becomes a one-time due date, and completed occurrence history remains unchanged.
8. Search by a title fragment using different casing, with and without a username filter; list one member's tasks and unscheduled tasks without a title query; also search for no matches and for more than ten matches.
   - Expected: matches are case-insensitive; a query-less search requires a username or `schedule_status: unscheduled` filter; the `unscheduled` filter includes assigned and unassigned tasks with no single due date, due window, or recurrence schedule, but excludes scheduled tasks; no matches return an empty list; results include task details and full schedule configuration; results never exceed ten, open tasks rank before completed-only tasks, the matched due date uses the nearest open occurrence (including past-due dates), and overflow sets `truncated`.
   - Confirm a completed-only scheduled task and a completed unscheduled task are omitted by default, then returned with `include_completed: true`. Also confirm that a recurring task with both open and completed occurrences keeps its nearest open date in `matched_due_date` and includes the completed occurrence nearest the reference date in `completed_occurrence`. `include_completed: true`, `schedule_status: any`, and `reference_date` do not satisfy the narrowing requirement by themselves.
   - For query-less checks, run `script.todo_search_tasks` with `assignee_username` alone and then with `schedule_status: unscheduled` and no `query`. Confirm that an unfiltered request without `query` returns an explicit validation error. Tasks with a due window or recurrence must not appear in the unscheduled results, even when neither has an occurrence due on the reference date.
   - Ask what is due without specifying a date. Expected: the due-task action still returns tasks due today, not the unscheduled backlog.
9. Try an unknown or ambiguous username, invalid date, incomplete due window, and an invalid task/date combination.
   - Expected: the assistant asks for clarification or returns an explicit error; no unintended task or completion is persisted.
10. Use each household user's Home Assistant identity to search, retrieve, inspect history, complete, and update a task created or assigned to the other user. Also try deleting a disposable task created by the other user, after the assistant requests and receives explicit verbal confirmation.
   - Expected: both users can perform these actions regardless of task assignment. The requested update changes only supplied fields, omitted fields remain unchanged, explicit clearing works, and an invalid update leaves the task unchanged. Deletion succeeds only after confirmation and removes only the selected task.
11. Request completion history for that task, including a second page when enough completed occurrences exist.
   - Expected: only completed occurrences for that task are returned, newest due date first, with accurate `total`, `limit`, and `offset` values. A task with no history returns an empty page and zero total.
12. Ask to delete a task by ID.
   - Expected: the assistant identifies the task and explains that its completion history will also be deleted, then asks for explicit confirmation. Declining or not confirming leaves it intact; confirming deletes only that task.
13. Repeat member lookup, search, create, retrieve, complete, update, history, and verbally confirmed deletion through the existing Telegram conversation as each household user.
   - Expected: both users reach the same Gemini agent and can use the tools under the agreed household-wide permissions. If the Telegram path does not preserve each sender's identity or use this Gemini agent, record that as an integration prerequisite rather than adding a second task API.

## Frontend shared-assignment limitation

The existing React panel displays individual assignees but does not render the
new `assignment_scope: shared` value as two named household assignees. It should
continue to treat the task as accessible to both users, and the limitation does
not affect assistant actions, persistence, or shared completion behavior. This
phase deliberately does not broaden the frontend repair.

## Live acceptance execution record

The Gemini/Telegram acceptance procedure above is a deployment-time validation,
not a deterministic local test. In this repository environment it cannot be
executed until the live Home Assistant instance and credentials are available.
Record the date, Core/Pyscript versions, Gemini tool exposure, Telegram route,
and pass/fail result for each numbered flow in the operational record before
enabling the tools for regular use.

## Automated validation

From the repository root, run the focused Python tests for the action adapters and their SQLite behavior:

```bash
./.venv/bin/python -m pytest tests/unit/test_assistant_actions.py
./.venv/bin/python -m pytest tests/integration/test_assistant_actions.py
```

If the repository virtual environment does not exist yet, create it and install
pytest with `python3 -m venv .venv` and `.venv/bin/python -m pip install pytest`.
Invoke pytest through `.venv/bin/python` rather than relying on a global
`pytest` command.

The test cases should cover migration of existing assignment scopes, member lookup and omission of both internal user IDs from every assistant-facing result, case-insensitive task search and its ten-result cap/order, individual/shared/unassigned task assignment, task creation for both users by exact username, both recurrence modes, default/local-date retrieval, all due-date forms, shared completion by either user, wrong occurrence dates, repeated completion, partial updates and explicit clearing, invalid update atomicity, confirmation-gated deletion and its history effect, per-task history pagination, and error propagation. The Gemini/Telegram checks above require the configured Home Assistant instance and cannot be treated as deterministic local CI tests.
