# todo-system

Minimal repository stub for the Household Chore Tracker.

Development:

- See `specs/001-household-chore-tracker/` for feature docs and tasks.
- Pyscripts live in `ha/pyscripts/` and are intended to be copied to Home Assistant's `/config/pyscripts/` during dev/deploy.
- Install repository development dependencies with `npm ci`, then run `npm run validate:yaml` to parse and validate all repository `.yaml` and `.yml` files. This check also runs in CI.

Python tests:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest tests/unit/test_assistant_actions.py tests/integration/test_assistant_actions.py
```

Use `.venv/bin/python -m pytest` for subsequent Python test runs; `pytest` may not be installed globally or available on `PATH`.
