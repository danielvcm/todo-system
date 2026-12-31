# Research: Assistant Task Actions

**Feature**: [Assistant Task Actions](./spec.md)  
**Date**: 2026-12-20

## Decisions

### 1. Expose purpose-specific Home Assistant scripts as AI tools

**Decision**: Provide one exposed script for each operation: list household members, search tasks, create a task, get tasks due on a date, complete a task occurrence, update a task, delete a task, and get a task's completion history. Give each script a specific name, a concise description, and descriptions for every input field. Use the script's returned result to report success or failure.

**Rationale**: Home Assistant's current guidance says scripts exposed to Assist become individual tools in the Device control set. The conversation agent receives script and field descriptions, and can receive the script's result. This is a direct match for the requested discoverable, specific actions. Member discovery is included because task assignment must use a valid household identity rather than a hardcoded name or a guess.

**Alternatives considered**:

- Expose the generic `pyscript.handle_request` dispatcher: rejected because the model would still need to choose an operation through a free-form action parameter.
- Use only ordinary exposed entities: rejected because the task operations require structured inputs and results rather than simple entity state or control.
- Enable the broad Home Assistant AI tool set: rejected as the default. It can perform arbitrary Home Assistant actions and is administrator-only; specific exposed scripts minimize the AI-facing surface.

**Sources**:

