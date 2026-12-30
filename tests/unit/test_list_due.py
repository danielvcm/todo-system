import os
import sqlite3
import tempfile
import unittest
from ha.horacio_tailored_components.todo_system_backend.todo_system.todo_db import run_migrations
from ha.horacio_tailored_components.todo_system_backend.todo_system.tasks_utils import list_due


class TestListDue(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        run_migrations(self.db_path)

    def tearDown(self):
        try:
            os.remove(self.db_path)
        except Exception:
            pass

    def test_due_date_and_persisted_occurrence(self):
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        # create a task with explicit due_date
        cur.execute(
            "INSERT INTO tasks(title, description, due_date) VALUES(?,?,?)",
            ("Buy milk", "Buy milk description", "2026-06-14"),
        )
        task_id = cur.lastrowid
        # create a persisted occurrence for another task
        cur.execute(
            "INSERT INTO tasks(title) VALUES(?)", ("Persisted task",)
        )
        t2 = cur.lastrowid
        cur.execute(
            "INSERT INTO occurrences(task_id, due_date) VALUES(?,?)", (t2, "2026-06-14")
        )
        conn.commit()
        conn.close()

        res = list_due("2026-06-14", db_path=self.db_path)
        occs = res.get("occurrences", [])
        # Expect two occurrences: the explicit due_date task and the persisted occurrence
        self.assertEqual(len(occs), 2)
        ids = sorted([o["task_id"] for o in occs])
        self.assertEqual(ids, [task_id, t2])

    def test_recurrence_interval(self):
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        # create recurring task starting 2026-06-12 every 2 days
        rule = '{"interval_days": 2}'
        cur.execute(
            "INSERT INTO tasks(title, start_due_date, recurrence_rule) VALUES(?,?,?)",
            ("Water plants", "2026-06-12", rule),
        )
        task_id = cur.lastrowid
        conn.commit()
        conn.close()

        # 2026-06-14 is 2 days after 2026-06-12 -> should be included
        res = list_due("2026-06-14", db_path=self.db_path)
        occs = res.get("occurrences", [])
        self.assertEqual(len(occs), 1)
        self.assertEqual(occs[0]["task_id"], task_id)

    def test_overdue_one_time_task_visibility_and_completion(self):
        from ha.horacio_tailored_components.todo_system_backend.todo_system.tasks_utils import (
            complete_occurrence,
            create_task,
        )

        with sqlite3.connect(self.db_path) as conn:
            conn.executemany(
                "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
                [("ha-alex", "Alex"), ("ha-sam", "Sam")],
            )

        alex_task = create_task(
            {
                "title": "Overdue Alex chore",
                "assignment_scope": "individual",
                "assignee_username": "Alex",
                "due_date": "2026-06-10",
            },
            db_path=self.db_path,
        )["created_id"]
        shared_task = create_task(
            {
                "title": "Overdue shared chore",
                "assignment_scope": "shared",
                "due_date": "2026-06-11",
            },
            db_path=self.db_path,
        )["created_id"]
        unassigned_task = create_task(
            {
                "title": "Overdue unassigned chore",
                "assignment_scope": "unassigned",
                "due_date": "2026-06-11",
            },
            db_path=self.db_path,
        )["created_id"]

        alex_due = list_due("2026-06-14", db_path=self.db_path, caller_ha_user_id="ha-alex")
        alex_items = {item["task_id"]: item for item in alex_due["occurrences"]}
        self.assertEqual(set(alex_items.keys()), {alex_task, shared_task})
        self.assertEqual(alex_items[alex_task]["due_date"], "2026-06-10")
        self.assertEqual(alex_items[shared_task]["due_date"], "2026-06-11")
        self.assertNotIn(unassigned_task, alex_items)

        sam_due = list_due("2026-06-14", db_path=self.db_path, caller_ha_user_id="ha-sam")
        sam_items = {item["task_id"]: item for item in sam_due["occurrences"]}
        self.assertEqual(set(sam_items.keys()), {shared_task})

        # Complete overdue one-time task; original due_date is preserved and task disappears
        completed = complete_occurrence(
            alex_task,
            "2026-06-14",
            db_path=self.db_path,
            caller_ha_user_id="ha-alex",
        )
        self.assertFalse(completed["already_completed"])
        self.assertEqual(completed["completed"]["due_date"], "2026-06-10")

        alex_after = list_due("2026-06-14", db_path=self.db_path, caller_ha_user_id="ha-alex")
        self.assertEqual([item["task_id"] for item in alex_after["occurrences"]], [shared_task])


if __name__ == "__main__":
    unittest.main()
