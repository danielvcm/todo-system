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
    update_assistant_task,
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
        self.assertEqual(len(occurrences), 1)
        self.assertNotIn("Individual", [item["title"] for item in occurrences])
        shared = occurrences[0]
        self.assertEqual(shared["title"], "Shared")
        self.assertFalse(shared["completed"])
        self.assertIsNone(shared["completed_at"])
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
        self.assertEqual(due["data"]["occurrences"], [])
        conn = sqlite3.connect(self.db_path)
        saved = conn.execute(
            "SELECT due_date, completed_at FROM occurrences WHERE task_id = ?",
            (task_id,),
        ).fetchone()
        conn.close()
        self.assertEqual(saved[0], today)
        self.assertIsNotNone(saved[1])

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

    def test_update_allows_partial_omissions_and_explicit_clear(self):
        created = create_assistant_task(
            {
                "title": "Original",
                "description": "Keep me",
                "assignment_scope": "individual",
                "assignee_username": "alex",
                "due_date": "2026-12-21",
            },
            self.db_path,
        )
        task_id = created["data"]["task_id"]

        updated = update_assistant_task(
            {"task_id": task_id, "description": "Changed"},
            self.db_path,
        )
        self.assertEqual(updated["status"], "ok")
        self.assertEqual(updated["data"]["updated_fields"], ["description"])

        conn = sqlite3.connect(self.db_path)
        row = conn.execute(
            "SELECT title, description, assignment_scope, assignee_ha_user_id, due_date "
            "FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        conn.close()
        self.assertEqual(
            row,
            ("Original", "Changed", "individual", "ha-alex", "2026-12-21"),
        )

        cleared = update_assistant_task(
            {"task_id": task_id, "description": None},
            self.db_path,
        )
        self.assertEqual(cleared["status"], "ok")

    def test_update_rejects_unknown_fields_invalid_assignment_and_is_atomic(self):
        created = create_assistant_task(
            {"title": "Atomic", "assignment_scope": "unassigned", "due_date": "2026-12-21"},
            self.db_path,
        )
        task_id = created["data"]["task_id"]

        cases = [
            {"task_id": task_id},
            {"task_id": task_id, "unknown": "value"},
            {"task_id": task_id, "title": "   "},
            {"task_id": task_id, "assignment_scope": "individual"},
            {"task_id": task_id, "assignment_scope": "individual", "assignee_username": "missing"},
            {"task_id": task_id, "due_date": "2026-02-30"},
            {"task_id": task_id, "title": "Should not persist", "due_date": "2026-02-30"},
        ]
        for fields in cases:
            with self.subTest(fields=fields):
                result = update_assistant_task(fields, self.db_path)
                self.assertEqual(result["status"], "error")

        conn = sqlite3.connect(self.db_path)
        row = conn.execute(
            "SELECT title, assignment_scope, due_date FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        conn.close()
        self.assertEqual(row, ("Atomic", "unassigned", "2026-12-21"))

    def test_update_assignment_schedule_and_recurrence_transitions(self):
        created = create_assistant_task(
            {
                "title": "Transitions",
                "start_due_date": "2026-12-21",
                "recurrence_interval_days": 7,
                "recurrence_mode": "fixed_interval",
            },
            self.db_path,
        )
        task_id = created["data"]["task_id"]

        shared = update_assistant_task(
            {"task_id": task_id, "assignment_scope": "shared"},
            self.db_path,
        )
        self.assertEqual(shared["status"], "ok")

        changed_mode = update_assistant_task(
            {
                "task_id": task_id,
                "recurrence_mode": "after_completion",
            },
            self.db_path,
        )
        self.assertEqual(changed_mode["status"], "ok")
        self.assertEqual(
            changed_mode["data"].get("recurrence_rule"),
            {"interval_days": 7, "mode": "after_completion"},
        )

        cleared = update_assistant_task(
            {"task_id": task_id, "clear_recurrence": True},
            self.db_path,
        )
        self.assertEqual(cleared["status"], "ok")

        conn = sqlite3.connect(self.db_path)
        row = conn.execute(
            "SELECT assignment_scope, assignee_ha_user_id, due_date, "
            "start_due_date, recurrence_rule "
            "FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        conn.close()
        self.assertEqual(
            row,
            ("shared", None, "2026-12-21", None, None),
        )

    def test_clearing_recurrence_preserves_next_pending_date_and_history(self):
        today = datetime.now().astimezone().date()
        start = (today - timedelta(days=7)).isoformat()
        created = create_assistant_task(
            {
                "title": "Stop fixed recurrence",
                "start_due_date": start,
                "recurrence_interval_days": 7,
                "recurrence_mode": "fixed_interval",
            },
            self.db_path,
        )
        task_id = created["data"]["task_id"]
        completed = complete_assistant_task(task_id, start, self.db_path)
        self.assertEqual(completed["status"], "ok")

        cleared = update_assistant_task(
            {"task_id": task_id, "clear_recurrence": True},
            self.db_path,
        )

        self.assertEqual(cleared["status"], "ok", cleared)
        self.assertEqual(cleared["data"]["due_date"], today.isoformat())
        self.assertIsNone(cleared["data"]["start_due_date"])

        conn = sqlite3.connect(self.db_path)
        task = conn.execute(
            "SELECT due_date, start_due_date, recurrence_rule FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        history_count = conn.execute(
            "SELECT COUNT(*) FROM occurrences WHERE task_id = ? AND completed_at IS NOT NULL",
            (task_id,),
        ).fetchone()[0]
        conn.close()
        self.assertEqual(task, (today.isoformat(), None, None))
        self.assertEqual(history_count, 1)

    def test_clearing_after_completion_recurrence_preserves_next_date(self):
        start = (datetime.now().astimezone().date() - timedelta(days=5)).isoformat()
        created = create_assistant_task(
            {
                "title": "Stop completion-relative recurrence",
                "start_due_date": start,
                "recurrence_interval_days": 3,
                "recurrence_mode": "after_completion",
            },
            self.db_path,
        )
        task_id = created["data"]["task_id"]
        completed = complete_assistant_task(task_id, start, self.db_path)
        self.assertEqual(completed["status"], "ok")
        completion_date = datetime.fromisoformat(
            completed["data"]["completed_at"]
        ).astimezone().date()
        expected_due_date = (completion_date + timedelta(days=3)).isoformat()

        cleared = update_assistant_task(
            {"task_id": task_id, "clear_recurrence": True},
            self.db_path,
        )

        self.assertEqual(cleared["status"], "ok", cleared)
        self.assertEqual(cleared["data"]["due_date"], expected_due_date)
        self.assertIsNone(cleared["data"]["start_due_date"])

    def test_update_converts_single_due_date_to_recurrence_start(self):
        created = create_assistant_task(
            {"title": "Convert schedule", "due_date": "2026-12-21"},
            self.db_path,
        )
        task_id = created["data"]["task_id"]

        updated = update_assistant_task(
            {
                "task_id": task_id,
                "due_date": "",
                "start_due_date": "2026-12-23",
                "recurrence_interval_days": 7,
            },
            self.db_path,
        )
        self.assertEqual(updated["status"], "ok", updated)
        self.assertIn("due_date", updated["data"]["updated_fields"])
        self.assertIsNone(updated["data"]["due_date"])
        self.assertEqual(updated["data"]["start_due_date"], "2026-12-23")

        conn = sqlite3.connect(self.db_path)
        row = conn.execute(
            "SELECT due_date, start_due_date, recurrence_rule FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        conn.close()
        self.assertEqual(
            row,
            (None, "2026-12-23", '{"interval_days": 7, "mode": "fixed_interval"}'),
        )

        second = create_assistant_task(
            {"title": "Use old date", "due_date": "2026-12-24"},
            self.db_path,
        )
        inferred = update_assistant_task(
            {
                "task_id": second["data"]["task_id"],
                "recurrence_interval_days": 3,
            },
            self.db_path,
        )
        self.assertEqual(inferred["status"], "ok", inferred)
        self.assertIsNone(inferred["data"]["due_date"])
        self.assertEqual(inferred["data"]["start_due_date"], "2026-12-24")
        conn = sqlite3.connect(self.db_path)
        inferred_row = conn.execute(
            "SELECT due_date, start_due_date FROM tasks WHERE id = ?",
            (second["data"]["task_id"],),
        ).fetchone()
        conn.close()
        self.assertEqual(inferred_row, (None, "2026-12-24"))

    def _task_count(self):
        conn = sqlite3.connect(self.db_path)
        count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        conn.close()
        return count


if __name__ == "__main__":
    unittest.main()
