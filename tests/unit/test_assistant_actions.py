import sqlite3
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from ha.pyscripts.assistant_actions import (
    complete_assistant_task,
    create_assistant_task,
    get_due_assistant_tasks,
    is_iso_date,
    list_household_members,
    resolve_username_exact,
    validate_positive_interval,
)
from ha.pyscripts.recurrence import parse_recurrence
from ha.pyscripts.todo_db import run_migrations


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

    def tearDown(self):
        os.remove(self.db_path)

    def test_parse_recurrence_modes(self):
        self.assertEqual(
            parse_recurrence('{"interval_days": 7, "mode": "fixed_interval"}')['mode'],
            "fixed_interval",
        )
        self.assertEqual(
            parse_recurrence('{"interval_days": 3, "mode": "after_completion"}')['mode'],
            "after_completion",
        )

    def test_pyscript_config_loads_without_file_global(self):
        config_path = Path(__file__).parents[2] / "ha" / "pyscripts" / "config.py"
        namespace = {}
        exec(compile(config_path.read_text(), str(config_path), "exec"), namespace)
        self.assertEqual(
            namespace["HERE"],
            Path("/config/pyscript/modules/pyscripts"),
        )

    def test_parse_recurrence_rejects_invalid_mode_and_interval(self):
        self.assertIsNone(parse_recurrence('{"interval_days": 0, "mode": "fixed_interval"}'))
        self.assertIsNone(parse_recurrence('{"interval_days": 7, "mode": "unknown"}'))

    def test_iso_date_validation(self):
        self.assertTrue(is_iso_date("2026-12-21"))
        self.assertFalse(is_iso_date("2026-02-30"))
        self.assertFalse(is_iso_date("12/21/2026"))

    def test_positive_interval_validation(self):
        self.assertEqual(validate_positive_interval(7), 7)
        self.assertEqual(validate_positive_interval(7.0), 7)
        self.assertIsNone(validate_positive_interval(0))
        self.assertIsNone(validate_positive_interval("not-an-int"))

    def test_exact_username_resolution_is_unique(self):
        conn = sqlite3.connect(":memory:")
        conn.execute(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, ha_user_id TEXT, username TEXT)"
        )
        conn.execute(
            "INSERT INTO users(ha_user_id, username) VALUES (?, ?), (?, ?)",
            ("ha-alex", "alex", "ha-sam", "sam"),
        )
        self.assertEqual(resolve_username_exact("alex", conn)["ha_user_id"], "ha-alex")
        self.assertIsNone(resolve_username_exact("Alex", conn))
        self.assertIsNone(resolve_username_exact("unknown", conn))

    def test_list_household_members_returns_only_usernames(self):
        result = list_household_members(self.db_path)

        self.assertEqual(result["status"], "ok")
        self.assertEqual(
            result["data"]["members"],
            [{"username": "alex"}, {"username": "sam"}],
        )
        self.assertNotIn("ha_user_id", repr(result))
        self.assertNotIn('"id"', repr(result))

    def test_list_household_members_uses_configured_db_path_by_default(self):
        with patch("ha.pyscripts.assistant_actions.DB_PATH", self.db_path):
            result = list_household_members()

        self.assertEqual(result["status"], "ok")
        self.assertEqual(
            result["data"]["members"],
            [{"username": "alex"}, {"username": "sam"}],
        )

    def test_create_rejects_missing_or_blank_title(self):
        for title in (None, "", "   "):
            with self.subTest(title=title):
                result = create_assistant_task({"title": title}, self.db_path)
                self.assertEqual(result["status"], "error")
        self.assertEqual(self._task_count(), 0)

    def test_create_validates_assignment_scope_and_username(self):
        cases = [
            {"title": "Task", "assignment_scope": "other"},
            {"title": "Task", "assignment_scope": "individual"},
            {
                "title": "Task",
                "assignment_scope": "individual",
                "assignee_username": "missing",
            },
            {
                "title": "Task",
                "assignment_scope": "shared",
                "assignee_username": "alex",
            },
        ]
        for fields in cases:
            with self.subTest(fields=fields):
                self.assertEqual(create_assistant_task(fields, self.db_path)["status"], "error")
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
            ("ha-alex-duplicate", "alex"),
        )
        conn.commit()
        conn.close()
        self.assertEqual(
            create_assistant_task(
                {
                    "title": "Task",
                    "assignment_scope": "individual",
                    "assignee_username": "alex",
                },
                self.db_path,
            )["status"],
            "error",
        )
        self.assertEqual(self._task_count(), 0)

    def test_create_rejects_invalid_dates_and_conflicting_schedules(self):
        cases = [
            {"title": "Task", "due_date": "2026-02-30"},
            {"title": "Task", "start_due_date": "2026-01-02"},
            {"title": "Task", "recurrence_interval_days": 7},
            {
                "title": "Task",
                "start_due_date": "2026-01-03",
                "end_due_date": "2026-01-02",
            },
            {
                "title": "Task",
                "due_date": "2026-01-01",
                "start_due_date": "2026-01-01",
                "end_due_date": "2026-01-02",
            },
            {
                "title": "Task",
                "start_due_date": "2026-01-01",
                "end_due_date": "2026-01-02",
                "recurrence_interval_days": 1,
            },
            {
                "title": "Task",
                "due_date": "2026-01-01",
                "recurrence_interval_days": 1,
            },
        ]
        for fields in cases:
            with self.subTest(fields=fields):
                self.assertEqual(create_assistant_task(fields, self.db_path)["status"], "error")
        self.assertEqual(self._task_count(), 0)

    def test_create_validates_recurrence_fields(self):
        cases = (
            {"recurrence_interval_days": 0},
            {"recurrence_interval_days": 2, "recurrence_mode": "unknown"},
            {"recurrence_interval_days": 1.5},
            {"recurrence_mode": "after_completion"},
        )
        for fields in cases:
            with self.subTest(fields=fields):
                result = create_assistant_task(
                    {
                        "title": "Recurring",
                        "start_due_date": "2026-01-01",
                        **fields,
                    },
                    self.db_path,
                )
                self.assertEqual(result["status"], "error")
        self.assertEqual(self._task_count(), 0)

    def test_create_accepts_integer_recurrence_interval_rendered_as_text(self):
        result = create_assistant_task(
            {
                "title": "Recurring",
                "start_due_date": "2026-01-01",
                "recurrence_interval_days": "7",
                "recurrence_mode": "after_completion",
            },
            self.db_path,
        )

        self.assertEqual(result["status"], "ok")
        self.assertEqual(
            result["data"]["recurrence_rule"],
            {"interval_days": 7, "mode": "after_completion"},
        )

    def test_create_defaults_recurrence_mode_to_fixed_interval(self):
        result = create_assistant_task(
            {
                "title": "Recurring",
                "start_due_date": "2026-01-01",
                "recurrence_interval_days": 7,
            },
            self.db_path,
        )

        self.assertEqual(result["status"], "ok")
        self.assertEqual(
            result["data"]["recurrence_rule"],
            {"interval_days": 7, "mode": "fixed_interval"},
        )

    def test_due_task_retrieval_validates_and_projects_results(self):
        invalid = get_due_assistant_tasks("2026-02-30", self.db_path)
        self.assertEqual(invalid["status"], "error")

        from ha.pyscripts.todo_services import create_task

        individual = create_task(
            {
                "title": "Individual",
                "description": "Kitchen",
                "assignment_scope": "individual",
                "assignee_ha_user_id": "ha-alex",
                "due_date": "2026-12-21",
            },
            db_path=self.db_path,
        )
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "INSERT INTO occurrences(task_id, due_date, completed_at) VALUES (?, ?, ?)",
            (individual["created_id"], "2026-12-21", "2026-12-21T15:04:05+00:00"),
        )
        conn.commit()
        conn.close()
        create_task(
            {
                "title": "Shared",
                "assignment_scope": "shared",
                "start_due_date": "2026-12-21",
                "end_due_date": "2026-12-23",
            },
            db_path=self.db_path,
        )

        result = get_due_assistant_tasks("2026-12-21", self.db_path)
        self.assertEqual(result["status"], "ok")
        occurrences = result["data"]["occurrences"]
        self.assertEqual(len(occurrences), 2)
        individual = next(item for item in occurrences if item["title"] == "Individual")
        shared = next(item for item in occurrences if item["title"] == "Shared")
        self.assertEqual(individual["assignee_usernames"], ["alex"])
        self.assertEqual(individual["completed"], True)
        self.assertEqual(individual["completed_at"], "2026-12-21T15:04:05+00:00")
        self.assertEqual(shared["assignment_scope"], "shared")
        self.assertEqual(shared["assignee_usernames"], ["alex", "sam"])
        self.assertNotIn("ha_user_id", repr(result))
        self.assertNotIn('"id"', repr(result))

    def test_due_task_retrieval_supports_default_and_empty_dates(self):
        result = get_due_assistant_tasks(None, self.db_path)
        self.assertEqual(result["status"], "ok")
        self.assertTrue(is_iso_date(result["data"]["date"]))
        self.assertEqual(result["data"]["occurrences"], [])

    def test_complete_task_validation_repetition_and_shared_state(self):
        from ha.pyscripts.todo_services import create_task

        task = create_task(
            {
                "title": "Complete me",
                "assignment_scope": "shared",
                "due_date": "2026-12-21",
            },
            db_path=self.db_path,
        )
        task_id = task["created_id"]

        for invalid in (
            {"task_id": 999999, "due_date": "2026-12-21"},
            {"task_id": task_id, "due_date": "2026-02-30"},
            {"task_id": task_id, "due_date": "2026-12-22"},
            {"task_id": "bad", "due_date": "2026-12-21"},
        ):
            with self.subTest(invalid=invalid):
                result = complete_assistant_task(
                    invalid["task_id"],
                    invalid["due_date"],
                    self.db_path,
                )
                self.assertEqual(result["status"], "error")

        first = complete_assistant_task(task_id, "2026-12-21", self.db_path)
        second = complete_assistant_task(task_id, "2026-12-21", self.db_path)
        self.assertEqual(first["status"], "ok")
        self.assertEqual(second["status"], "ok")
        self.assertEqual(first["data"]["completed_at"], second["data"]["completed_at"])

        conn = sqlite3.connect(self.db_path)
        count = conn.execute(
            "SELECT COUNT(*) FROM occurrences WHERE task_id = ? AND due_date = ?",
            (task_id, "2026-12-21"),
        ).fetchone()[0]
        scope = conn.execute(
            "SELECT assignment_scope FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()[0]
        conn.close()
        self.assertEqual(count, 1)
        self.assertEqual(scope, "shared")

    def test_complete_unscheduled_task_without_date_records_today(self):
        task = create_assistant_task({"title": "Unscheduled task"}, self.db_path)
        task_id = task["data"]["task_id"]
        today = datetime.now().astimezone().date().isoformat()

        result = complete_assistant_task(task_id, db_path=self.db_path)

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["data"]["due_date"], today)
        due = get_due_assistant_tasks(today, self.db_path)
        occurrence = next(
            item for item in due["data"]["occurrences"]
            if item["task_id"] == task_id
        )
        self.assertTrue(occurrence["completed"])

    def test_completion_without_date_resolves_current_scheduled_occurrence(self):
        today = datetime.now().astimezone().date()
        fixed_start = (today - timedelta(days=7)).isoformat()
        fixed_task = create_assistant_task(
            {
                "title": "Fixed task",
                "start_due_date": fixed_start,
                "recurrence_interval_days": 7,
                "recurrence_mode": "fixed_interval",
            },
            self.db_path,
        )
        fixed_result = complete_assistant_task(
            fixed_task["data"]["task_id"],
            db_path=self.db_path,
        )
        self.assertEqual(fixed_result["status"], "ok")
        self.assertEqual(fixed_result["data"]["due_date"], today.isoformat())

        window_task = create_assistant_task(
            {
                "title": "Window task",
                "start_due_date": (today - timedelta(days=1)).isoformat(),
                "end_due_date": (today + timedelta(days=1)).isoformat(),
            },
            self.db_path,
        )
        window_result = complete_assistant_task(
            window_task["data"]["task_id"],
            db_path=self.db_path,
        )
        self.assertEqual(window_result["status"], "ok")
        self.assertEqual(window_result["data"]["due_date"], today.isoformat())

        not_due_today = create_assistant_task(
            {
                "title": "Not due today",
                "start_due_date": (today - timedelta(days=1)).isoformat(),
                "recurrence_interval_days": 7,
                "recurrence_mode": "fixed_interval",
            },
            self.db_path,
        )
        result = complete_assistant_task(
            not_due_today["data"]["task_id"],
            db_path=self.db_path,
        )
        self.assertEqual(result["status"], "error")
        self.assertIn("due_date is required", result["error"])

    def _task_count(self):
        conn = sqlite3.connect(self.db_path)
        count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        conn.close()
        return count


if __name__ == "__main__":
    unittest.main()
