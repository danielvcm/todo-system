import ast
import builtins
import importlib
import importlib.util
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
BACKEND_PATH = ROOT / "ha" / "horacio_tailored_components" / "todo_system_backend"
ENTRYPOINT_PATH = ROOT / "ha" / "pyscript" / "todo_services.py"

if str(BACKEND_PATH) not in sys.path:
    sys.path.insert(0, str(BACKEND_PATH))

from todo_system.recurrence import parse_recurrence
from todo_system.tasks_utils import create_task
from todo_system.todo_db import run_migrations
from todo_system.users_utils import get_user_by_username


def _identity_service(function=None, **_kwargs):
    if function is None:
        return lambda decorated: decorated
    return function


class TestAssistantActionFoundations(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        run_migrations(self.db_path)
        conn = sqlite3.connect(self.db_path)
        conn.executemany(
            "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
            [("ha-alex", "alex"), ("ha-sam", "sam")],
        )
        conn.commit()
        conn.close()

        config = importlib.import_module("todo_system.config")
        spec = importlib.util.spec_from_file_location(
            f"todo_services_unit_test_{id(self)}",
            ENTRYPOINT_PATH,
        )
        self.module = importlib.util.module_from_spec(spec)
        with (
            patch.object(builtins, "service", _identity_service, create=True),
            patch.object(config, "DB_PATH", Path(self.db_path)),
        ):
            spec.loader.exec_module(self.module)
        self.module.DB_PATH = Path(self.db_path)
        self.caller = SimpleNamespace(user_id="ha-alex")

    def tearDown(self):
        for suffix in ("", "-wal", "-shm"):
            try:
                os.remove(self.db_path + suffix)
            except FileNotFoundError:
                pass

    def _task_count(self) -> int:
        with sqlite3.connect(self.db_path) as conn:
            return conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]

    def test_pyscript_entry_point_registers_all_named_services(self):
        entry_path = ROOT / "ha/pyscript/todo_services.py"
        tree = ast.parse(entry_path.read_text())
        registered = set()
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in node.decorator_list:
                if not isinstance(decorator, ast.Call):
                    continue
                if isinstance(decorator.func, ast.Name) and decorator.func.id == "service":
                    registered.add(node.name)

        self.assertTrue(
            {
                "handle_request",
                "todo_list_household_members",
                "todo_search_tasks",
                "todo_create_task",
                "todo_get_due_tasks",
                "todo_complete_task",
                "todo_skip_occurrence",
                "todo_update_task",
                "todo_delete_task",
                "todo_get_task_history",
            }.issubset(registered)
        )

    def test_assistant_yaml_scripts_map_to_corresponding_services(self):
        yaml_path = ROOT / "ha/assistant_actions.yaml"
        text = yaml_path.read_text()
        service_names = (
            "todo_list_household_members",
            "todo_search_tasks",
            "todo_create_task",
            "todo_get_due_tasks",
            "todo_complete_task",
            "todo_skip_occurrence",
            "todo_update_task",
            "todo_delete_task",
            "todo_get_task_history",
        )
        for service_name in service_names:
            script_id = f"todo_{service_name.removeprefix('todo_')}"
            self.assertIn(f"{script_id}:", text)
            self.assertIn(f"pyscript.{service_name}", text)

        deploy_path = ROOT / "scripts/deploy_to_ha.sh"
        deploy_text = deploy_path.read_text()
        self.assertNotIn("todo.sqlite\" \"${HA_SSH_TARGET}", deploy_text)
        self.assertIn("Never copies, replaces, moves, recreates", deploy_text)
        for flag in ("--all", "--backend-only", "--assistant-only", "--frontend-only", "--rollback"):
            self.assertIn(flag, deploy_text)
        self.assertIn("ha/pyscript/todo_services.py", deploy_text)
        self.assertIn("www-todo-system", deploy_text)
        self.assertIn("${BACKEND_DIR}/data/todo.sqlite", deploy_text)
        self.assertNotIn("${BACKEND_DIR}/todo_system/data/todo.sqlite", deploy_text)
        self.assertNotIn("ha/pyscript/assistant_actions.py", deploy_text)
        self.assertNotIn("ha/pyscripts/", deploy_text)
        self.assertIn(
            "ha/horacio_tailored_components/todo_system_backend/todo_system/",
            deploy_text,
        )
        self.assertIn(
            "${HA_CONFIG_DIR}/horacio_tailored_components/todo_system_backend",
            deploy_text,
        )
        for obsolete in (
            "scripts/deploy_assistant_actions.sh",
            "scripts/deploy_todo_services.sh",
            "scripts/deploy_to_ha.ps1",
        ):
            self.assertFalse((ROOT / obsolete).exists(), f"{obsolete} should be removed")

    def test_canonical_config_loads_without_file_global(self):
        config_path = (
            ROOT
            / "ha/horacio_tailored_components/todo_system_backend/todo_system/config.py"
        )
        namespace = {}
        exec(compile(config_path.read_text(), str(config_path), "exec"), namespace)
        self.assertIn("DB_PATH", namespace)

    def test_parse_recurrence_modes_and_rejects_invalid(self):
        self.assertEqual(parse_recurrence('{"interval_days": 7}')["mode"], "fixed_interval")
        self.assertEqual(
            parse_recurrence('{"interval_days": 3, "mode": "after_completion"}')["mode"],
            "after_completion",
        )
        with self.assertRaises(ValueError):
            parse_recurrence('{"interval_days": 0, "mode": "fixed_interval"}')
        with self.assertRaises(ValueError):
            parse_recurrence('{"interval_days": 7, "mode": "unknown"}')

    def test_iso_date_validation(self):
        self.assertEqual(
            self.module._assistant_iso_date("2026-12-21", "due_date"),
            "2026-12-21",
        )
        for bad in ("2026-02-30", "12/21/2026", ""):
            with self.assertRaises(ValueError):
                self.module._assistant_iso_date(bad, "due_date")

    def test_assistant_privacy_redaction(self):
        redacted = self.module._redact_home_assistant_ids(
            {
                "task_id": 91,
                "title": "Kitchen",
                "ha_user_id": "ha-secret",
                "assignee_ha_user_id": "ha-alex",
                "completed_by_ha_user_id": "ha-sam",
                "skipped_by_ha_user_id": "ha-sam",
            }
        )
        self.assertEqual(redacted["task_id"], 91)
        self.assertEqual(redacted["title"], "Kitchen")
        for key in (
            "ha_user_id",
            "assignee_ha_user_id",
            "completed_by_ha_user_id",
            "skipped_by_ha_user_id",
        ):
            self.assertNotIn(key, redacted)

    def test_exact_username_resolution_is_unique(self):
        self.assertEqual(
            get_user_by_username("alex", db_path=self.db_path)["ha_user_id"],
            "ha-alex",
        )
        self.assertIsNone(get_user_by_username("unknown", db_path=self.db_path))

    def test_list_household_members_returns_only_usernames(self):
        result = self.module.todo_list_household_members(context=self.caller)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(
            result["data"]["members"],
            [{"username": "alex"}, {"username": "sam"}],
        )
        self.assertNotIn("ha_user_id", repr(result))
        self.assertNotIn("ha-alex", repr(result))

    def test_create_validation_and_assignment_scopes(self):
        for bad_kwargs in (
            {"title": ""},
            {"title": "   "},
            {"title": "Task", "assignment_scope": "other"},
            {"title": "Task", "assignment_scope": "individual"},
            {"title": "Task", "assignment_scope": "individual", "assignee_username": "missing"},
            {"title": "Task", "assignment_scope": "shared", "assignee_username": "alex"},
            {"title": "Task", "start_due_date": "2026-12-22", "end_due_date": "2026-12-20"},
            {"title": "Task", "start_due_date": "2026-12-21", "recurrence_interval_days": 0},
        ):
            with self.subTest(bad_kwargs=bad_kwargs):
                res = self.module.todo_create_task(**bad_kwargs, context=self.caller)
                self.assertEqual(res["status"], "error")
        self.assertEqual(self._task_count(), 0)

        created = self.module.todo_create_task(
            title="Shared weekly",
            assignment_scope="shared",
            start_due_date="2026-12-21",
            recurrence_interval_days="7",
            context=self.caller,
        )
        self.assertEqual(created["status"], "ok")
        self.assertEqual(created["data"]["assignee_usernames"], ["alex", "sam"])
        self.assertEqual(
            created["data"]["recurrence_rule"],
            {"interval_days": 7, "mode": "fixed_interval"},
        )

    def test_due_task_retrieval_and_privacy(self):
        invalid = self.module.todo_get_due_tasks("2026-02-30", context=self.caller)
        self.assertEqual(invalid["status"], "error")

        create_task(
            {
                "title": "Shared",
                "assignment_scope": "shared",
                "start_due_date": "2026-12-21",
                "end_due_date": "2026-12-23",
            },
            db_path=self.db_path,
        )
        result = self.module.todo_get_due_tasks("2026-12-21", context=self.caller)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(len(result["data"]["occurrences"]), 1)
        self.assertEqual(result["data"]["occurrences"][0]["assignee_usernames"], ["alex", "sam"])
        self.assertNotIn("ha-alex", repr(result))

    def test_complete_task_validation_and_repetition(self):
        task = create_task(
            {
                "title": "Complete me",
                "assignment_scope": "shared",
                "due_date": "2026-12-21",
            },
            db_path=self.db_path,
        )
        task_id = task["created_id"]

        for bad_id, bad_date in (
            (999999, "2026-12-21"),
            (task_id, "2026-02-30"),
            (task_id, "2026-12-20"),
        ):
            self.assertEqual(
                self.module.todo_complete_task(bad_id, bad_date, context=self.caller)["status"],
                "error",
            )

        first = self.module.todo_complete_task(task_id, "2026-12-21", context=self.caller)
        second = self.module.todo_complete_task(task_id, "2026-12-21", context=self.caller)
        self.assertEqual(first["status"], "ok")
        self.assertFalse(first["data"]["already_completed"])
        self.assertEqual(second["status"], "ok")
        self.assertTrue(second["data"]["already_completed"])
        self.assertEqual(first["data"]["completed_at"], second["data"]["completed_at"])

    def test_update_partial_clear_and_atomic_rejection(self):
        created = self.module.todo_create_task(
            title="Initial",
            description="keep me",
            assignment_scope="individual",
            assignee_username="alex",
            due_date="2026-12-21",
            context=self.caller,
        )
        task_id = created["data"]["task_id"]

        updated = self.module.todo_update_task(
            task_id=task_id,
            title="Renamed",
            context=self.caller,
        )
        self.assertEqual(updated["status"], "ok")
        self.assertEqual(updated["data"]["title"], "Renamed")
        with sqlite3.connect(self.db_path) as conn:
            desc_row = conn.execute(
                "SELECT description FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        self.assertEqual(desc_row[0], "keep me")

        invalid = self.module.todo_update_task(
            task_id=task_id,
            title="Must not persist",
            start_due_date="2026-12-22",
            end_due_date="2026-12-20",
            context=self.caller,
        )
        self.assertEqual(invalid["status"], "error")
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT title FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        self.assertEqual(row[0], "Renamed")

    def test_search_validation_ranking_and_limit(self):
        self.assertEqual(
            self.module.todo_search_tasks(context=self.caller)["status"],
            "error",
        )
        self.assertEqual(
            self.module.todo_search_tasks(query="   ", context=self.caller)["status"],
            "error",
        )
        self.assertEqual(
            self.module.todo_search_tasks(query="a", limit=0, context=self.caller)["status"],
            "error",
        )

        for index in range(12):
            create_task(
                {"title": f"Kitchen {index}", "assignment_scope": "shared"},
                db_path=self.db_path,
            )

        res = self.module.todo_search_tasks(query="kitchen", context=self.caller)
        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["data"]["truncated"])
        self.assertEqual(len(res["data"]["tasks"]), 10)
        self.assertNotIn("ha-alex", repr(res))

    def test_delete_requires_confirmation_and_existing_task(self):
        created = self.module.todo_create_task(
            title="Delete me",
            context=self.caller,
        )
        task_id = created["data"]["task_id"]
        self.assertEqual(
            self.module.todo_delete_task(task_id, confirmed=False, context=self.caller)["status"],
            "error",
        )
        self.assertEqual(
            self.module.todo_delete_task(99999, confirmed=True, context=self.caller)["status"],
            "error",
        )
        deleted = self.module.todo_delete_task(task_id, confirmed=True, context=self.caller)
        self.assertEqual(deleted["status"], "ok")
        self.assertTrue(deleted["data"]["deleted"])

    def test_history_validation_and_isolation(self):
        task_a = create_task({"title": "A", "due_date": "2026-12-21"}, db_path=self.db_path)["created_id"]
        self.assertEqual(
            self.module.todo_get_task_history(99999, context=self.caller)["status"],
            "error",
        )
        self.assertEqual(
            self.module.todo_get_task_history(task_a, limit=0, context=self.caller)["status"],
            "error",
        )
        empty = self.module.todo_get_task_history(task_a, context=self.caller)
        self.assertEqual(empty["status"], "ok")
        self.assertEqual(empty["data"]["total"], 0)
        self.assertEqual(empty["data"]["occurrences"], [])


if __name__ == "__main__":
    unittest.main()
