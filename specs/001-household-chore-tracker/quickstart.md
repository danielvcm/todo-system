# Quickstart

This quickstart describes the minimal steps to validate the feature end-to-end in Home Assistant OS (HAOS). It assumes you have access to the HA UI (HACS installed or installable) and permission to copy files into the HA `config` directory (Samba/SSH add-on or similar).

## Prerequisites

- Home Assistant OS (HAOS) instance reachable (your existing laptop).
- HACS installed in Home Assistant (for Pyscript via HACS) or Pyscript otherwise installed.
- Access to the HA `config` folder (Samba share, SSH, or the file editor add-on).

## Deploy task services

1. Install Pyscript via HACS (or follow the Pyscript installation docs).

2. From the repository root, deploy the checked-in service entry point and backend package:

```bash
./scripts/deploy_todo_services.sh
```

The script installs `todo_services.py` under `/config/pyscript/` and the
`todo_system` package under
`/config/horacio_tailored_components/todo_system_backend/todo_system/`.
Reload Pyscript and confirm the existing services are available:
`pyscript.handle_request`, `pyscript.initialize`,
`pyscript.get_user_by_ha_id`, and `pyscript.sync_users_from_ha`.

The configured database path from `todo_system.config.DB_PATH` remains
authoritative. Deployment does not move, recreate, or migrate the database.

### Verify DB and Storage Security (required for production)

- Resolve the active database path from `todo_system.config.DB_PATH` (including
  any `TODO_DB_PATH` override) and confirm that exact file exists. Do not infer
  the database location from this guide or move it during deployment.

```bash
DB_PATH="/replace/with/path-from-todo_system.config"
ls -l "$DB_PATH"
```

- Verify file permissions restrict access (recommended `600`):

```bash
chmod 600 "$DB_PATH"
ls -l "$DB_PATH"
```

- Verify underlying storage is encrypted for production systems. Exact steps depend on your HA installation model:
  - HAOS: Prefer enabling HAOS disk encryption where supported; consult HAOS documentation for enabling/disabling encryption for your device.
  - VM-based deployments: ensure the VM disk is encrypted at the hypervisor or host level.
  - Container-based/dev environments: use an encrypted host filesystem or encrypted volume for `/config`.

- Basic host-level checks (may require host/SSH access):

```bash
# show block devices and mountpoints
lsblk -o NAME,MOUNTPOINT,TYPE,SIZE

# on some hosts, check for LUKS devices
sudo cryptsetup status <device-name>
```

- Add a verification entry to your deployment checklist that confirms encryption is enabled for production. The `specs/001-household-chore-tracker/quickstart.md` should document how to perform this verification for your target production environment.

## Deploy frontend (React custom panel)

1. Build the React app locally:

```bash
cd frontend
npm install
npm run build   # produce `dist/` (Vite) or `build/` (CRA)
```

2. Copy the build output to HA `www` directory. Example using `scp` (or use Samba):

```bash
# from your dev machine
scp -r dist/* user@homeassistant:/config/www/todo-system/
```

3. Add a `panel_custom` entry to `configuration.yaml` (restart HA after editing).
The module registers a custom element that receives Home Assistant's `hass`
object and provides its authenticated service API to the React app:

```yaml
panel_custom:
  - name: todo-system-panel
    sidebar_title: "Chore Tracker"
    sidebar_icon: mdi:clipboard-check
    url_path: todo-system
    module_url: /local/todo-system/panel.js
```

4. If you prefer a one-shot deployment, run the helper script from the repository root:

```bash
./scripts/deploy_to_ha.sh
```

> In practice, the script expects the Home Assistant target path to be available via the `HA_CONFIG_DIR` environment variable or the default `/config` mount.

`deploy_to_ha.sh` also invokes `deploy_todo_services.sh`. To redeploy only the
task services, run `./scripts/deploy_todo_services.sh` directly.

4. Restart Home Assistant and open the new sidebar entry "Chore Tracker".

## Validate (end-to-end)

1. Open the custom panel in the HA UI.
2. Ensure Pyscript logs show the task service entry point and backend package loaded.
3. Use the UI to create a recurrence type that has passed the isolated backend
   checks below and confirm it appears in "Due Today" when appropriate. A
   successful service call alone does not demonstrate recurrence support.

## Verify the service contract

- The frontend calls `pyscript.handle_request` and consumes the direct service
  response. It does not use a `todo_system.request` service or wait for a
  `todo_response` event.
- A create request nests task fields under `params.task`. In Home Assistant's
  service dialog, use service `pyscript.handle_request` and data:

```json
{
  "action": "create_task",
  "params": {
    "task": {
      "title": "Test chore",
      "due_date": "2026-12-28"
    }
  }
}
```

- The target frontend/service contract sends a recurrence rule as a JSON
  object, which the backend validates and stores as JSON text. The backend
  still expands only legacy `interval_days` rules into due occurrences; the
  broader recurrence forms and modes in `spec.md` need expansion support and
  isolated tests before they can be used as working schedules. Explicit
  excluded dates are deferred beyond the MVP.
- A task must use exactly one schedule form: `due_date`, the
  `start_due_date`/`end_due_date` interval, or `start_due_date` with
  `recurrence_rule`. For recurring tasks, `recurrence_rule.until` is inclusive.

- For production deployments, ensure the configured database storage is
  encrypted and that backups preserve that protection.

## Local and deployed validation

- Run backend and frontend tests locally. Backend tests must import the
  recovered `todo_system` package from
  `ha/horacio_tailored_components/todo_system_backend/`, use a temporary
  database, and pass its path explicitly. Tests that import the separate
  `ha.pyscripts` package do not verify the deployed backend.
- For test-only database selection, set `TODO_DB_PATH` to a disposable path
  before running the backend suite. This override is for isolated tests only;
  it must not be used to redirect or migrate the configured production
  database. Initialize and exercise only the temporary SQLite file, and remove
  it after the test run.
- Verify actual backend behavior for task CRUD, due selection, completion,
  history, users, recurrence, and invalid inputs. Include a non-recurring task
  due on the tested date and confirm that completion of an ineligible date is
  rejected. Check persisted state as well as response values. Never run these
  checks against, recreate, or migrate the configured database.
- Use mocked Home Assistant calls for frontend tests; mocks must match the
  documented service name, arguments, and direct response.
- For a deployed integration smoke test, open the panel in Home Assistant using
  a dedicated test user and use clearly marked test tasks. Clean up the test
  tasks after verification.

## Notes and troubleshooting

- If the panel shows a blank page after configuring `panel_custom`, check `home-assistant.log` for errors and ensure the `index.html` path is correct under `/config/www/todo-system/`.
- Ensure the Pyscript integration is enabled and check its logs for import or syntax errors.