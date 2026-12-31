# Shared Task Operations Contract

**Feature**: [Shared Task Backend](../spec.md)

This contract defines reusable backend operations and the two existing Home
Assistant adapter surfaces. The operation layer is independent of assistant
request/response formats.

## Shared operation rules

- Implement domain validation, schedule/recurrence calculations, assignment
  rules, persistence, and domain errors in the canonical
  `todo_system` package.
- The deployed `ha/pyscript/todo_services.py` is the only Pyscript service
  entrypoint for this feature. It houses the panel dispatcher, all eight
  existing assistant-facing services, and the new `todo_skip_occurrence`
  service as separate top-level service functions.
- Operations accept explicit domain arguments and a resolved `db_path`;
  adapters must pass the resolved `todo_system.config.DB_PATH` explicitly.
- Each user-facing adapter obtains the actor from injected Home Assistant
  `context.user_id`, resolves current household membership, and passes the
  resolved actor as trusted internal context. Never trust identity in request
  parameters.
- Do not expose raw HA IDs in member, task, due-list, search, completion, skip,
  or history results.
- Shared operations return domain results/errors. Adapters translate them to
  their established public contract.
- All operations except initialization/synchronization require an authenticated
  current member. Assignment does not limit household management.

## Operation inventory

| Capability | Shared operation behavior | Panel adapter | Assistant adapter |
|---|---|---|---|
| Current member lookup | Return readable current members | `list_users` | `todo_list_household_members` |
| Task search/list | Apply shared filters, ranking, bounds, readable assignments | `search_tasks` and `list_tasks` as panel actions | `todo_search_tasks` |
| Task creation | Validate title, scope, member, and complete schedule atomically | `create_task` | `todo_create_task` |
| Due retrieval | Expand date/window/recurrence, retain unresolved overdue occurrences, filter personal visibility | `list_due` | `todo_get_due_tasks` |
| Occurrence completion | Validate eligibility; persist actor; preserve first completion | `complete_occurrence` | `todo_complete_task` |
| Occurrence skip | Validate an unresolved recurring occurrence; persist skipped state and actor; advance by recurrence mode | `skip_occurrence` | `todo_skip_occurrence` |
| Task update | Validate resulting assignment/schedule before atomic partial update | `update_task` | `todo_update_task` |
| Task deletion | Delete selected task and dependent history according to existing behavior | `delete_task` | `todo_delete_task` plus assistant confirmation |
| Completion history | Return bounded completed history with readable actor | `get_task_history` | `todo_get_task_history` |

The panel does not need a view for every operation in this feature, but its
service function must invoke the reusable operation directly without
invoking assistant-only confirmation, intent handling, or result projection.

## Phase 1 compatibility inventory

This is the source baseline recorded before runtime changes:

- **Panel**: `frontend/src/services/haConnector.ts` calls
  `pyscript.handle_request` with `{action, params}` and expects the action result
  directly in the service response. The current dispatcher in
  `ha/pyscript/todo_services.py` handles `list_due`, `create_task`,
  `update_task`, `delete_task`, `complete_occurrence`, `get_task_history`,
  `list_users`, and `list_tasks`. The frontend action type also declares
  `create_user`, which the dispatcher does not handle. The planned shared
  `search_tasks` and `get_operational_status` actions are not currently
  dispatched.
- **Assistant**: `ha/assistant_actions.yaml` invokes the eight existing
  response-only Pyscript services: `todo_list_household_members` (no fields),
  `todo_search_tasks` (query, assignee username, schedule status, reference
  date, include-completed flag), `todo_create_task` (task details, assignment,
  date/window, recurrence), `todo_get_due_tasks` (date), `todo_complete_task`
  (task ID and optional due date), `todo_update_task` (task ID and optional
  task/assignment/schedule/recurrence fields), `todo_delete_task` (task ID and
  confirmation), and `todo_get_task_history` (task ID, limit, offset). Add
  `todo_skip_occurrence` with task ID and occurrence due date. The
  current direct decorators are in `ha/pyscript/assistant_actions.py`; helper
  results use `{status: "ok", data: ...}` or
  `{status: "error", error: ...}`. The wrappers currently do not accept
  injected caller context.
