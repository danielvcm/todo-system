<!-- SPECKIT START -->
For additional context about technologies to be used, project structure,
shell commands, and other important information, read the current plan
at specs/003-shared-task-backend/plan.md
<!-- SPECKIT END -->

## Persistent Spec Kit implementation rules

All Spec Kit agents (specify, plan, tasks, implement, and analyze) MUST follow
these repository-specific Home Assistant/Pyscript constraints:

- Keep `ha/pyscript/todo_services.py` as the sole Pyscript service entrypoint
  for the panel and assistant-facing services. Preserve `handle_request` and
  register each named assistant `todo_*` service there with a direct,
  top-level `@service(supports_response="only")` decorator. Do not use dynamic
  service registration, decorator factories, or conditional registration.
- Do not add a runtime dependency on `ha/pyscripts/`,
  `pyscripts.assistant_actions`, or a separate assistant service entrypoint.
  Put reusable validation/domain behavior in `todo_system`; keep only
  interface-specific translation and assistant interaction safeguards in the
  corresponding `todo_services.py` service functions. Preserve all named
  assistant service contracts; do not replace them with a generic action
  selector.
- Keep Pyscript's service domain as `pyscript`; service names come from the
  decorated function names. Do not invent a `todo_system` or `todo_service`
  service domain.
- Do not use generator-based `@contextmanager` helpers in Pyscript-loaded
  modules; Pyscript can transform the generator into a coroutine that the
  context-manager wrapper cannot iterate. Use a class-based context manager
  and preserve the existing `with_db(...)` call interface.
- Treat the `DB_PATH` resolved from `todo_system.config` as authoritative when
  the installed custom backend is present. Every service path must pass its
  resolved `db_path` explicitly to storage helpers; do not rely on a helper's
  default path or call a storage helper with `db_path=None`, since another
  module's config may point at a different database.
- Resolve the caller from injected Home Assistant service context and confirm
  current membership; never use ordinary request parameters as proof of
  identity. Keep raw Home Assistant IDs out of user-facing results.
- Keep the deployed `/config/pyscript/` directory and canonical backend path.
  Retire stale assistant module copies only after caller/test migration,
  service compatibility checks, and a rollback plan; never move or recreate
  the configured database.

Read the current feature plan for details before changing Home Assistant code.