- [Exposing scripts to conversation agents that use AI](https://www.home-assistant.io/voice_control/exposing_scripts_to_llms/)
- [Home Assistant LLM AI tools](https://www.home-assistant.io/integrations/llm/)
- [Home Assistant scripts](https://www.home-assistant.io/docs/script/)

### 2. Use response-capable Pyscript services as the script implementation boundary

**Decision**: Register eight response-capable Pyscript services in the `pyscript` domain, with function names such as `todo_create_task`. The member-list service adapts existing `list_users`; task search adds a bounded read-only query over existing task records. The remaining services validate named inputs, call existing task functions, and return dictionary results. Search is capped at ten prioritized candidates. The update service allowlists mutable fields and preserves omitted fields. The delete service requires a separate explicit verbal confirmation before deleting an existing task. The history service returns completed occurrences for one task with bounded pagination. The Assist-exposed scripts call these services and return their results.

**Rationale**: Pyscript exposes decorated functions under the `pyscript` domain, supports response-capable services, and Home Assistant scripts can pass a service response to their caller. This avoids creating another server or replacing the existing business logic. Script field metadata alone does not enforce required inputs at runtime, so the service remains responsible for validation.

**Alternatives considered**:

- Replace the task storage/API layer: rejected because the existing SQLite entities and most task operations already exist; the finder can query those records without a new server or storage model.
- Return only an event and ask the script to wait for a correlated event: rejected because a synchronous service response is simpler and fits the action-tool response model.
- Add a new HTTP API or custom conversation-agent integration: rejected as unnecessary for eight operations supported by Home Assistant scripts and Pyscript services, with task search implemented as a read-only query over existing records.

**Sources**:

- [Pyscript service reference](https://hacs-pyscript.readthedocs.io/en/latest/reference.html) — `@service` registers functions in Pyscript's service domain and supports response dictionaries.
- [Home Assistant script responses](https://www.home-assistant.io/docs/script/#returning-a-response)

### 3. Use the Device control tool set and limit exposed capabilities

**Decision**: Expose only the eight member/task scripts to Assist, and use the Gemini conversation agent with Device control enabled. Do not require the administrator-only Home Assistant AI tool set for normal task use.

**Rationale**: Home Assistant documents that exposed scripts become tools within Device control, which can be used by non-admin users. Its separate Home Assistant tool set can reach all of Home Assistant and is limited to administrators. The narrow script surface follows the project's least-privilege principle.

**Alternatives considered**:

- Rely on administrator-only Home Assistant tools to discover and call arbitrary actions: rejected because it grants broader capabilities than the chore use case requires.
- Expose all task backend operations: rejected because user administration and non-task operations are outside this feature; only the eight named member/task actions are exposed.

**Sources**:

- [Home Assistant LLM tool sets and permissions](https://www.home-assistant.io/integrations/llm/#sets-of-ai-tools)
- [Google Gemini conversation agent](https://www.home-assistant.io/integrations/google_generative_ai_conversation/)

### 4. Keep Telegram as an existing transport, not a new integration

**Decision**: Reuse the user's existing Telegram-to-Home-Assistant/Gemini route. Validate that messages reach the same conversation agent and that its script tools are available. Do not add a new Telegram bot or expose Telegram credentials in the repository.

**Rationale**: Home Assistant's Telegram integration provides inbound events and outbound actions, but the spec says the bot is already integrated. The new feature is the task-action layer, not a Telegram integration rebuild.

**Alternatives considered**:

- Add a separate Telegram-to-task API: rejected because it duplicates Home Assistant's configured assistant route and creates another integration boundary.
- Assume a Telegram event automatically has the same permissions and tool access as an Assist request: rejected; the existing routing must be tested on the user's actual instance.

**Sources**:

- [Home Assistant Telegram bot integration](https://www.home-assistant.io/integrations/telegram_bot/)
- [Google Gemini conversation agent](https://www.home-assistant.io/integrations/google_generative_ai_conversation/)

### 5. Preserve task persistence and resolve assignees to existing users

**Decision**: Reuse the existing `users`, `tasks`, and `occurrences` tables, adding one migration for a task `assignment_scope` that distinguishes `individual`, `shared`, and `unassigned`. Existing tasks with an assignee ID migrate to `individual`; tasks without one migrate to `unassigned`. Expose a member lookup that returns each current username, but neither the internal task-system ID (`users.id`) nor the raw Home Assistant user ID. Create and update actions accept an exact username returned by that lookup and resolve it internally to the linked Home Assistant user ID. Require exactly one username match; reject unknown or duplicate matches.

**Rationale**: Usernames are synchronized from Home Assistant and are the values household members naturally use when assigning tasks. Current `list_users()` and task functions already support resolving them to existing Home Assistant IDs. The database uniquely constrains `ha_user_id`, but not `username`, so the adapter must enforce exactly one username match. An explicit assignment scope prevents shared tasks from being mistaken for unassigned tasks.

**Alternatives considered**:

- Accept arbitrary Home Assistant IDs as natural-language inputs: rejected because IDs are not useful to a conversational user and should not be exposed to the AI.
- Expose the internal numeric task-system ID as the assignment value: rejected because it is not meaningful to users and the assistant can use the synchronized username instead.
- Hardcode household names in the tool description: rejected because names can change and the model must use the current user records.
- Keep user lookup internal only: rejected because the assistant cannot safely select a current username without discovering the available members.
- Change recurrence storage: rejected because the project already documents canonical recurrence JSON.

### 6. Expose updates, deletion, completion history, and shared assignments with safeguards

**Decision**: Add separate update, delete, and task-history tools. Both household members may manage every task; assignment does not limit task permissions. Updates use a task ID and an allowlist of editable fields; omitted fields remain unchanged, explicit `null` clears supported optional fields, and invalid or incomplete schedule combinations do not persist. Delete uses a task ID and can be called only after the assistant has described the target and received explicit verbal confirmation in a separate turn. Deletion also removes the task's occurrence/completion history. History is scoped to one task ID and returns completed occurrences only, with bounded `limit`/`offset` pagination. A shared task applies to both household members and has one global completion state per occurrence, so either member's completion closes it for both.

**Rationale**: The repository already has `update_task`, `delete_task`, and `get_task_history`, but their low-level interfaces are not sufficient as AI contracts. The update function accepts arbitrary field names, deletion is destructive, and history needs a clear per-task scope. Separate typed services can validate these operations without exposing the generic dispatcher. The existing occurrence key `(task_id, due_date)` already provides one completion state per shared occurrence.

**Alternatives considered**:

- Expose the backend functions directly: rejected because update accepts arbitrary fields, delete has no confirmation protocol, and history pagination needs input validation.
- Treat task history as a general audit log: rejected because the existing backend only stores completed occurrences, not edit/delete events.

### 7. Add bounded task search and explicit recurrence modes

**Decision**: Add a read-only task finder using case-insensitive substring matching on title and an optional case-insensitive username filter. Return an empty list for no matches and at most ten candidates, with `truncated` set when more exist. Sort uncompleted relevant occurrences first, then by the nearest scheduled due date to a reference date (default: household-local today); put undated tasks after dated tasks within the same completion group. Support fixed-interval and completion-relative recurrence modes in the existing recurrence-rule JSON. Existing rules without a mode remain fixed-interval. Completion-relative recurrence starts on `start_due_date`; after an occurrence is completed, schedule the next due date at the household-local completion date plus `interval_days`.

**Rationale**: The finder supplies task IDs needed by update, delete, and history without exposing a broad list-all endpoint. A bounded result set avoids overwhelming the conversation. Keeping recurrence mode in the existing JSON avoids another schema migration; the assignment-scope column is the only planned database schema change.

**Alternatives considered**:

- Fuzzy search across descriptions and arbitrary fields: rejected for the initial tool because case-insensitive title matching is predictable and easier to disambiguate.
- Return all matches: rejected because results may be unbounded; capped results can signal truncation so the user can refine the query.
- Always create a new task row after completion: rejected because the existing model stores one recurring task definition and occurrence records; recurrence modes calculate due occurrences without cloning task rows.

**Sources**:

- Existing task operations: [todo_services.py](../../ha/pyscripts/todo_services.py)
- Existing SQLite schema: [todo_db.py](../../ha/pyscripts/todo_db.py)
- Existing task data model: [data-model.md](../001-household-chore-tracker/data-model.md)

## Compatibility and Deployment Findings

- The current task operations are ordinary Python functions called by `handle_request`; the feature needs an actual Home Assistant/Pyscript service adapter.
- The existing `list_users()` function can provide the source for member discovery. The adapter must project only the username and must filter out both its internal task-system ID and raw Home Assistant ID.
- The current recurrence implementation supports only fixed intervals from `start_due_date`; completion-relative scheduling must be added. Existing recurrence rules without a mode should retain fixed-interval behavior.
- The current frontend expects one `assignee_id` and displays it as a single assignee. A shared task has no single assignee ID, so the existing frontend may display it as unassigned until its deferred shared-task presentation work is done. Keep this compatibility limitation explicit rather than overloading the ID field.
- Both current household members are authorized by product policy to manage all tasks; action exposure and service behavior must not add assignment-owner restrictions.
- The current deployment script targets `/config/pyscripts/` (plural). Pyscript's documented script and module locations are under `/config/pyscript/` (singular). The feature must correct or supplement deployment so its service entry point loads through Pyscript.
- Keep the configured SQLite file path stable while correcting the Pyscript runtime mapping. Do not move or recreate a user's existing database as part of this feature.
- Home Assistant's current AI-tool documentation identifies the LLM system as introduced in Core 2026.7. This plan therefore sets Core 2026.7 as the minimum for native exposed-script tools. Verify the user's installed version before implementation.
- No local Home Assistant instance or Gemini/Telegram credentials are available in this repository. Unit and deterministic service tests should run in CI; the live assistant and Telegram route require the Home Assistant acceptance procedure.

## Result

The design uses eight Assist-exposed scripts with documented fields and returned results, backed by eight typed Pyscript services. Member lookup and task search use existing tables; task search requires a new read-only query, while update, deletion, and history reuse existing task records. A single assignment-scope migration distinguishes shared from unassigned tasks; recurrence mode remains in the JSON rule. The Home Assistant version and live Telegram route are deployment checks, not new feature scope.