- **Legacy imports and callers**: `ha/pyscript/assistant_actions.py` imports
  `pyscripts.assistant_actions`. That module imports the legacy
  `pyscripts.todo_services` and other `ha/pyscripts/` modules. Tests still
  import the legacy package in `tests/unit/test_assistant_actions.py`,
  `tests/integration/test_assistant_actions.py`, and
  `tests/unit/test_users.py`. The deployed source package contains
  `assistant_actions.py`, `todo_services.py`, `todo_db.py`, `_utils.py`,
  `config.py`, and `recurrence.py`.
- **Deployment baseline**: `scripts/deploy_todo_services.sh` installs
  `ha/pyscript/todo_services.py` and the canonical backend. The separate
  `scripts/deploy_assistant_actions.sh` installs
  `ha/pyscript/assistant_actions.py`, copies `ha/pyscripts/` to
  `/config/pyscript/modules/pyscripts/`, installs the backend, and copies
  `ha/assistant_actions.yaml` to `/config/scripts/assistant_actions.yaml`.
  Both support rsync or SCP and neither copies or migrates the database. The
  assistant deploy script's database notice checks `${HA_CONFIG_DIR}/data/todo.sqlite`
  and mentions `TODO_DB_PATH`; it does not verify the canonical package's
  resolved `todo_system.config.DB_PATH`.
- **Notification target**: No concrete Home Assistant notification service
  name or notification-service configuration was found in the repository
  sources. The target remains deployment-specific and must be confirmed before
  operational alerts are enabled; it must not be inferred from a service
  request or logged task data.
- **Rollback requirement**: Before changing deployed providers, save copies of
  the active Pyscript entrypoints, the legacy module bundle, and assistant
  script definitions. After compatibility checks, deploy the merged canonical
  entrypoint/backend, disable the stale provider before reload, remove only the
  obsolete module bundle, reload Pyscript/scripts, and verify the panel plus
  all eight existing assistant services and the skip service. If verification
  fails, restore the saved
  service files, module bundle, and script definitions, then reload. Neither
  deployment nor rollback may move, copy, recreate, migrate, or change the
  configured database.

## Panel service contract

- **Domain/service**: `pyscript.handle_request`
- **Request**: `{ "action": "<operation>", "params": { ... } }`
- **Result**: Direct operation result, with the existing response-call behavior.
- **Supported actions**: Preserve current public actions (`list_due`,
  `create_task`, `update_task`, `delete_task`, `complete_occurrence`,
  `get_task_history`, `list_users`, and `list_tasks`) and expose the shared
  search operation and `skip_occurrence` through this panel adapter. Also
  expose the read-only
  `get_operational_status` action for readiness and bounded operational
  metrics; it is an action on this existing service, not a new Pyscript
  service.
- **Identity**: Pyscript-injected `context.user_id`; reject missing or
  non-member callers. Never accept a caller ID from `params`.
- **Assignments**: Readable current-member selection; individual scope has one
  current assignee, shared/unassigned scope has none. Due retrieval filters
  individual/shared/unassigned according to the member rules.
- **Errors**: Invalid or unauthorized operations remain explicit errors; no
  successful empty-result fallback. Validation failures do not partially
  mutate task state.
- **Operational status**: Require the authenticated current-member context.
  Verify current membership through the canonical database before returning
  any status or metrics. If membership cannot be verified, return an explicit
  error with no status payload; do not relax authorization. After membership
  verification, check readiness using the configured canonical path and a
  read-only query; never create or modify the database or return its path.
  Return a `status` string (`ready` or `not_ready`) and a `metrics` object
  keyed by the fixed labels below. Use `status: "not_ready"` when the
  subsequent readiness check fails; do not include the path or raw exception
  details.
- **Metric labels and fields**: Use only fixed labels of the form
  `panel:<supported panel action>`,
  `assistant:<one of the nine named service
  functions>`, or `panel:invalid_action`. For each label, report
  `request_count`, `error_count`, `error_rate`
  (`error_count / request_count`, or zero when there were no requests),
  `mean_latency_ms`, `max_latency_ms`, and `throughput_per_minute`
  (`request_count / 5`) over the trailing five minutes. Error metrics include
  all failed/denied requests, including expected validation and authorization
  rejections; alerts do not. Metrics are bounded, process-local, reset on
  Pyscript restart, and not audit data. Labels and results contain no
  household data.

## Operational logging, metrics, and alerts

