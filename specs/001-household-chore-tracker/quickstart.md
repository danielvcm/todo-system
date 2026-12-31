# Quickstart

This guide validates the Household Chore Tracker locally and, optionally,
against a dedicated Home Assistant test instance. Local tests must use
temporary SQLite databases. Never run tests, migrations, or cleanup commands
against the configured production database.

## Prerequisites

- Node.js/npm and the checked-in frontend dependencies.
- Python 3 and pytest.
- For deployed acceptance only: Home Assistant with Pyscript, at least two
  household test accounts, and access to the HA configuration directory.

## Local validation

From the repository root:

```bash
npm --prefix frontend test -- --run
npm --prefix frontend run build
python3 -m pytest \
  tests/unit/test_list_due.py \
  tests/unit/test_tasks_crud.py \
  tests/unit/test_intervals.py \
  tests/unit/test_recurrence.py \
  tests/unit/test_complete_occurrence.py \
  tests/unit/test_users.py \
  tests/unit/test_pyscript_entrypoint.py \
  tests/unit/test_assistant_actions.py \
  tests/integration/test_assistant_actions.py
npm run test:e2e
```

Backend tests must import the recovered
`ha/horacio_tailored_components/todo_system_backend/todo_system` package, create
temporary databases, and pass their paths explicitly. Entry-point tests should
use a temporary database and an explicit Home Assistant service context.
Frontend tests mock `window.hass.callService` using the `pyscript` domain,
`handle_request` service, and direct service response. Playwright runs locally
with its browser-side Home Assistant mock; no live HA instance is required.

Expected coverage before implementation is considered complete:

- A member sees their individual and shared due tasks; another member does
  not see that individual task; neither sees unassigned tasks.
- A completed interval task is absent for the rest of the same inclusive
  window.
- Repeated/concurrent completion preserves the first completion and completer
  and returns an already-completed error.
- Canonical daily, weekly, monthly, and custom recurrence rules expand
  correctly; missing monthly calendar dates/ordinals are **clamped** (not
  skipped), `after_completion` applies to all canonical patterns with
  nearest-window anchoring (ties forward), incomplete recurring windows stay
  open/overdue until completed or explicitly skipped, and `until` is
  inclusive.
- Operational status (`get_operational_status`), identity-free structured logs,
  bounded metrics, and deduplicated critical alerts continue to pass.
- A member can manage another member's task, but a missing or unknown HA
  service identity is rejected.
- History identifies the completing member by readable name and never exposes
  HA user IDs.

## Optional Home Assistant acceptance

Deploy to a disposable HA instance using the repository's deployment
instructions in [deployment.md](../../docs/deployment.md). Reload Pyscript as
needed. Verify the panel is served and the `pyscript.handle_request` action
returns a direct result.

Use clearly marked test tasks and at least two dedicated member accounts:

1. Confirm the authenticated HA identity is mapped to a synchronized member;
   verify a non-member or context-free call is rejected.
2. Create individual tasks for each member, a shared task, and an unassigned
   task. Confirm users choose readable names and task details do not expose HA
   IDs.
3. Check each member's Due Today summary, including the shared task exactly
   once and no unassigned task.
4. Complete a shared task and an interval task as one member. Confirm both
   members see the shared occurrence closed and the interval task stays
   hidden for the rest of its due window.
5. Retry completion and verify the service reports already completed without
   changing the history actor or timestamp.
6. Verify task history, assignee/date/recurrence filters, and light/dark theme
   behavior.
7. Remove the clearly marked test tasks and verify cleanup.

Do not use production Home Assistant data for acceptance tests.

## Production storage security checklist

Production deployments must store the SQLite database on encrypted storage
(encrypted disk, partition, or volume) and restrict file permissions. Resolve
the exact path from the deployed `todo_system.config.DB_PATH`, including any
`TODO_DB_PATH` override (confirmed production path:
`/config/horacio_tailored_components/todo_system_backend/data/todo.sqlite`);
do not infer it from this guide or move the file.

- [ ] Confirm the resolved database file exists at the expected configured
  path.
- [ ] Restrict access to the database file (recommended mode `600`) and verify
  the owner and permissions.
- [ ] Confirm the underlying HAOS disk, VM disk, or host volume is encrypted.
- [ ] Ensure backups retain the same encryption protection.
- [ ] Record these checks in the production deployment checklist.

Host-level checks vary by installation. For Linux hosts, `lsblk -o
NAME,MOUNTPOINT,TYPE,SIZE` can help identify the filesystem/device; consult the
HAOS or host documentation to verify encryption. Do not copy the configured
database to an unencrypted location for inspection.

## Contract and data details

See [services.md](./contracts/services.md) for request/response shapes and
authentication behavior, and [data-model.md](./data-model.md) for assignment,
completion, migration, and recurrence storage. All API requests carry task
parameters only; Home Assistant supplies the caller context outside of
`params`.
