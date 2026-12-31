# todo-system

Minimal repository stub for the Household Chore Tracker.

Development:

- See `specs/001-household-chore-tracker/` for feature docs and tasks.
- The sole Pyscript service entrypoint lives in `ha/pyscript/todo_services.py`
  and deploys to `${HA_CONFIG_DIR}/pyscript/todo_services.py`. It serves both
  the panel dispatcher (`pyscript.handle_request`) and the nine named assistant
  services (the eight preserved services plus `pyscript.todo_skip_occurrence`).
  The canonical `todo_system` backend package lives in
  `ha/horacio_tailored_components/todo_system_backend/todo_system/` and deploys
  to the matching `${HA_CONFIG_DIR}/horacio_tailored_components/` location.
- Legacy `ha/pyscript/assistant_actions.py` and `ha/pyscripts/` have been
  retired; do not deploy them to `${HA_CONFIG_DIR}/pyscript/` or
  `${HA_CONFIG_DIR}/pyscript/modules/pyscripts/`.
- Deploy everything (or a subset) with the single canonical script
  `./scripts/deploy_to_ha.sh` (`--all` default, `--backend-only`,
  `--assistant-only`, `--frontend-only`, or `--rollback <remote_backup_dir>`).
  It backs up active files (including `/config/www/todo-system/`), removes
  stale legacy providers, and never modifies the SQLite database.
- Install repository development dependencies with `npm ci`, then run `npm run validate:yaml` to parse and validate all repository `.yaml` and `.yml` files. This check also runs in CI.

Python tests:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest tests/unit/test_assistant_actions.py tests/integration/test_assistant_actions.py
```

Use `.venv/bin/python -m pytest` for subsequent Python test runs; `pytest` may not be installed globally or available on `PATH`.