- Instrument panel and assistant operations with structured logs containing
  only a fixed operation label, outcome, and elapsed time. Do not log raw HA
  identities, member/task names, request parameters, or task data.
- Keep basic request count, error count/rate, mean/max latency, and
  requests-per-minute throughput metrics bounded and process-local over the
  trailing five minutes. Expose them only through
  `get_operational_status`; document that metrics reset on Pyscript restart
  and are not audit data.
- Notify the configured Home Assistant notification service only for critical
  initialization, database-availability, or unexpected adapter/backend
  failures, using the fixed categories `backend_initialization`,
  `database_unavailable`, and `unexpected_operation_failure`. Invalid requests
  and membership denials are expected and do not alert. Deduplicate
  notifications to at most one alert per category in five minutes; continue
  logging/counting failures while alerts are suppressed. If notification
  delivery fails, log that failure explicitly without hiding or replacing the
  original service error.
- Tests use a temporary database and a mocked notification service. No
  production database or external observability service is used.

## Assistant service contract

- Keep the eight existing top-level services registered with direct
  `@service(supports_response="only")` decorators in
  `ha/pyscript/todo_services.py`, and add `todo_skip_occurrence` as a ninth
  direct decorated service alongside the existing panel `handle_request`
  service. The domain remains `pyscript`; service names are the decorated
  function names.
- Do not use a separate `ha/pyscript/assistant_actions.py` service entrypoint
  or import `pyscripts.assistant_actions`. Keep task validation and
  domain-level result decisions in `todo_system`; the corresponding named
  service functions may perform assistant-specific parameter translation,
  confirmation safeguards, and response formatting.
- Do not route assistant calls through the panel's generic
  `handle_request(action, params)` dispatcher, and do not replace the named
  assistant services with an action-selector service.
- Preserve the eight existing assistant script names and input/output
  behavior in `specs/002-assistant-task-actions/contracts/assistant-actions.md`.
  Add an assistant-facing skip tool/service contract for
  `todo_skip_occurrence` without changing those existing contracts. Assistant
  create/update also accept `recurrence_until`: it is inclusive, omission on
  update preserves the current cutoff, and a blank value clears only the
  cutoff.
- The assistant adapter may retain exact-username interpretation,
  confirmation safeguards (notably deletion), and assistant-readable
  `status/data/error` formatting. Domain validation and task decisions belong
  to shared operations.
- Resolve the same authenticated caller context as the panel; ordinary
  assistant action fields do not authenticate the caller.
- Preserve deployment locations: service entrypoint under
  `/config/pyscript/` and backend under
  `/config/horacio_tailored_components/todo_system_backend/todo_system/`.

### Skip service contract

- **Service**: `pyscript.todo_skip_occurrence`, registered as a direct
  top-level response-only service in `ha/pyscript/todo_services.py`.
- **Inputs**: `task_id` and the scheduled occurrence `due_date`. The action
  date comes from the authenticated Home Assistant-local date, not a caller
  parameter.
- **Authorization**: Resolve the actor from injected Home Assistant context
  and confirm current membership. Never trust an identity in service inputs.
- **Behavior**: Skip only a due, unresolved recurring occurrence whose window
  has started or which is overdue; persist the
  skip state and actor, return an explicit success outcome with the skipped
  scheduled date and next scheduled date (or none when the recurrence has
  ended), and hide the resolved occurrence from due retrieval. The panel
  shows the next date or that the recurrence has ended. The panel action has
  the same domain behavior.
- **Errors**: Non-recurring, future, unknown, completed, or already-skipped
  occurrences return explicit errors without mutation. Results contain no
  raw Home Assistant IDs.

## Assignment and occurrence invariants

- Scope values are `individual`, `shared`, and `unassigned`.
- Individual assignment resolves a readable current-member name to an
  internal ID. Shared scope assigns the task to the household as a whole and
  applies to every current household member; it has no single individual
  assignee ID. Unassigned scope has no member assignment. The distinct scope
  value prevents shared tasks from being treated as unassigned.
- Assistant results include all current household member names in
  `assignee_usernames` for shared tasks, one name for an individual task, and
  an empty list for unassigned tasks.
- Personal due retrieval returns individual work only to its assignee, shared
  work once per current member, and no unassigned work. Household management
  operations are not restricted by assignment.
