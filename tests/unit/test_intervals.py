import os
import sqlite3
import tempfile
import unittest
from ha.horacio_tailored_components.todo_system_backend.todo_system.todo_db import run_migrations
from ha.horacio_tailored_components.todo_system_backend.todo_system.tasks_utils import create_task, list_due


class TestIntervals(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        run_migrations(self.db_path)

    def tearDown(self):
        try:
            os.remove(self.db_path)
        except Exception:
            pass

    def test_interval_inclusion_and_exclusion(self):
        task = {
            "title": "Interval Task",
            "start_due_date": "2026-06-10",
            "end_due_date": "2026-06-12",
        }
        res = create_task(task, db_path=self.db_path)
        tid = res["created_id"]

        # date before range is excluded
        r_before = list_due("2026-06-09", db_path=self.db_path)
        self.assertFalse(any(o["task_id"] == tid for o in r_before["occurrences"]))

        # dates inside range
        r1 = list_due("2026-06-10", db_path=self.db_path)
        r2 = list_due("2026-06-11", db_path=self.db_path)
        r3 = list_due("2026-06-12", db_path=self.db_path)
        self.assertTrue(any(o["task_id"] == tid for o in r1["occurrences"]))
        self.assertTrue(any(o["task_id"] == tid for o in r2["occurrences"]))
        self.assertTrue(any(o["task_id"] == tid for o in r3["occurrences"]))

        # uncompleted interval after end_due_date appears as overdue with original end_due_date
        r4 = list_due("2026-06-13", db_path=self.db_path)
        overdue = [o for o in r4["occurrences"] if o["task_id"] == tid]
        self.assertEqual(len(overdue), 1)
        self.assertEqual(overdue[0]["due_date"], "2026-06-12")

    def test_overdue_interval_completion_and_personal_visibility(self):
        from ha.horacio_tailored_components.todo_system_backend.todo_system.tasks_utils import (
            complete_occurrence,
        )

        with sqlite3.connect(self.db_path) as conn:
            conn.executemany(
                "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
                [("ha-alex", "Alex"), ("ha-sam", "Sam")],
            )

        alex_interval = create_task(
            {
                "title": "Alex Interval",
                "assignment_scope": "individual",
                "assignee_username": "Alex",
                "start_due_date": "2026-06-10",
                "end_due_date": "2026-06-12",
            },
            db_path=self.db_path,
        )["created_id"]
        shared_interval = create_task(
            {
                "title": "Shared Interval",
                "assignment_scope": "shared",
                "start_due_date": "2026-06-10",
                "end_due_date": "2026-06-12",
            },
            db_path=self.db_path,
        )["created_id"]

        # Personal visibility of overdue intervals
        sam_due = list_due("2026-06-15", db_path=self.db_path, caller_ha_user_id="ha-sam")
        self.assertEqual([o["task_id"] for o in sam_due["occurrences"]], [shared_interval])

        # Completing an interval inside its window prevents it from appearing as overdue
        complete_occurrence(
            shared_interval,
            "2026-06-11",
            db_path=self.db_path,
            caller_ha_user_id="ha-sam",
        )
        sam_after = list_due("2026-06-15", db_path=self.db_path, caller_ha_user_id="ha-sam")
        self.assertEqual(sam_after["occurrences"], [])

        # Completing an overdue interval preserves original end_due_date and closes window
        comp = complete_occurrence(
            alex_interval,
            "2026-06-15",
            db_path=self.db_path,
            caller_ha_user_id="ha-alex",
        )
        self.assertFalse(comp["already_completed"])
        self.assertEqual(comp["completed"]["due_date"], "2026-06-12")

        # Repeated completion returns already_completed=True
        repeat = complete_occurrence(
            alex_interval,
            "2026-06-12",
            db_path=self.db_path,
            caller_ha_user_id="ha-alex",
        )
        self.assertTrue(repeat["already_completed"])
        self.assertEqual(repeat["completed"]["due_date"], "2026-06-12")

        alex_after = list_due("2026-06-16", db_path=self.db_path, caller_ha_user_id="ha-alex")
        self.assertEqual(alex_after["occurrences"], [])

    def test_invalid_interval_rejected(self):
        task = {
            "title": "Bad Interval",
            "start_due_date": "2026-06-20",
            "end_due_date": "2026-06-10",
        }
        with self.assertRaises(ValueError):
            create_task(task, db_path=self.db_path)


if __name__ == "__main__":
    unittest.main()
