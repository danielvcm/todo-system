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

Once saved, run the single unified deployment script from the repository root:

```bash
./scripts/deploy_to_ha.sh                   # Build & deploy everything (default / --all)
./scripts/deploy_to_ha.sh --backend-only    # Deploy todo_services.py + todo_system backend
./scripts/deploy_to_ha.sh --assistant-only  # Deploy backend/Pyscript + assistant_actions.yaml
./scripts/deploy_to_ha.sh --frontend-only   # Build & deploy frontend/dist/ only
./scripts/deploy_to_ha.sh --rollback /config/.todo_system_backups/<timestamp>
```

Install frontend dependencies once after cloning/updating the repository: `cd frontend && npm ci`. Environment variables already set in the shell override values in `.env`. When `HA_SSH_IDENTITY_FILE` is set, the script uses that key with `IdentitiesOnly=yes`; the key itself never goes into `.env`.

- `deploy_to_ha.sh` is the sole deployment script (`deploy_assistant_actions.sh`, `deploy_todo_services.sh`, and `deploy_to_ha.ps1` have been removed).
- It uses `rsync` over SSH when installed locally and remotely; otherwise it clears `/config/www/todo-system/` and falls back to SSH/SCP so stale hashed assets are removed.
- Before overwriting any deployed files, it saves a timestamped backup under `/config/.todo_system_backups/<timestamp>/` (including `/config/www/todo-system/`, `todo_services.py`, `assistant_actions.py`, `modules/pyscripts/`, and `assistant_actions.yaml`).
- When deploying backend/assistant files, it removes stale `/config/pyscript/assistant_actions.py` and `/config/pyscript/modules/pyscripts/` copies and verifies the canonical layout.
- It never copies, replaces, moves, recreates, or migrates the SQLite database. The live production database is `/config/horacio_tailored_components/todo_system_backend/data/todo.sqlite` (matching `todo_system.config.DEFAULT_DB`).

Configure `configuration.yaml` with `script: !include_dir_merge_named scripts/` to load the deployed definitions. If using a single `scripts.yaml`, manually merge the definitions from `/config/scripts/assistant_actions.yaml`; the action deploy helper does not overwrite that file. After deploying Pyscript files, reload Pyscript; after deploying assistant actions, also reload scripts and expose the desired scripts to Assist. Back up the configured SQLite file before deploying schema changes.

The React panel must be registered with `panel_custom` using the built
`/local/todo-system/panel.js` module. On frontend deploys, `deploy_to_ha.sh`
backs up `configuration.yaml` and automatically updates the matching
`module_url` line to `/local/todo-system/panel.js?v=<timestamp>` so browsers
and the HA Companion App bypass cached bundles (restart Home Assistant after
deploying to apply the updated `panel_custom` URL).
This module is a Home Assistant custom element and receives the authenticated
`hass` object from the frontend; do not load the standalone `index.html`
directly as a panel because it has no HA service context.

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

Deploy only the backend, Pyscript entrypoint, and assistant scripts without rebuilding the frontend:

```bash
./scripts/deploy_to_ha.sh --assistant-only
```

The script installs the sole canonical Pyscript entrypoint
`ha/pyscript/todo_services.py`, the canonical `todo_system` backend package,
and `ha/assistant_actions.yaml` to their Pyscript, custom-component, and
scripts locations under `/config`. It does **not** deploy the retired
`ha/pyscript/assistant_actions.py` entrypoint or copy `ha/pyscripts/` to
`/config/pyscript/modules/pyscripts/`. Both the panel dispatcher
(`pyscript.handle_request`) and the nine named assistant services (the eight
preserved services plus `pyscript.todo_skip_occurrence`) share the same task
implementation and configured `todo_system.config.DB_PATH` database
(`/config/horacio_tailored_components/todo_system_backend/data/todo.sqlite`
or any existing `TODO_DB_PATH` override). It does not copy, replace, move, or
migrate the SQLite database.

Before overwriting files, the script creates a timestamped backup under
`/config/.todo_system_backups/<timestamp>/` (including `/config/www/todo-system/`
when deploying the frontend), installs the canonical files, removes any stale
`/config/pyscript/assistant_actions.py` and `/config/pyscript/modules/pyscripts/`
copies, and verifies the resulting layout. After copying, reload Pyscript and
scripts, then verify the panel dispatcher, the eight preserved `pyscript.todo_*`
services plus `pyscript.todo_skip_occurrence`, and their corresponding
`script.todo_*` tools.

To roll back (including the frontend bundle if it was backed up) without
modifying the database:

```bash
./scripts/deploy_to_ha.sh --rollback /config/.todo_system_backups/<timestamp>
```

Then reload Pyscript and Home Assistant scripts, and hard-refresh the panel.
Restore the SQLite backup only if a migration or data write caused a data
integrity problem; deploy and rollback never modify the database.
