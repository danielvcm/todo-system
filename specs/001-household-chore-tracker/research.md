# research.md

## Decision

Backend: expose the task service entry point through Pyscript's `pyscript`
domain. The frontend calls `pyscript.handle_request` with an `action` and
`params`; the service returns the action result directly. Keep the task service
entry point at `ha/pyscript/todo_services.py` and the `todo_system` package at
`ha/horacio_tailored_components/todo_system_backend/todo_system/`, matching
their deployed locations.

Frontend: React 18 single-page application built locally. Built static assets are copied to the Home Assistant `www/` directory and registered as a custom panel (`panel_custom`) in `configuration.yaml`.

Storage: SQLite database path is resolved from the deployed
`todo_system.config.DB_PATH` (including any `TODO_DB_PATH` override). Deployment
must preserve this path and must not copy, recreate, or migrate the database.

Rationale: This architecture satisfies the user's constraint of no additional servers — everything runs inside Home Assistant. Pyscript allows Python code execution inside HA, and a static frontend served from HA integrates seamlessly with the HA session and websocket APIs.

## Alternatives Considered

- External HTTP server (Flask/FastAPI) on another machine or container — rejected because the user requested no extra server and prefers all features inside HA.
- AppDaemon or a full custom integration — viable, but heavier: custom integration requires packaging and a deeper HA integration lifecycle. Pyscript provides faster iteration for the MVP.
- Storing data in HA entities or `.storage` — possible, but `.storage` is reserved and not intended for arbitrary custom data. A dedicated SQLite file is simpler and portable.

## Implementation Notes

- Communication pattern: frontend -> call HA service
  `pyscript.handle_request` with `{ action, params }`; Home Assistant returns
  the action result directly. The frontend must handle rejected service calls
  as errors. There is no `todo_system.request` service or required
  `todo_response` event for the panel flow; see `contracts/services.md`.

- Service model rationale: Home Assistant services are callable from the frontend without cross-origin issues and don't require starting a separate HTTP server inside HA.

- SQLite usage: open the database file with `sqlite3.connect(db_path, timeout=5, check_same_thread=False)` and set `PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;` on connect. Keep transactions short and use `BEGIN`/`COMMIT` for atomic operations.

- Concurrency: serialize writes with a simple file lock using `fcntl.flock()` (POSIX) or an asyncio-based lock if available. Additionally, keep the critical write section short; reads can be concurrent.

- Boot/migration: on first startup the pyscript module will check for the DB file and run `CREATE TABLE IF NOT EXISTS` statements for schema defined in `data-model.md`.

## Security & Permissions

- Because the frontend is embedded in Home Assistant, all calls originate from authenticated HA sessions; ensure that any external access to the HA instance is protected (long-lived tokens are needed only for out-of-band clients).
- Limit who can access the panel via Home Assistant user roles if desired.

## Verification Steps (how to validate the decisions)

1. Install Pyscript via HACS on a test HAOS instance.
2. Use a disposable database path supplied through the backend's supported
   configuration for tests; do not change the active `todo_system.config.DB_PATH`.
   Verify migrations and a simple insert/select against the disposable file.
3. Build the React app, copy a small `index.html` into `/config/www/test-ui/` and configure a `panel_custom` entry that points to `/local/test-ui/index.html`. Confirm panel loads in HA frontend.

## Open Questions (resolved)

- Does Pyscript support the Python `sqlite3` module? — Yes; Pyscript runs inside Home Assistant's Python environment and can access the standard library. Validate with the verification steps above.
- Where to place the DB file? — Preserve the path resolved by the deployed
  `todo_system.config.DB_PATH`.

## Result

The deployed task-service entry point, backend package location, response
behavior, and database-path ownership are recorded above. The implementation
tasks should test against this service contract and keep the deployed paths
unchanged.
