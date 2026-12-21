import os
import sqlite3
import tempfile
import unittest

from ha.pyscripts.todo_db import run_migrations
from ha.pyscripts.todo_services import create_task, create_user, list_due
from ha.pyscripts.assistant_actions import create_assistant_task


class TestAssistantActionMigration(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)

    def tearDown(self):
        try:
            os.remove(self.db_path)
        except Exception:
            pass

    def test_migration_2_maps_existing_assignments(self):
        conn = sqlite3.connect(self.db_path)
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
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
            INSERT INTO meta(key, value) VALUES ('schema_version', '1');
            INSERT INTO tasks(title, assignee_ha_user_id) VALUES ('Individual', 'ha-alex');
            INSERT INTO tasks(title, assignee_ha_user_id) VALUES ('Unassigned', NULL);
            """
        )
        conn.commit()
        conn.close()

        self.assertGreaterEqual(run_migrations(self.db_path), 2)
        conn = sqlite3.connect(self.db_path)
        rows = conn.execute(
            "SELECT title, assignment_scope FROM tasks ORDER BY id"
        ).fetchall()
        conn.close()
        self.assertEqual(
            rows,
            [("Individual", "individual"), ("Unassigned", "unassigned")],
        )

    def test_assignment_scope_persists_in_services(self):
        run_migrations(self.db_path)
        create_user("ha-alex", "alex", db_path=self.db_path)

        individual = create_task(
            {
                "title": "Individual",
                "assignment_scope": "individual",
                "assignee_ha_user_id": "ha-alex",
            },
            db_path=self.db_path,
        )
        shared = create_task(
            {"title": "Shared", "assignment_scope": "shared"},
            db_path=self.db_path,
        )

        conn = sqlite3.connect(self.db_path)
        scopes = dict(
            conn.execute(
                "SELECT title, assignment_scope FROM tasks "
                "WHERE id IN (?, ?)",
                (individual["created_id"], shared["created_id"]),
            ).fetchall()
        )
        conn.close()
        self.assertEqual(scopes["Individual"], "individual")
        self.assertEqual(scopes["Shared"], "shared")

    def test_list_due_includes_assignment_scope(self):
        run_migrations(self.db_path)
        task = create_task(
            {
                "title": "Due today",
                "assignment_scope": "unassigned",
                "due_date": "2026-12-21",
            },
            db_path=self.db_path,
        )
        due = list_due("2026-12-21", db_path=self.db_path)
        occurrence = due["occurrences"][0]
        self.assertEqual(occurrence["task_id"], task["created_id"])
        self.assertEqual(occurrence["task"]["assignment_scope"], "unassigned")

    def test_create_assistant_tasks_persists_all_assignment_scopes_once(self):
        run_migrations(self.db_path)
        create_user("ha-alex", "alex", db_path=self.db_path)
        create_user("ha-sam", "sam", db_path=self.db_path)
        requests = [
            {
                "title": "Individual task",
                "assignment_scope": "individual",
                "assignee_username": "alex",
                "due_date": "2026-12-22",
            },
            {"title": "Shared task", "assignment_scope": "shared"},
            {"title": "Unassigned task"},
            {
                "title": "Recurring task",
                "assignment_scope": "unassigned",
                "start_due_date": "2026-12-22",
                "recurrence_rule": {
                    "interval_days": 7,
                    "mode": "after_completion",
                },
            },
            {
                "title": "Window task",
                "assignment_scope": "shared",
                "start_due_date": "2026-12-22",
                "end_due_date": "2026-12-24",
            },
        ]
        results = [
            create_assistant_task(request, self.db_path)
            for request in requests
        ]

        self.assertTrue(all(result["status"] == "ok" for result in results))
        task_ids = [result["data"]["task_id"] for result in results]
        self.assertEqual(len(task_ids), len(set(task_ids)))
        conn = sqlite3.connect(self.db_path)
        rows = conn.execute(
            "SELECT id, assignment_scope, assignee_ha_user_id, due_date FROM tasks "
            "ORDER BY id"
        ).fetchall()
        total = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        conn.close()
        self.assertEqual(total, 5)
        self.assertEqual(
            rows,
            [
                (task_ids[0], "individual", "ha-alex", "2026-12-22"),
                (task_ids[1], "shared", None, None),
                (task_ids[2], "unassigned", None, None),
                (task_ids[3], "unassigned", None, None),
                (task_ids[4], "shared", None, None),
            ],
        )
        individual = results[0]["data"]
        self.assertEqual(individual["assignee_usernames"], ["alex"])
        self.assertEqual(individual["due_date"], "2026-12-22")
        self.assertEqual(results[1]["data"]["assignee_usernames"], ["alex", "sam"])
        self.assertNotIn("ha_user_id", repr(results))
        self.assertEqual(
            results[3]["data"]["recurrence_rule"],
            {"interval_days": 7, "mode": "after_completion"},
        )
        self.assertEqual(results[4]["data"]["start_due_date"], "2026-12-22")
        self.assertEqual(results[4]["data"]["end_due_date"], "2026-12-24")


if __name__ == "__main__":
    unittest.main()
