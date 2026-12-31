# Quickstart: Validate Shared Task Backend

This guide validates the shared domain behavior through the panel and
assistant service surfaces in the single Pyscript entrypoint. It is a local
test guide, not a production deployment procedure. Never point these tests at
the configured production database.

## Prerequisites

- Repository dependencies for Python tests and the frontend are installed.
- Python tests use the repository virtual environment (`.venv`) if present.
- Frontend dependencies are installed from `frontend/package-lock.json`.
- Local integration tests create temporary SQLite databases and pass their
  paths explicitly.
- Live Home Assistant validation, if performed, uses a dedicated test
  household and disposable test tasks.

## Automated checks

From the repository root:

```bash
./.venv/bin/python -m pytest tests/unit/test_pyscript_entrypoint.py tests/unit/test_assistant_actions.py
./.venv/bin/python -m pytest tests/integration/test_assistant_actions.py
```

Run focused recurrence, task, and user tests when those behaviors change:

```bash
./.venv/bin/python -m pytest tests/unit/test_recurrence.py tests/unit/test_tasks_crud.py tests/unit/test_users.py
```

Run the frontend validation from `frontend/`:

```bash
npm test -- --run
npm run build
```

Run relevant browser journeys from the repository root when panel routes or
assignment controls change:

```bash
npm run test:e2e -- --grep "due|task"
```

Expected outcomes: paired valid requests through the panel and assistant
produce equivalent persisted domain state; invalid requests produce explicit
errors without partial writes; no identity or database-path test falls back to
an unconfigured default. Verify the eight existing assistant service
decorators, the `todo_skip_occurrence` decorator, and `handle_request` are in
`ha/pyscript/todo_services.py`, and that runtime code
and test fixtures no longer import `ha.pyscripts.*` or
`pyscripts.assistant_actions`.

## Cross-interface test matrix

