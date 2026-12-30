import builtins
import importlib
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from ha.horacio_tailored_components.todo_system_backend.todo_system.todo_db import run_migrations


ROOT = Path(__file__).resolve().parents[2]
BACKEND_PATH = ROOT / "ha" / "horacio_tailored_components" / "todo_system_backend"
ENTRYPOINT_PATH = ROOT / "ha" / "pyscript" / "todo_services.py"


def _identity_service(function=None, **_kwargs):
    if function is None:
        return lambda decorated: decorated
    return function


class TestPyscriptEntryPoint(unittest.TestCase):
    def setUp(self):
        backend_path = str(BACKEND_PATH)
        if backend_path in sys.path:
            sys.path.remove(backend_path)
        sys.path.append(backend_path)

        fd, self.db_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        run_migrations(self.db_path)

        config = importlib.import_module("todo_system.config")
        spec = importlib.util.spec_from_file_location(
            "todo_services_entrypoint_test", ENTRYPOINT_PATH
        )
        self.module = importlib.util.module_from_spec(spec)
        with (
            patch.object(builtins, "service", _identity_service, create=True),
            patch.object(config, "DB_PATH", Path(self.db_path)),
        ):
            spec.loader.exec_module(self.module)

        self.caller_context = SimpleNamespace(user_id="ha-member-1")
        self.notification_delivery = AsyncMock()
        self.module.hass = SimpleNamespace(
            services=SimpleNamespace(async_call=self.notification_delivery)
        )

        fd, self.untrusted_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        with self.module.DatabaseConnection(self.db_path) as conn:
            conn.execute(
                "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
                ("ha-member-1", "member-one"),
            )
            conn.commit()

    def call_as_member(self, action, params=None):
        return self.module.handle_request(
            action,
            params or {},
            context=self.caller_context,
        )

    def tearDown(self):
        sys.path.remove(str(BACKEND_PATH))
        for path in (self.db_path, self.untrusted_path):
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.remove(path + suffix)
                except FileNotFoundError:
                    pass

    def test_fixture_configures_temporary_database_and_notification_mock(self):
        self.assertEqual(
            Path(self.module.DB_PATH).resolve(),
            Path(self.db_path).resolve(),
        )
        self.assertIs(
            self.module.hass.services.async_call,
            self.notification_delivery,
        )

    def test_handle_request_returns_action_result_and_uses_configured_database(self):
        result = self.call_as_member(
            "create_task",
            {
                "task": {
                    "title": "Wash dishes",
                    "assignment_scope": "individual",
                    "assignee_ha_user_id": "ha-member-1",
                    "due_date": "2026-06-27",
                },
                "db_path": self.untrusted_path,
            },
        )

        self.assertIn("created_id", result)
        self.assertEqual(result["task"]["title"], "Wash dishes")
        due = self.call_as_member(
            "list_due",
            {"date": "2026-06-27"},
        )
        self.assertEqual(len(due["occurrences"]), 1)

    def test_handle_request_rejects_missing_or_unknown_context_identity(self):
        contexts = (None, SimpleNamespace(user_id=None), SimpleNamespace(user_id="unknown"))
        for context in contexts:
            with self.subTest(context=context):
                with self.assertRaisesRegex(RuntimeError, "authenticated household member"):
                    self.module.handle_request(
                        "list_users",
                        {"ha_user_id": "ha-member-1"},
                        context=context,
                    )

    def test_backend_helpers_are_loaded_from_the_deployed_backend_path(self):
        self.assertEqual(
            Path(self.module.list_due.__code__.co_filename).resolve(),
            BACKEND_PATH / "todo_system" / "tasks_utils.py",
        )

    def test_handle_request_uses_synchronized_context_not_request_identity(self):
        with patch.object(self.module, "create_task", return_value={"created_id": 7}) as create:
            result = self.module.handle_request(
                "create_task",
                {
                    "task": {"title": "Test"},
                    "ha_user_id": "forged-member",
                },
                context=self.caller_context,
            )

        self.assertEqual(result, {"created_id": 7})
        create.assert_called_once_with(
            {"title": "Test"},
            db_path=str(Path(self.db_path).resolve()),
            caller_ha_user_id="ha-member-1",
        )

    def test_due_list_filters_by_assignment_for_authenticated_member(self):
        with self.module.DatabaseConnection(self.db_path) as conn:
            conn.execute(
                "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
                ("ha-member-2", "member-two"),
            )
            conn.commit()

        created_ids = {}
        for scope, assignee in (
            ("individual", "ha-member-1"),
            ("individual", "ha-member-2"),
            ("shared", None),
            ("unassigned", None),
        ):
            result = self.module.create_task(
                {
                    "title": f"{scope}-{assignee}",
                    "assignment_scope": scope,
                    "assignee_ha_user_id": assignee,
                    "due_date": "2026-06-27",
                },
                db_path=self.db_path,
            )
            created_ids[(scope, assignee)] = result["created_id"]

        result = self.call_as_member(
            "list_due",
            {"date": "2026-06-27"},
        )

        self.assertEqual(
            {occurrence["task_id"] for occurrence in result["occurrences"]},
            {
                created_ids[("individual", "ha-member-1")],
                created_ids[("shared", None)],
            },
        )


if __name__ == "__main__":
    unittest.main()
