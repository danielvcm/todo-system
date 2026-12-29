import os
import json
import sqlite3
import tempfile
import unittest
from ha.horacio_tailored_components.todo_system_backend.todo_system.todo_db import run_migrations
from ha.horacio_tailored_components.todo_system_backend.todo_system.tasks_utils import create_task, update_task, delete_task


class TestTasksCRUD(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        run_migrations(self.db_path)

    def tearDown(self):
        try:
            os.remove(self.db_path)
        except Exception:
            pass

    def test_create_task_valid(self):
        task = {"title": "Test Create", "due_date": "2026-06-15"}
        res = create_task(task, db_path=self.db_path)
        self.assertIn("created_id", res)
        tid = res["created_id"]
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("SELECT title, due_date FROM tasks WHERE id = ?", (tid,))
        row = cur.fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row[0], "Test Create")
        self.assertEqual(row[1], "2026-06-15")
        conn.close()

    def test_update_and_delete_task(self):
        # create
        task = {"title": "To Update"}
        res = create_task(task, db_path=self.db_path)
        tid = res["created_id"]
        # update
        upd = update_task(tid, {"title": "Updated Title"}, db_path=self.db_path)
        self.assertEqual(upd["updated_id"], tid)
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("SELECT title FROM tasks WHERE id = ?", (tid,))
        row = cur.fetchone()
        self.assertEqual(row[0], "Updated Title")
        # delete
        d = delete_task(tid, db_path=self.db_path)
        self.assertEqual(d["deleted_id"], tid)
        cur.execute("SELECT id FROM tasks WHERE id = ?", (tid,))
        self.assertIsNone(cur.fetchone())
        conn.close()

    def test_create_task_serializes_valid_recurrence_object(self):
        task = {
            "title": "Weekly cleaning",
            "start_due_date": "2026-06-27",
            "recurrence_rule": {
                "freq": "weekly",
                "interval": 1,
                "byweekday": [6],
            },
        }

        result = create_task(task, db_path=self.db_path)

        self.assertEqual(result["task"]["recurrence_rule"]["freq"], "weekly")
        with sqlite3.connect(self.db_path) as conn:
            stored_rule = conn.execute(
                "SELECT recurrence_rule FROM tasks WHERE id = ?",
                (result["created_id"],),
            ).fetchone()[0]
        self.assertEqual(
            json.loads(stored_rule),
            {
                "freq": "weekly",
                "interval": 1,
                "byweekday": [6],
                "mode": "fixed_interval",
            },
        )

    def test_create_and_update_reject_conflicting_schedules(self):
        with self.assertRaises(ValueError):
            create_task(
                {
                    "title": "Invalid schedule",
                    "due_date": "2026-06-27",
                    "start_due_date": "2026-06-27",
                    "end_due_date": "2026-06-28",
                },
                db_path=self.db_path,
            )

        task_id = create_task(
            {"title": "One-time task", "due_date": "2026-06-27"},
            db_path=self.db_path,
        )["created_id"]
        with self.assertRaises(ValueError):
            update_task(task_id, {"start_due_date": "2026-06-28"}, db_path=self.db_path)
        with sqlite3.connect(self.db_path) as conn:
            due_date, start_date = conn.execute(
                "SELECT due_date, start_due_date FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        self.assertEqual((due_date, start_date), ("2026-06-27", None))

    def test_create_rejects_non_calendar_date_values(self):
        with self.assertRaises(ValueError):
            create_task(
                {"title": "Invalid date", "due_date": "2026-02-30"},
                db_path=self.db_path,
            )


if __name__ == "__main__":
    unittest.main()
