# Deployment guide

## Overview

This project is designed for deployment as a Home Assistant custom panel plus Pyscript handlers. The frontend is a static React/Vite build, and the backend is a set of Python modules copied into Home Assistant's Pyscript directory.

## Deploy from a computer with SSH access

Copy `.env.example` to `.env` in the repository root and set your SSH destination. `.env` is ignored by Git and parsed as configuration data; it is not executed. The scripts accept only `HA_SSH_TARGET` and `HA_CONFIG_DIR`. Do not put SSH passwords or private keys in this file; use your SSH key/agent.

```dotenv
HA_SSH_TARGET=your-user@homeassistant.local
HA_CONFIG_DIR=/config
# Optional: absolute path to the private key used by ssh -i
# HA_SSH_IDENTITY_FILE=/home/your-user/.ssh/homeassistant_key
```

Once saved, run the deployment helper(s) needed for the change from the
repository root:

```bash
./scripts/deploy_to_ha.sh
./scripts/deploy_assistant_actions.sh
./scripts/deploy_todo_services.sh
```

Install frontend dependencies once after cloning/updating the repository: `cd frontend && npm ci`. Environment variables already set in the shell override values in `.env`. When `HA_SSH_IDENTITY_FILE` is set, the scripts use that key with `IdentitiesOnly=yes`; the key itself never goes into `.env`.

- `deploy_to_ha.sh` builds and copies the frontend, then invokes
  `deploy_todo_services.sh` for the task-service entry point and backend
  package. With remote `rsync` available, it removes stale files only inside
  `/config/www/todo-system/`; backend deployment does not delete extra files.
- `deploy_assistant_actions.sh` copies the action entry point to `/config/pyscript/`, assistant modules to `/config/pyscript/modules/pyscripts/`, the canonical `todo_system` package to `/config/horacio_tailored_components/todo_system_backend/todo_system/`, and script definitions to `/config/scripts/assistant_actions.yaml`. It does not build the frontend or move the SQLite database.
- `deploy_todo_services.sh` copies `ha/pyscript/todo_services.py` to `/config/pyscript/` and the `todo_system` package to `/config/horacio_tailored_components/todo_system_backend/todo_system/`. It preserves this layout and does not copy, recreate, or migrate the database.
- These scripts require SSH. They use `rsync` over SSH when it is installed locally and remotely; otherwise they use SSH/SCP.

Configure `configuration.yaml` with `script: !include_dir_merge_named scripts/` to load the deployed definitions. If using a single `scripts.yaml`, manually merge the definitions from `/config/scripts/assistant_actions.yaml`; the action deploy helper does not overwrite that file. After deploying Pyscript files, reload Pyscript; after deploying assistant actions, also reload scripts and expose the desired scripts to Assist. Back up the configured SQLite file before deploying schema changes.

The React panel must be registered with `panel_custom` using the built
`/local/todo-system/panel.js` module. This module is a Home Assistant custom
element and receives the authenticated `hass` object from the frontend; do not
load the standalone `index.html` directly as a panel because it has no HA
service context.

## Sync installed Python source for comparison

To pull the currently installed Pyscript files and the custom backend package into a local snapshot without modifying Home Assistant or repository source files, run:

```bash
./scripts/sync_from_ha.sh
```

The script uses the same `.env` SSH settings as the deploy scripts and stores timestamped snapshots under the ignored `.ha-sync/` directory. It copies only `*.py` files from `/config/pyscript/` and `/config/horacio_tailored_components/todo_system_backend/todo_system/`; it does not pull the database or configuration/secrets.

This is a comparison/recovery snapshot only; it does not update tracked files.
The source-controlled counterparts are `ha/pyscript/todo_services.py` and
`ha/horacio_tailored_components/todo_system_backend/todo_system/`.

## Database and migration strategy

- The database path resolved by the deployed `todo_system.config.DB_PATH` is authoritative. `TODO_DB_PATH` may override that package's default; keep the active path unchanged when deploying.
- The backend applies migrations through the shared database module and maintains a `meta` table with a `schema_version` entry.
- When changing the schema, bump the version and add an explicit migration in the backend module before deploying the new scripts.
- Preserve the database during upgrades and take a backup before any schema change.

## Backup recommendations

- Back up the configured database file, `/config/pyscript/`, and
  `/config/horacio_tailored_components/todo_system_backend/` regularly.
- Keep copies of the frontend build artifacts in source control or an internal artifact store.
- For production deployments, test the restore procedure before relying on it.

## Operational notes

- Use WAL mode and keep transactions short.
- Restrict file access to the database file with strict permissions.
- Monitor Home Assistant logs after deployment for syntax or runtime failures.

## Assistant action-only deployment and rollback

Deploy only the action runtime with:

```bash
./scripts/deploy_assistant_actions.sh
```

The action deploy copies `ha/pyscript/assistant_actions.py`,
`ha/pyscripts/*.py`, the canonical backend package, and
`ha/assistant_actions.yaml` to their Pyscript, custom-component, and scripts
locations under `/config`. Both the panel and assistant actions then use the
same task implementation and configured database. It does not build or copy
the frontend and does not copy, replace, or migrate the SQLite database. Back up the existing
`/config/data/todo.sqlite` file (or the configured `TODO_DB_PATH`) before
deployment.

After copying, reload Pyscript and scripts, then verify the eight
`pyscript.todo_*` services and corresponding `script.todo_*` tools.

To roll back, restore the previously saved Pyscript entry point/modules and
`/config/scripts/assistant_actions.yaml`, reload Pyscript and scripts, and
remove the assistant tool exposure in Voice assistants. Restore the SQLite
backup only if a migration or data write caused a data integrity problem; the
action deploy itself does not modify the database.
