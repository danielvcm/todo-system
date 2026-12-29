import builtins
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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
        sys.path.insert(0, str(BACKEND_PATH))
        spec = importlib.util.spec_from_file_location(
            "todo_services_entrypoint_test", ENTRYPOINT_PATH
        )
        self.module = importlib.util.module_from_spec(spec)
        with patch.object(builtins, "service", _identity_service, create=True):
            spec.loader.exec_module(self.module)

        fd, self.db_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        run_migrations(self.db_path)
        self.module.DB_PATH = Path(self.db_path)

        fd, self.untrusted_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)

    def tearDown(self):
        sys.path.remove(str(BACKEND_PATH))
        for path in (self.db_path, self.untrusted_path):
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.remove(path + suffix)
                except FileNotFoundError:
                    pass

    def test_handle_request_returns_action_result_and_uses_configured_database(self):
        result = self.module.handle_request(
            "create_task",
            {
                "task": {
                    "title": "Wash dishes",
                    "due_date": "2026-06-27",
                },
                "db_path": self.untrusted_path,
            },
        )

        self.assertIn("created_id", result)
        self.assertEqual(result["task"]["title"], "Wash dishes")
        due = self.module.handle_request(
            "list_due",
            {"date": "2026-06-27"},
        )
        self.assertEqual(len(due["occurrences"]), 1)


if __name__ == "__main__":
    unittest.main()
