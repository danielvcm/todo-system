<!-- SPECKIT START -->
For additional context about technologies to be used, project structure,
shell commands, and other important information, read the current plan
at specs/001-household-chore-tracker/plan.md
<!-- SPECKIT END -->

## Persistent Spec Kit implementation rules

All Spec Kit agents (specify, plan, tasks, implement, and analyze) MUST follow
these repository-specific Home Assistant/Pyscript constraints:

- Keep `ha/pyscript/assistant_actions.py` as the thin Pyscript service entry
  point. Register each service with a direct, top-level
  `@service(supports_response="only")` decorator. Do not use dynamic service
  registration, decorator factories, or conditional registration.
- Put assistant action validation and response/business logic in
  `ha/pyscripts/assistant_actions.py`. Import it from the entry point as
  `pyscripts.assistant_actions`; keep deployed module imports absolute
  (`pyscripts.*`) because Pyscript does not provide a normal relative-package
  context. Retain any local-test import fallback already used by the package.
- Keep Pyscript's service domain as `pyscript`; service names come from the
  decorated function names. Do not invent a `todo_system` or `todo_service`
  service domain.
- Preserve the existing `ha/pyscripts/` package layout and public behavior.
  In particular, do not replace, relocate, or broadly rewrite
  `ha/pyscripts/todo_services.py`. Make only narrow, additive changes required
  by a task, reuse its existing service functions, and preserve their existing
  callers and database behavior.
- Do not use generator-based `@contextmanager` helpers in Pyscript-loaded
  modules; Pyscript can transform the generator into a coroutine that the
  context-manager wrapper cannot iterate. Use a class-based context manager
  and preserve the existing `with_db(...)` call interface.
- Keep the action runtime deployed to `/config/pyscript/` and its importable
  modules under `/config/pyscript/modules/pyscripts/`. Preserve the configured
  SQLite database path; do not move or recreate the database as part of action
  work.
- Treat the `DB_PATH` resolved from `todo_system.config` as authoritative when
  the installed custom backend is present. Every assistant adapter must pass
  its resolved `db_path` explicitly to storage helpers; do not rely on a
  helper's default path or call a storage helper with `db_path=None`, since its
  local Pyscript config may point at a different database.

Read the current feature plan for details before changing Home Assistant code.