The complete denominator for SC-002 is the case-ID table in
[spec.md](./spec.md#cross-interface-test-matrix-sc-002). The integration and
entrypoint tests must execute every listed valid and invalid case through both
adapters using separately seeded temporary databases. Compare normalized
results, not adapter-specific envelopes; assert invalid mutations leave all
persisted state unchanged. The required case groups are:

- Assignment: AS-01 through AS-06.
- Schedule: SCH-01 through SCH-08 and SCH-14–SCH-15 (valid); SCH-09 through
  SCH-13 (invalid).
- Completion: CMP-01 through CMP-04.
- Skip: SKIP-01 through SKIP-08 (valid); SKIP-09 through SKIP-11 (invalid).
- Update: UPD-01 through UPD-04.
- Deletion: DEL-01 through DEL-02.
- Search/list: SRCH-01 through SRCH-04.
- History: HIST-01 through HIST-03.
- Privacy: PRIV-01 against member, task, due, search/list, completion, and
  history responses.

The matrix deliberately includes readable history attribution for both
current and legacy records, complete recurrence coverage, explicit skip
progression, first-write-wins completion, and explicit failures. Do not report
SC-002 complete based only
on task-to-requirement mapping; every case ID must have an executed assertion.

## Cross-interface acceptance scenarios

Use an isolated temporary DB seeded with two current HA identities and readable
member names. Call the panel through `pyscript.handle_request` with an explicit
service context and call each named assistant response-only service directly
with the matching authenticated context. Do not route assistant requests
through the panel action dispatcher.

1. **Identity**: no context, missing user ID, and an unknown member are
   rejected by both service surfaces. A forged identity in request parameters does
   not change the authenticated caller.
2. **Assignment**: create individual, shared, and unassigned tasks through the
   panel; retrieve through both adapters as each member. Individual appears
   only to its assignee, shared appears exactly once to each member with a
   readable shared label and is semantically assigned to the household as a
   whole, and unassigned is absent from personal due lists but remains
   manageable/searchable. The assistant creation/result shape for shared work
   lists every current member's readable name in `assignee_usernames`; its
   stored individual-assignee ID remains null.
3. **Operation parity**: exercise member lookup, search/list, create, due
   retrieval, completion, update, deletion, and history. Compare normalized
   domain outcomes and persisted task/occurrence records, not adapter-specific
   envelopes.
4. **Schedule validation**: test single dates, inclusive due intervals,
   daily/weekly/monthly/custom interval recurrence, inclusive `until`, and
   skipped missing dates/ordinals. Invalid or conflicting schedules must not
   write or partially update a task. Through assistant creation/update, verify
   `recurrence_until` is inclusive, omission preserves the existing cutoff, and
   a blank value clears only the cutoff.
5. **Recurrence windows and overdue work**: verify a weekly weekend schedule
   is eligible on both Saturday and Sunday as one occurrence window.
   Completing on Saturday closes Sunday too. If left incomplete, the same
   occurrence remains open and visible as overdue after Sunday; later windows
   do not replace it or create concurrent unresolved occurrences.
6. **Skip and recurrence progression**: skip a windowed occurrence while its
   window is active and also skip overdue windowed and unwindowed recurring
   occurrences through both interfaces. Verify fixed schedules
   skip all backlog and resume at the first scheduled window after the skip
   date. For after-completion schedules, verify a skip date acts as the
   completion date. For an every-two-weekends rule whose previous window was
   the 5th/6th, Thursday the 10th must produce the 26th, Monday the 7th must
   produce the 19th, and an equidistant date must choose the following
   weekend. Invalid skip attempts must leave persisted state unchanged.
   Also verify a final occurrence remains actionable after `until`; skipping
   it returns no next occurrence. The panel reports the next scheduled date
   after a successful skip, or that the recurrence has ended.
7. **Completion and history**: complete an eligible or overdue task through either
   interface and retrieve it through the other. Verify the authenticated
   readable completer is shown, repeated/concurrent completion preserves the
   first actor/timestamp and reports already-completed, and legacy history
   with no actor remains readable as unknown.
8. **Database path**: set the canonical backend path to a temporary file and
   ensure every panel/assistant storage operation uses that exact resolved
   path. The tests must not read, create, or modify the production database.
9. **Direct panel operations**: invoke each reusable operation supported by
   the panel directly through its adapter and assert the assistant-only
   confirmation/response path is not called.

## Panel acceptance

Run the panel's create flow with two current members using separate
authenticated contexts. Confirm that the member selector presents readable
names, scope selection offers individual/shared/unassigned, shared and
unassigned tasks carry no individual assignee, and shared tasks are visibly
labeled in due/task results. Verify the shared task appears once to each
member; complete it through the panel as one member, then confirm it is closed
for both and history names the completer readably. Verify service errors are
displayed rather than converted to successful empty results.

The Due Today panel exposes a skip control only for recurring occurrences.
After a successful skip it removes the occurrence and reports the next
scheduled date, or that the recurrence has ended. Its completion action
reports the authenticated member by readable name.

## Operational visibility acceptance

Use the canonical entrypoint test fixture, temporary databases, and a mocked
Home Assistant notification service:

- Call `get_operational_status` through the existing
  `pyscript.handle_request` dispatcher as an authenticated current member.
  Confirm it verifies current membership first, reports ready for the
  configured temporary path, and never returns the database path or household
  data.
- Configure a missing database path and confirm membership verification fails
  closed with an explicit error and no status/metrics payload; verify the
  health check creates no file and the critical failure is alerted.
- Mock a failed readiness probe after successful membership verification and
  confirm the action returns `status: "not_ready"` without the path or raw
  exception details.
- Verify per-operation metrics cover the trailing five minutes and expose
  request count, error count/rate, mean/max latency in milliseconds, and
  requests per minute (`request_count / 5`). Confirm the counters are bounded,
  process-local, and reset on Pyscript restart.
- Verify structured log records expose only fixed operation labels, outcome,
  and elapsed time; raw HA IDs, member/task names, and request parameters
  must not appear in logs, status results, or alert content.
- Confirm initialization/database-availability/unexpected adapter failures
  invoke the configured HA notification service, while invalid requests and
  membership denials do not. If notification delivery itself fails, verify
  that failure is logged and the original operation error remains explicit.
- Trigger repeated critical failures of one category and verify at most one
  alert for that category is sent per five minutes while every failure
  remains counted and logged.

### Operational status quick check

```text
service: pyscript.handle_request
data: {action: get_operational_status, params: {}}
```

Returns `status` (`ready`/`not_ready`) and per-label five-minute metrics;
metrics reset on Pyscript restart. Configure the alert target with
`TODO_ALERT_NOTIFY_SERVICE=notify.<service>` (or `ALERT_NOTIFY_SERVICE` in
`ha/pyscript/todo_services.py`) and confirm that service exists in Home
Assistant. Focused tests:
`.venv/bin/python -m pytest tests/unit/test_pyscript_entrypoint.py`. See
`contracts/shared-task-operations.md` for redaction and alert rules.

## Deployment documentation review

Before deployment, confirm `docs/deployment.md` and the assistant quickstart
identify:

- `ha/pyscript/todo_services.py` as the sole deployed service entrypoint for
  the panel and assistant, plus the canonical `todo_system` backend path.
- The eight existing assistant service names/contracts and panel
  `handle_request` contract; no generic assistant action selector.
- No requirement to deploy `ha/pyscript/assistant_actions.py` or
  `ha/pyscripts/` to `/config/pyscript/modules/pyscripts/`.
- The configured `todo_system.config.DB_PATH` and any existing override as
  authoritative.
- The configured Home Assistant notification service used for critical
  operational alerts. Verify its availability in the deployment environment;
  it is not a new Pyscript service or external observability dependency.
- A staged rollout: back up the old service files/module bundle for rollback;
  after compatibility tests pass, disable the stale assistant entrypoint,
  deploy the merged entrypoint/backend, and remove only the obsolete
  `/config/pyscript/modules/pyscripts/` package before reloading Pyscript.
  Then verify the panel, all eight existing assistant services, and
  `todo_skip_occurrence`; confirm imports
  no longer target the removed package. Never leave two providers active for
  identical service names.
- That neither forward deployment nor rollback moves, copies, recreates, or
  migrates the SQLite database or changes its configured path.

Migrate package-specific tests and deploy assertions before source package
removal. Align `README.md`, `docs/deployment.md`, and the Feature 002 quickstart
with the single entrypoint; mark the Feature 002 plan's old architecture as
superseded while retaining completed-task history as a record. Preserve
backup contents only as needed for rollback, and never remove files outside
the obsolete assistant module directory during cleanup.
