# todo-system

Minimal repository stub for the Household Chore Tracker.

Development:

- See `specs/001-household-chore-tracker/` for feature docs and tasks.
- Task service entry points live in `ha/pyscript/` and deploy to
  `${HA_CONFIG_DIR}/pyscript/`. The `todo_system` backend package lives in
  `ha/horacio_tailored_components/todo_system_backend/todo_system/` and deploys
  to the matching `${HA_CONFIG_DIR}/horacio_tailored_components/` location.
- Assistant-action modules live in `ha/pyscripts/` and deploy to
  `${HA_CONFIG_DIR}/pyscript/modules/pyscripts/`.
- Deploy the task service entry point and backend package with
  `./scripts/deploy_todo_services.sh`; the script preserves the configured
  database and existing HA paths.
- Install repository development dependencies with `npm ci`, then run `npm run validate:yaml` to parse and validate all repository `.yaml` and `.yml` files. This check also runs in CI.

Python tests:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest tests/unit/test_assistant_actions.py tests/integration/test_assistant_actions.py
```

Use `.venv/bin/python -m pytest` for subsequent Python test runs; `pytest` may not be installed globally or available on `PATH`.
