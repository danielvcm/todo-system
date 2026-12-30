import os
import json
import sqlite3
import tempfile
import unittest
from ha.horacio_tailored_components.todo_system_backend.todo_system.todo_db import run_migrations
from ha.horacio_tailored_components.todo_system_backend.todo_system.tasks_utils import (
    create_task,
    delete_task,
    get_task_history,
    list_due,
    update_task,
)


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

    def test_create_rejects_recurrence_until_before_start_date(self):
        with self.assertRaisesRegex(ValueError, "on or after start_due_date"):
            create_task(
                {
                    "title": "Invalid recurrence cutoff",
                    "start_due_date": "2026-06-30",
                    "recurrence_rule": {
                        "interval_days": 7,
                        "until": "2026-06-29",
                    },
                },
                db_path=self.db_path,
            )
        with sqlite3.connect(self.db_path) as conn:
            count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        self.assertEqual(count, 0)

    def test_create_rejects_non_calendar_date_values(self):
        with self.assertRaises(ValueError):
            create_task(
                {"title": "Invalid date", "due_date": "2026-02-30"},
                db_path=self.db_path,
            )

    def test_create_and_update_require_current_individual_assignees(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
                ("ha-member-1", "member-one"),
            )

        with self.assertRaisesRegex(ValueError, "current household member"):
            create_task(
                {
                    "title": "Unknown assignee",
                    "assignment_scope": "individual",
                    "assignee_ha_user_id": "unknown",
                },
                db_path=self.db_path,
            )
        task_id = create_task(
            {
                "title": "Assigned task",
                "assignment_scope": "individual",
                "assignee_ha_user_id": "ha-member-1",
            },
            db_path=self.db_path,
        )["created_id"]

        with self.assertRaisesRegex(ValueError, "current household member"):
            update_task(
                task_id,
                {"assignee_ha_user_id": "unknown"},
                db_path=self.db_path,
            )
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT assignment_scope, assignee_ha_user_id FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        self.assertEqual(row, ("individual", "ha-member-1"))

    def test_changing_assignment_scope_clears_the_individual_assignee(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
                ("ha-member-1", "member-one"),
            )
        task_id = create_task(
            {
                "title": "Shared transition",
                "assignment_scope": "individual",
                "assignee_ha_user_id": "ha-member-1",
            },
            db_path=self.db_path,
        )["created_id"]

        update_task(
            task_id,
            {"assignment_scope": "shared"},
            db_path=self.db_path,
        )
        with sqlite3.connect(self.db_path) as conn:
            assignment = conn.execute(
                "SELECT assignment_scope, assignee_ha_user_id "
                "FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        self.assertEqual(assignment, ("shared", None))

    def test_invalid_assignment_and_schedule_updates_are_atomic(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
                ("ha-member-1", "member-one"),
            )
        task_id = create_task(
            {
                "title": "Atomic update",
                "assignment_scope": "individual",
                "assignee_ha_user_id": "ha-member-1",
                "due_date": "2026-06-27",
            },
            db_path=self.db_path,
        )["created_id"]

        with self.assertRaisesRegex(ValueError, "only individual tasks"):
            update_task(
                task_id,
                {
                    "title": "Must remain unchanged",
                    "assignment_scope": "shared",
                    "assignee_ha_user_id": "ha-member-1",
                },
                db_path=self.db_path,
            )
        with self.assertRaisesRegex(ValueError, "cannot be combined"):
            update_task(
                task_id,
                {
                    "title": "Must remain unchanged",
                    "start_due_date": "2026-06-28",
                },
                db_path=self.db_path,
            )

        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT title, assignment_scope, assignee_ha_user_id, due_date "
                "FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        self.assertEqual(
            row,
            ("Atomic update", "individual", "ha-member-1", "2026-06-27"),
        )

    def test_storage_operations_report_invalid_dates_and_missing_tasks(self):
        with self.assertRaisesRegex(ValueError, "valid ISO date"):
            list_due("not-a-date", db_path=self.db_path)
        with self.assertRaisesRegex(ValueError, "task does not exist"):
            get_task_history(999, db_path=self.db_path)
        with self.assertRaisesRegex(ValueError, "task does not exist"):
            delete_task(999, db_path=self.db_path)

    def test_migration_preserves_rows_and_backfills_assignment_scope(self):
        fd, legacy_db_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)

        def cleanup_legacy_db():
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.remove(legacy_db_path + suffix)
                except FileNotFoundError:
                    pass

        self.addCleanup(cleanup_legacy_db)
        with sqlite3.connect(legacy_db_path) as conn:
            conn.executescript(
                """
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ha_user_id TEXT UNIQUE NOT NULL,
                    username TEXT,
                    data TEXT
                );
                CREATE TABLE tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT,
                    assignee_ha_user_id TEXT,
                    due_date TEXT,
                    start_due_date TEXT,
                    end_due_date TEXT,
                    recurrence_rule TEXT,
                    meta TEXT
                );
                CREATE TABLE occurrences (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id INTEGER NOT NULL,
                    due_date TEXT NOT NULL,
                    completed_at TEXT,
                    data TEXT,
                    UNIQUE(task_id, due_date),
                    FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
                );
                CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
                INSERT INTO meta(key, value) VALUES ('schema_version', '1');
                INSERT INTO users(id, ha_user_id, username)
                    VALUES (1, 'ha-member-1', 'member-one');
                INSERT INTO tasks(
                    id, title, assignee_ha_user_id, due_date, recurrence_rule
                ) VALUES
                    (11, 'Assigned', 'ha-member-1', '2026-12-29', '{"interval_days": 7}'),
                    (12, 'Backlog', NULL, NULL, NULL);
                INSERT INTO occurrences(id, task_id, due_date, completed_at, data)
                    VALUES (21, 11, '2026-12-22', '2026-12-22T12:00:00+00:00', '{"note":"done"}');
                """
            )

        self.assertEqual(run_migrations(legacy_db_path), 3)

        with sqlite3.connect(legacy_db_path) as conn:
            self.assertEqual(
                conn.execute(
                    "SELECT id, title, assignee_ha_user_id, assignment_scope "
                    "FROM tasks ORDER BY id"
                ).fetchall(),
                [
                    (11, "Assigned", "ha-member-1", "individual"),
                    (12, "Backlog", None, "unassigned"),
                ],
            )
            self.assertEqual(
                conn.execute(
                    "SELECT id, task_id, due_date, completed_at, "
                    "completed_by_ha_user_id, data FROM occurrences"
                ).fetchall(),
                [
                    (
                        21,
                        11,
                        "2026-12-22",
                        "2026-12-22T12:00:00+00:00",
                        None,
                        '{"note":"done"}',
                    )
                ],
            )


if __name__ == "__main__":
    unittest.main()