- Due intervals are inclusive and one completion closes the interval.
- Generated recurrence dates are grouped by recurrence period into a window
  bounded by the earliest/latest matching dates in the period, inclusive. A
  single matching date is a one-day window. An incomplete occurrence remains
  open and overdue after its window ends; later schedule dates do not replace
  it or create concurrent unresolved occurrences.
- Explicit skip resolves an unresolved recurring occurrence, whether its
  window is active or overdue, and persists the authenticated actor in the
  existing occurrence `data` JSON metadata. A
  fixed recurrence resumes at the first scheduled
  window strictly after the local action date, skipping backlog. An
  after-completion recurrence uses the local completion or skip date as its
  anchor. Weekly and monthly after-completion rules anchor on the period
  window `[earliest, latest]` with the smallest day-distance from the action
  date; equal-distance ties go to the following window, then the configured
  number of weeks or months is added.
- Existing recurrence rule forms, inclusive `until`, clamped missing monthly
  days/ordinals (both `fixed_interval` and `after_completion`), and legacy
  `interval_days` behavior remain supported. Skip is invalid for
  non-recurring, completed, already-skipped, or unknown occurrences.
- Repeated or concurrent completion reports already completed and preserves
  the original timestamp and actor.
- Completion history and task results return readable names and never raw HA
  user IDs.

## Persistence and compatibility

- No database path, schema, or data migration is introduced for consolidation.
- Keep `todo_system.config.DB_PATH` authoritative; each storage call receives
  the resolved path explicitly.
- Keep existing public service names and assistant script contracts.
  Inventory and migrate imports from `ha.pyscripts.*`, tests, deployment
  copies, and docs before removing the source package and its deployed
  `/config/pyscript/modules/pyscripts/` copy. After offline compatibility
  tests pass and rollback copies are ready, disable the stale top-level
  assistant entrypoint, install the merged service file/backend, remove only
  the obsolete assistant module bundle, and reload Pyscript. Verify all
  contracts after reload so two active providers never register the same
  named services. Maintain rollback restoring the old service files/module
  bundle without touching the database.
- Backend behavior is tested against isolated temporary databases only.

## Operational status implementation notes (T029/T030)

- **Action**: `pyscript.handle_request` with `action: "get_operational_status"`
  and empty params. Membership is verified first with a read-only SQLite
  connection (`mode=ro`), so a missing database is never created. Failure
  returns an explicit error (`membership could not be verified`) with no
  status or metrics, and raises a `database_unavailable` alert.
- **Result**: `{status: "ready" | "not_ready", metrics: {<label>: {request_count,
  error_count, error_rate, mean_latency_ms, max_latency_ms,
  throughput_per_minute}}}`. Every fixed label is always present (zeros when
  idle). A failed read-only readiness probe yields `not_ready` with no path or
  exception text.
- **Window and reset**: Metrics cover the trailing five minutes, keep at most
  5000 samples per label, live in process memory, reset on Pyscript
  restart/reload, and are not audit data. The status request itself is counted
  under `panel:get_operational_status` after its response is built.
- **Logs**: `todo_operation operation=<label> outcome=<ok|rejected|failed>
  elapsed_ms=<n>`, plus the same values as record attributes. Critical logs
  carry only the fixed category, label, and exception type name. No HA IDs,
  names, parameters, task data, tracebacks, or paths are logged.
- **Alerts**: Only `database_unavailable` (any `sqlite3.Error` or failed
  membership verification), `unexpected_operation_failure` (any error other
  than `ValueError`/`TypeError`/`PermissionError`), and `backend_initialization`
  (`initialize` failure) alert. Invalid requests, unknown actions, and
  membership denials are counted as errors but never alert. At most one alert
  per category per five minutes; suppressed failures are still logged and
  counted. Alert text is `category=<c> operation=<fixed label>`.
- **Delivery failure**: Logged as `todo_alert_delivery_failed`; the original
  service error is still returned/raised. If no notification service is
  configured, `todo_alert_not_delivered ... no_notification_service_configured`
  is logged instead.
- **Deployment prerequisite**: Set the notification target as
  `domain.service` (for example `notify.mobile_app_<device>`) through the
  `TODO_ALERT_NOTIFY_SERVICE` environment variable of the Home Assistant
  process, or the `ALERT_NOTIFY_SERVICE` module constant in
  `ha/pyscript/todo_services.py`. The target is deployment-specific and must
  exist in Home Assistant before alerts are relied upon.
