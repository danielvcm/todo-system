# Research: Household Chore Tracker

## Decision 1: Use the Home Assistant service context as caller identity

**Decision**: The `pyscript.handle_request` service accepts Pyscript's reserved
`context` parameter and resolves `context.user_id` to a synchronized household
member. Missing or unknown identities are rejected. Identity is not accepted
from request parameters.

**Rationale**: Pyscript's `@service` callback supplies the Home Assistant
`ServiceCall.context` to its decorated function. The context carries the
authenticated Home Assistant user through the service boundary without adding
app-managed credentials. This is necessary to enforce household membership
server-side rather than relying on UI filtering.

**Alternatives considered**:

- Trust a user ID sent in `params`: rejected because the caller could choose
  another identity.
- Add separate app accounts/passwords: rejected by the updated specification;
  Home Assistant accounts are the identity source.
- Treat assignment as authorization: rejected; the specification grants every
  current household member management access to all household tasks.

**References**: Pyscript's
[`ServiceDecorator._service_callback`](https://github.com/custom-components/pyscript/blob/master/custom_components/pyscript/decorators/service.py)
passes `call.context` to the decorated function; Home Assistant service call
context is the source of the authenticated caller. Validate the installed
Pyscript/Home Assistant combination in the acceptance environment.

## Decision 2: Additive task and occurrence metadata

**Decision**: Add `tasks.assignment_scope` and
`occurrences.completed_by_ha_user_id` with an additive SQLite migration.
Backfill tasks with an assignee as `individual` and null assignees as
`unassigned`. Leave existing completion actors null because historical actor
identity cannot be reconstructed.

**Rationale**: A nullable assignee alone cannot distinguish shared work from
unassigned work. Completion actor attribution is explicitly required, and the
existing occurrence table already stores completion records. The migration
preserves the current database path and existing rows.

**Alternatives considered**:

- Infer shared tasks from null assignment: rejected because it conflates
  shared and unassigned tasks.
- Store the completer in an untyped JSON payload: rejected because the actor
  is a first-class history field requiring consistent queries.
- Rebuild or relocate the database: rejected; only an additive migration is
  needed.

## Decision 3: Keep recurrence JSON and implement expansion in the deployed backend

**Decision**: Keep canonical recurrence rules in the existing JSON-text
`recurrence_rule` column. Expand canonical rules in the recovered
`todo_system` package, preserve `interval_days` compatibility, and keep
completion-relative scheduling on the same task.

**Rationale**: The updated specification defines a JSON object contract and
the current database already has a suitable field. The checked-in validator
exists, but the deployed recurrence expander still expands legacy
`interval_days` rules only; validation alone does not provide recurrence
behavior.

**Alternatives considered**:

- Add a recurrence library or a separate recurrence table: rejected for the
  MVP; the specified patterns can be calculated from the existing JSON.
- Treat validated canonical rules as supported without expanding them:
  rejected because Due Today and completion must calculate actual occurrences.
- Replace legacy rules: rejected to preserve existing task behavior.

## Decision 4: A due interval is one occurrence, not a series of daily tasks

**Decision**: Persist the actual completion date for the interval occurrence,
then suppress that task on every remaining eligible date in the same window.
Completion checks and writes must be atomic so two members cannot complete
the same interval twice.

**Rationale**: The specification defines one occurrence eligible on any date
in the interval and says its completion closes the interval. Per-date
deduplication alone would allow multiple completions on different dates.

**Alternatives considered**:

- Store a completion for each date in the interval: rejected because it
  violates the one-occurrence rule.
- Hide a completed interval only on its recorded date: rejected because it
  leaves the task visible later in the same window.

## Decision 5: Resolve assignment by readable current member name

**Decision**: Synchronize current Home Assistant display names along with the
existing user mapping. The panel selects a readable member name; the backend
resolves it to the internal HA ID, rejects unknown or ambiguous names, and
returns readable names in task and history projections.

**Rationale**: The specification requires readable names and prohibits
Home Assistant IDs in task lists/details. The existing `users` table provides
the mapping and has a `data` field for display metadata, so another user table
or credential store is unnecessary.

**Alternatives considered**:

- Ask users to enter or select raw HA IDs: rejected as unreadable and contrary
  to the spec.
- Create app-level profiles: rejected because Home Assistant accounts already
  provide identity.

## Result

The implementation keeps the existing runtime and storage paths, adds one
non-destructive migration, and derives identity from Pyscript's service
context. Completed transport, path handling, schedule validation, and
recurrence parsing remain in place. Remaining work centers on household
authorization, assignment-aware projections, occurrence semantics, complete
recurrence expansion, history attribution, and the related UI flows.
