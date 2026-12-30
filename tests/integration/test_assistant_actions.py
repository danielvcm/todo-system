import builtins
import importlib
import importlib.util
import json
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
CANONICAL_BACKEND_PATH = ROOT / "ha" / "horacio_tailored_components" / "todo_system_backend"
CANONICAL_ENTRYPOINT_PATH = ROOT / "ha" / "pyscript" / "todo_services.py"

if str(CANONICAL_BACKEND_PATH) not in sys.path:
    sys.path.insert(0, str(CANONICAL_BACKEND_PATH))

from todo_system.todo_db import run_migrations, run_migrations as run_backend_migrations
from todo_system import tasks_utils as shared_tasks
from todo_system.tasks_utils import create_task, list_due
from todo_system.users_utils import create_user


def _identity_service(function=None, **_kwargs):
    if function is None:
        return lambda decorated: decorated
    return function


def _canonical_module_for_db(db_path: str):
    config = importlib.import_module("todo_system.config")
    spec = importlib.util.spec_from_file_location(
        f"todo_services_legacy_compat_{id(db_path)}",
        CANONICAL_ENTRYPOINT_PATH,
    )
    module = importlib.util.module_from_spec(spec)
    with (
        patch.object(builtins, "service", _identity_service, create=True),
        patch.object(config, "DB_PATH", Path(db_path)),
    ):
        spec.loader.exec_module(module)
    module.DB_PATH = Path(db_path)
    return module


def _first_member_context(db_path: str):
    run_backend_migrations(db_path)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT ha_user_id FROM users ORDER BY id LIMIT 1"
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
                ("ha-test-caller", "test-caller"),
            )
            conn.commit()
            user_id = "ha-test-caller"
        else:
            user_id = row[0]
    return SimpleNamespace(user_id=user_id)


def create_assistant_task(payload: dict, db_path: str):
    module = _canonical_module_for_db(db_path)
    return module.todo_create_task(**payload, context=_first_member_context(db_path))


def get_due_assistant_tasks(date_value: str | None = None, db_path: str | None = None):
    module = _canonical_module_for_db(db_path)
    return module.todo_get_due_tasks(date_value, context=_first_member_context(db_path))


def complete_assistant_task(
    task_id: int,
    due_date: str | None = None,
    db_path: str | None = None,
):
    module = _canonical_module_for_db(db_path)
    return module.todo_complete_task(
        task_id, due_date, context=_first_member_context(db_path)
    )


def update_assistant_task(payload: dict, db_path: str | None = None):
    module = _canonical_module_for_db(db_path)
    return module.todo_update_task(
        **payload, context=_first_member_context(db_path)
    )


def delete_assistant_task(
    task_id: int, confirmed: bool = False, db_path: str | None = None
):
    module = _canonical_module_for_db(db_path)
    return module.todo_delete_task(
        task_id, confirmed=confirmed, context=_first_member_context(db_path)
    )


def search_assistant_tasks(payload: dict, db_path: str | None = None):
    module = _canonical_module_for_db(db_path)
    return module.todo_search_tasks(
        **payload,
        context=_first_member_context(db_path),
    )


def get_task_history_assistant(
    task_id: int,
    limit: int = 50,
    offset: int = 0,
    db_path: str | None = None,
):
    module = _canonical_module_for_db(db_path)
    return module.todo_get_task_history(
        task_id, limit=limit, offset=offset, context=_first_member_context(db_path)
    )


class TestAssistantActionMigration(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)

    def tearDown(self):
        for suffix in ("", "-wal", "-shm"):
            try:
                os.remove(self.db_path + suffix)
            except FileNotFoundError:
                pass

    def test_migration_preserves_assignments_and_adds_completion_actor(self):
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
            INSERT INTO tasks(title, assignee_ha_user_id) VALUES ('Individual', 'ha-alex');
            INSERT INTO tasks(title, assignee_ha_user_id) VALUES ('Unassigned', NULL);
            INSERT INTO occurrences(task_id, due_date, completed_at)
                VALUES (1, '2026-12-28', '2026-12-28T12:00:00+00:00');
            """
        )
        conn.commit()
        conn.close()

        self.assertEqual(run_backend_migrations(self.db_path), 3)
        conn = sqlite3.connect(self.db_path)
        rows = conn.execute(
            "SELECT title, assignment_scope FROM tasks ORDER BY id"
        ).fetchall()
        occurrence = conn.execute(
            "SELECT task_id, due_date, completed_at, completed_by_ha_user_id "
            "FROM occurrences"
        ).fetchone()
        conn.close()
        self.assertEqual(
            rows,
            [("Individual", "individual"), ("Unassigned", "unassigned")],
        )
        self.assertEqual(
            occurrence,
            (1, "2026-12-28", "2026-12-28T12:00:00+00:00", None),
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

    def test_panel_and_assistant_actions_use_the_shared_task_backend(self):
        run_migrations(self.db_path)
        create_user("ha-alex", "alex", db_path=self.db_path)

        with patch.object(
            shared_tasks,
            "create_task",
            wraps=shared_tasks.create_task,
        ) as shared_create:
            assistant_result = create_assistant_task(
                {
                    "title": "Assistant-created",
                    "assignment_scope": "individual",
                    "assignee_username": "alex",
                    "due_date": "2026-12-29",
                },
                self.db_path,
            )

        self.assertEqual(assistant_result["status"], "ok")
        shared_create.assert_called_once()
        assistant_task_id = assistant_result["data"]["task_id"]
        panel_due = shared_tasks.list_due("2026-12-29", db_path=self.db_path)
        assistant_task = next(
            item for item in panel_due["occurrences"]
            if item["task_id"] == assistant_task_id
        )
        self.assertEqual(
            assistant_task["task"]["assignment_scope"],
            "individual",
        )

        panel_task = shared_tasks.create_task(
            {
                "title": "Panel-created",
                "assignment_scope": "shared",
                "due_date": "2026-12-30",
            },
            db_path=self.db_path,
        )
        assistant_due = get_due_assistant_tasks(
            "2026-12-30",
            db_path=self.db_path,
        )
        self.assertEqual(assistant_due["status"], "ok")
        self.assertIn(
            panel_task["created_id"],
            {
                item["task_id"]
                for item in assistant_due["data"]["occurrences"]
            },
        )

    def test_cross_interface_operation_cases_preserve_state_and_private_ids(self):
        run_migrations(self.db_path)
        create_user("ha-alex", "alex", db_path=self.db_path)
        create_user("ha-sam", "sam", db_path=self.db_path)

        with self.subTest(case_id="AS-01/SCH-01"):
            created = create_assistant_task(
                {
                    "title": "Cross-interface parity",
                    "assignment_scope": "individual",
                    "assignee_username": "alex",
                    "due_date": "2026-12-29",
                },
                self.db_path,
            )
            self.assertEqual(created["status"], "ok", created)
            task_id = created["data"]["task_id"]
            self.assertNotIn("ha-alex", repr(created))
            panel_due = shared_tasks.list_due(
                "2026-12-29",
                db_path=self.db_path,
                caller_ha_user_id="ha-alex",
            )
            self.assertEqual(
                [item["task_id"] for item in panel_due["occurrences"]],
                [task_id],
            )

        with self.subTest(case_id="UPD-01/SRCH-01/PRIV-01"):
            panel_update = shared_tasks.update_task(
                task_id,
                {"description": "changed through panel"},
                db_path=self.db_path,
            )
            self.assertEqual(panel_update["updated_id"], task_id)
            assistant_search = search_assistant_tasks(
                {"query": "Cross-interface parity"},
                self.db_path,
            )
            self.assertEqual(assistant_search["status"], "ok")
            self.assertEqual(
                assistant_search["data"]["tasks"][0]["description"],
                "changed through panel",
            )
            self.assertNotIn("ha-alex", repr(assistant_search))

        with self.subTest(case_id="UPD-04"):
            rejected_update = update_assistant_task(
                {
                    "task_id": task_id,
                    "title": "Must remain unchanged",
                    "start_due_date": "2026-12-30",
                    "end_due_date": "2026-12-28",
                },
                self.db_path,
            )
            self.assertEqual(rejected_update["status"], "error")
            with sqlite3.connect(self.db_path) as conn:
                title = conn.execute(
                    "SELECT title FROM tasks WHERE id = ?",
                    (task_id,),
                ).fetchone()[0]
            self.assertEqual(title, "Cross-interface parity")

        with self.subTest(case_id="CMP-01/HIST-01"):
            completed = complete_assistant_task(
                task_id,
                "2026-12-29",
                self.db_path,
            )
            self.assertEqual(completed["status"], "ok", completed)
            panel_history = shared_tasks.get_task_history(
                task_id,
                db_path=self.db_path,
            )
            self.assertEqual(panel_history["total"], 1)

        with self.subTest(case_id="DEL-01"):
            deleted = delete_assistant_task(task_id, True, self.db_path)
            self.assertEqual(deleted["status"], "ok", deleted)
            with sqlite3.connect(self.db_path) as conn:
                remaining = conn.execute(
                    "SELECT COUNT(*) FROM tasks WHERE id = ?",
                    (task_id,),
                ).fetchone()[0]
            self.assertEqual(remaining, 0)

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

    def test_shared_backend_closes_due_window_and_preserves_completion_actor(self):
        run_migrations(self.db_path)
        task = shared_tasks.create_task(
            {
                "title": "Window task",
                "assignment_scope": "shared",
                "start_due_date": "2026-12-21",
                "end_due_date": "2026-12-23",
            },
            db_path=self.db_path,
        )

        first = shared_tasks.complete_occurrence(
            task["created_id"],
            "2026-12-21",
            db_path=self.db_path,
            caller_ha_user_id="ha-alex",
        )
        repeated = shared_tasks.complete_occurrence(
            task["created_id"],
            "2026-12-21",
            db_path=self.db_path,
            caller_ha_user_id="ha-sam",
        )
        later_due = shared_tasks.list_due(
            "2026-12-22",
            db_path=self.db_path,
        )

        conn = sqlite3.connect(self.db_path)
        completion = conn.execute(
            "SELECT completed_at, completed_by_ha_user_id "
            "FROM occurrences WHERE task_id = ? AND due_date = ?",
            (task["created_id"], "2026-12-21"),
        ).fetchone()
        conn.close()
        self.assertEqual(
            first["completed"]["completed_at"],
            repeated["completed"]["completed_at"],
        )
        self.assertEqual(completion[0], first["completed"]["completed_at"])
        self.assertEqual(completion[1], "ha-alex")
        self.assertEqual(later_due["occurrences"], [])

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
                "recurrence_interval_days": 7,
                "recurrence_mode": "after_completion",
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

    def test_backend_resolves_readable_assignment_and_rejects_unknown_member_atomically(self):
        run_migrations(self.db_path)
        create_user("ha-alex", "alex", db_path=self.db_path)
        create_user("ha-sam", "sam", db_path=self.db_path)

        individual = shared_tasks.create_task(
            {
                "title": "Readable assignment",
                "assignment_scope": "individual",
                "assignee_username": "sam",
                "due_date": "2026-12-22",
            },
            db_path=self.db_path,
        )
        shared = shared_tasks.create_task(
            {"title": "Household assignment", "assignment_scope": "shared"},
            db_path=self.db_path,
        )
        unassigned = shared_tasks.create_task(
            {"title": "No assignment", "assignment_scope": "unassigned"},
            db_path=self.db_path,
        )

        with sqlite3.connect(self.db_path) as conn:
            assignments = conn.execute(
                "SELECT assignment_scope, assignee_ha_user_id FROM tasks "
                "WHERE id IN (?, ?, ?) ORDER BY id",
                (
                    individual["created_id"],
                    shared["created_id"],
                    unassigned["created_id"],
                ),
            ).fetchall()
            before_invalid = conn.execute(
                "SELECT COUNT(*) FROM tasks"
            ).fetchone()[0]

        self.assertEqual(
            assignments,
            [
                ("individual", "ha-sam"),
                ("shared", None),
                ("unassigned", None),
            ],
        )
        self.assertEqual(individual["task"]["assignee_username"], "sam")
        reassigned = shared_tasks.create_task(
            {"title": "Assignment update"},
            db_path=self.db_path,
        )
        updated = shared_tasks.update_task(
            reassigned["created_id"],
            {"assignee_username": "sam"},
            db_path=self.db_path,
        )
        self.assertEqual(updated["assignee_username"], "sam")
        with sqlite3.connect(self.db_path) as conn:
            updated_assignment = conn.execute(
                "SELECT assignment_scope, assignee_ha_user_id FROM tasks "
                "WHERE id = ?",
                (reassigned["created_id"],),
            ).fetchone()
            before_invalid = conn.execute(
                "SELECT COUNT(*) FROM tasks"
            ).fetchone()[0]
        self.assertEqual(updated_assignment, ("individual", "ha-sam"))

        with self.assertRaisesRegex(ValueError, "current household member"):
            shared_tasks.create_task(
                {
                    "title": "Invalid assignment",
                    "assignment_scope": "individual",
                    "assignee_username": "not-a-member",
                },
                db_path=self.db_path,
            )
        with self.assertRaisesRegex(ValueError, "only individual tasks"):
            shared_tasks.create_task(
                {
                    "title": "Conflicting assignment",
                    "assignment_scope": "shared",
                    "assignee_username": "sam",
                },
                db_path=self.db_path,
            )
        with sqlite3.connect(self.db_path) as conn:
            after_invalid = conn.execute(
                "SELECT COUNT(*) FROM tasks"
            ).fetchone()[0]
        self.assertEqual(after_invalid, before_invalid)

        with self.assertRaisesRegex(ValueError, "current household member"):
            shared_tasks.update_task(
                reassigned["created_id"],
                {"title": "Must remain unchanged", "assignee_username": "missing"},
                db_path=self.db_path,
            )
        with sqlite3.connect(self.db_path) as conn:
            unchanged = conn.execute(
                "SELECT title, assignment_scope, assignee_ha_user_id FROM tasks "
                "WHERE id = ?",
                (reassigned["created_id"],),
            ).fetchone()
        self.assertEqual(
            unchanged,
            ("Assignment update", "individual", "ha-sam"),
        )

    def test_completion_without_date_uses_stored_one_time_due_date(self):
        task_due_date = (
            datetime.now().astimezone().date() - timedelta(days=3)
        ).isoformat()
        task = create_assistant_task(
            {
                "title": "One-time task",
                "due_date": task_due_date,
            },
            self.db_path,
        )

        result = complete_assistant_task(
            task["data"]["task_id"],
            due_date=task_due_date,
            db_path=self.db_path,
        )

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["data"]["due_date"], task_due_date)

    def test_due_assistant_action_returns_only_uncompleted_schedule_occurrences(self):
        run_migrations(self.db_path)
        create_user("ha-alex", "alex", db_path=self.db_path)
        create_user("ha-sam", "sam", db_path=self.db_path)

        one_time = create_task(
            {"title": "One-time", "assignment_scope": "individual",
             "assignee_ha_user_id": "ha-alex", "due_date": "2026-12-21"},
            db_path=self.db_path,
        )
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "INSERT INTO occurrences(task_id, due_date, completed_at) VALUES (?, ?, ?)",
            (one_time["created_id"], "2026-12-21", "2026-12-21T15:04:05+00:00"),
        )
        conn.commit()
        conn.close()
        create_task(
            {"title": "Window", "assignment_scope": "shared",
             "start_due_date": "2026-12-20", "end_due_date": "2026-12-22"},
            db_path=self.db_path,
        )
        create_task(
            {"title": "Recurring", "assignment_scope": "shared",
             "start_due_date": "2026-12-07",
             "recurrence_rule": '{"interval_days": 7, "mode": "fixed_interval"}'},
            db_path=self.db_path,
        )

        result = get_due_assistant_tasks("2026-12-21", self.db_path)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["data"]["date"], "2026-12-21")
        titles = [item["title"] for item in result["data"]["occurrences"]]
        self.assertEqual(set(titles), {"Window", "Recurring"})
        for occurrence in result["data"]["occurrences"]:
            self.assertIn("task_id", occurrence)
            self.assertIn("completed", occurrence)
            self.assertFalse(occurrence["completed"])
            self.assertIsNone(occurrence["completed_at"])
            self.assertNotIn("ha_user_id", repr(occurrence))
            self.assertNotIn("assignee_ha_user_id", repr(occurrence))

        empty = get_due_assistant_tasks("2026-12-25", self.db_path)
        self.assertEqual(empty["status"], "ok")
        self.assertEqual(
            [
                (item["task_id"], item["due_date"])
                for item in empty["data"]["occurrences"]
                if item["title"] == "Recurring"
            ],
            [(3, "2026-12-07")],
        )

    def test_complete_assistant_action_persists_idempotently_and_updates_due_state(self):
        run_migrations(self.db_path)
        create_user("ha-alex", "alex", db_path=self.db_path)
        create_user("ha-sam", "sam", db_path=self.db_path)
        task = create_task(
            {
                "title": "Shared completion",
                "assignment_scope": "shared",
                "due_date": "2026-12-21",
            },
            db_path=self.db_path,
        )
        task_id = task["created_id"]

        first = complete_assistant_task(task_id, "2026-12-21", self.db_path)
        second = complete_assistant_task(task_id, "2026-12-21", self.db_path)
        self.assertEqual(first["status"], "ok")
        self.assertEqual(second["status"], "ok")
        self.assertEqual(first["data"]["completed_at"], second["data"]["completed_at"])

        conn = sqlite3.connect(self.db_path)
        rows = conn.execute(
            "SELECT id, completed_at FROM occurrences "
            "WHERE task_id = ? AND due_date = ?",
            (task_id, "2026-12-21"),
        ).fetchall()
        conn.close()
        self.assertEqual(len(rows), 1)
        self.assertIsNotNone(rows[0][1])

        due = get_due_assistant_tasks("2026-12-21", self.db_path)
        self.assertEqual(
            [item for item in due["data"]["occurrences"] if item["task_id"] == task_id],
            [],
        )

    def test_update_assistant_action_persists_partial_and_assignment_transitions(self):
        run_migrations(self.db_path)
        create_user("ha-alex", "alex", db_path=self.db_path)
        create_user("ha-sam", "sam", db_path=self.db_path)
        created = create_assistant_task(
            {
                "title": "Before",
                "description": "unchanged",
                "assignment_scope": "individual",
                "assignee_username": "alex",
                "due_date": "2026-12-21",
            },
            self.db_path,
        )
        task_id = created["data"]["task_id"]

        individual_to_shared = update_assistant_task(
            {"task_id": task_id, "assignment_scope": "shared"},
            self.db_path,
        )
        self.assertEqual(individual_to_shared["status"], "ok")

        partial = update_assistant_task(
            {"task_id": task_id, "title": "After", "description": ""},
            self.db_path,
        )
        self.assertEqual(partial["status"], "ok")

        conn = sqlite3.connect(self.db_path)
        row = conn.execute(
            "SELECT title, description, assignment_scope, assignee_ha_user_id, due_date "
            "FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        conn.close()
        self.assertEqual(
            row,
            ("After", "", "shared", None, "2026-12-21"),
        )
        self.assertEqual(count, 1)

        invalid = update_assistant_task(
            {
                "task_id": task_id,
                "title": "Must not persist",
                "start_due_date": "2026-12-22",
                "end_due_date": "2026-12-20",
            },
            self.db_path,
        )
        self.assertEqual(invalid["status"], "error")

        conn = sqlite3.connect(self.db_path)
        title = conn.execute(
            "SELECT title FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()[0]
        conn.close()
        self.assertEqual(title, "After")

    def test_update_converts_one_time_due_date_to_recurring_schedule(self):
        run_migrations(self.db_path)
        created = create_assistant_task(
            {"title": "One-time task", "due_date": "2026-12-21"},
            self.db_path,
        )
        task_id = created["data"]["task_id"]

        result = update_assistant_task(
            {
                "task_id": task_id,
                "due_date": "",
                "start_due_date": "2026-12-23",
                "recurrence_interval_days": 7,
                "recurrence_mode": "after_completion",
            },
            self.db_path,
        )
        self.assertEqual(result["status"], "ok", result)
        self.assertIsNone(result["data"]["due_date"])
        self.assertEqual(result["data"]["start_due_date"], "2026-12-23")

        conn = sqlite3.connect(self.db_path)
        task = conn.execute(
            "SELECT due_date, start_due_date, recurrence_rule FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        conn.close()
        self.assertEqual(
            task,
            (
                None,
                "2026-12-23",
                '{"interval_days": 7, "mode": "after_completion"}',
            ),
        )

    def test_after_completion_recurrence_continues_one_task_without_next_date(self):
        start_date = datetime.now().astimezone().date() - timedelta(days=4)
        created = create_assistant_task(
            {
                "title": "Recurring task",
                "assignment_scope": "shared",
                "start_due_date": start_date.isoformat(),
                "recurrence_interval_days": 7,
                "recurrence_mode": "after_completion",
            },
            self.db_path,
        )
        self.assertEqual(created["status"], "ok")
        task_id = created["data"]["task_id"]
        self.assertEqual(
            created["data"]["recurrence_rule"],
            {"interval_days": 7, "mode": "after_completion"},
        )

        first_due = get_due_assistant_tasks(start_date.isoformat(), self.db_path)
        self.assertEqual(
            [item["task_id"] for item in first_due["data"]["occurrences"]],
            [task_id],
        )
        completed = complete_assistant_task(
            task_id,
            due_date=start_date.isoformat(),
            db_path=self.db_path,
        )
        self.assertEqual(completed["status"], "ok")
        self.assertEqual(completed["data"]["due_date"], start_date.isoformat())
        self.assertEqual(
            get_due_assistant_tasks(start_date.isoformat(), self.db_path)
            ["data"]["occurrences"],
            [],
        )

        completion_date = datetime.fromisoformat(
            completed["data"]["completed_at"]
        ).astimezone().date()
        next_due_date = (completion_date + timedelta(days=7)).isoformat()
        next_due = get_due_assistant_tasks(next_due_date, self.db_path)
        self.assertEqual(
            [item["task_id"] for item in next_due["data"]["occurrences"]],
            [task_id],
        )
        self.assertEqual(
            next_due["data"]["occurrences"][0]["due_date"],
            next_due_date,
        )
        self.assertEqual(
            next_due["data"]["occurrences"][0]["start_due_date"],
            start_date.isoformat(),
        )

        second_completion = complete_assistant_task(
            task_id, next_due_date, self.db_path
        )
        repeated_completion = complete_assistant_task(
            task_id, next_due_date, self.db_path
        )
        self.assertEqual(second_completion["status"], "ok")
        self.assertEqual(repeated_completion["status"], "ok")
        self.assertEqual(
            second_completion["data"]["completed_at"],
            repeated_completion["data"]["completed_at"],
        )

        conn = sqlite3.connect(self.db_path)
        task_count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        occurrence_count = conn.execute(
            "SELECT COUNT(*) FROM occurrences WHERE task_id = ?",
            (task_id,),
        ).fetchone()[0]
        conn.close()
        self.assertEqual(task_count, 1)
        self.assertEqual(occurrence_count, 2)

    def test_after_completion_future_occurrence_is_not_inferred_as_due(self):
        start_date = datetime.now().astimezone().date() + timedelta(days=2)
        created = create_assistant_task(
            {
                "title": "Future recurring task",
                "start_due_date": start_date.isoformat(),
                "recurrence_interval_days": 7,
                "recurrence_mode": "after_completion",
            },
            self.db_path,
        )

        result = complete_assistant_task(
            created["data"]["task_id"],
            db_path=self.db_path,
        )

        self.assertEqual(result["status"], "error")
        self.assertIn("not applicable", result["error"])

    def test_search_filters_assignments_and_unscheduled_schedules(self):
        run_migrations(self.db_path)
        create_user("ha-alex", "alex", db_path=self.db_path)
        create_user("ha-sam", "sam", db_path=self.db_path)

        alex = create_assistant_task(
            {
                "title": "Alex backlog",
                "assignment_scope": "individual",
                "assignee_username": "alex",
            },
            self.db_path,
        )
        shared = create_assistant_task(
            {"title": "Shared backlog", "assignment_scope": "shared"},
            self.db_path,
        )
        window = create_assistant_task(
            {
                "title": "Window task",
                "assignment_scope": "individual",
                "assignee_username": "sam",
                "start_due_date": "2026-12-22",
                "end_due_date": "2026-12-24",
            },
            self.db_path,
        )
        recurring = create_assistant_task(
            {
                "title": "Recurring task",
                "assignment_scope": "individual",
                "assignee_username": "sam",
                "start_due_date": "2026-12-20",
                "recurrence_interval_days": 7,
            },
            self.db_path,
        )

        unscheduled = search_assistant_tasks(
            {"schedule_status": "unscheduled", "reference_date": "2026-12-21"},
            self.db_path,
        )
        self.assertEqual(unscheduled["status"], "ok")
        ids = [task["task_id"] for task in unscheduled["data"]["tasks"]]
        self.assertEqual(set(ids), {alex["data"]["task_id"], shared["data"]["task_id"]})

        sam = search_assistant_tasks(
            {"assignee_username": "sam"}, self.db_path
        )
        sam_ids = [task["task_id"] for task in sam["data"]["tasks"]]
        self.assertIn(window["data"]["task_id"], sam_ids)
        self.assertIn(recurring["data"]["task_id"], sam_ids)
        self.assertIn(shared["data"]["task_id"], sam_ids)
        self.assertNotIn(alex["data"]["task_id"], sam_ids)

    def test_search_hides_completed_unscheduled_tasks_until_opted_in(self):
        run_migrations(self.db_path)
        task = create_assistant_task(
            {"title": "Completed unscheduled task"},
            self.db_path,
        )
        task_id = task["data"]["task_id"]
        completed = complete_assistant_task(
            task_id,
            "2026-12-21",
            self.db_path,
        )
        self.assertEqual(completed["status"], "ok")

        default_result = search_assistant_tasks(
            {"schedule_status": "unscheduled"},
            self.db_path,
        )
        self.assertEqual(default_result["status"], "ok")
        self.assertEqual(default_result["data"]["tasks"], [])

        included_result = search_assistant_tasks(
            {
                "schedule_status": "unscheduled",
                "include_completed": True,
            },
            self.db_path,
        )
        self.assertEqual(included_result["status"], "ok")
        self.assertEqual(
            included_result["data"]["tasks"],
            [{
                "task_id": task_id,
                "title": "Completed unscheduled task",
                "description": None,
                "assignment_scope": "unassigned",
                "assignee_usernames": [],
                "due_date": None,
                "start_due_date": None,
                "end_due_date": None,
                "recurrence_rule": None,
                "matched_due_date": None,
                "completed_occurrence": {
                    "due_date": "2026-12-21",
                    "completed_at": completed["data"]["completed_at"],
                },
            }],
        )

    def test_delete_removes_task_and_cascade_completion_history(self):
        run_migrations(self.db_path)
        created = create_assistant_task(
            {"title": "Delete with history", "due_date": "2026-12-21"},
            self.db_path,
        )
        task_id = created["data"]["task_id"]
        completed = complete_assistant_task(
            task_id,
            "2026-12-21",
            self.db_path,
        )
        self.assertEqual(completed["status"], "ok")

        retained = delete_assistant_task(task_id, False, self.db_path)
        self.assertEqual(retained["status"], "error")

        conn = sqlite3.connect(self.db_path)
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()[0],
            1,
        )
        conn.close()

        deleted = delete_assistant_task(task_id, True, self.db_path)
        self.assertEqual(deleted["status"], "ok")

        conn = sqlite3.connect(self.db_path)
        self.assertIsNone(
            conn.execute(
                "SELECT id FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        )
        self.assertIsNone(
            conn.execute(
                "SELECT id FROM occurrences WHERE task_id = ?",
                (task_id,),
            ).fetchone()
        )
        conn.close()

    def test_history_pages_are_ordered_bounded_and_task_isolated(self):
        run_migrations(self.db_path)
        first = create_assistant_task(
            {"title": "History target", "due_date": "2026-12-21"},
            self.db_path,
        )
        second = create_assistant_task(
            {"title": "Other task", "due_date": "2026-12-22"},
            self.db_path,
        )
        first_id = first["data"]["task_id"]
        second_id = second["data"]["task_id"]

        conn = sqlite3.connect(self.db_path)
        conn.executemany(
            "INSERT INTO occurrences(task_id, due_date, completed_at) "
            "VALUES (?, ?, ?)",
            [
                (first_id, "2026-12-19", "2026-12-19T10:00:00+00:00"),
                (first_id, "2026-12-20", "2026-12-20T10:00:00+00:00"),
                (first_id, "2026-12-21", "2026-12-21T10:00:00+00:00"),
                (first_id, "2026-12-22", "2026-12-22T10:00:00+00:00"),
                (second_id, "2026-12-22", "2026-12-22T10:00:00+00:00"),
            ],
        )
        conn.commit()
        conn.close()

        page_one = get_task_history_assistant(first_id, 2, 0, self.db_path)
        page_two = get_task_history_assistant(first_id, 2, 2, self.db_path)

        self.assertEqual(page_one["status"], "ok")
        self.assertEqual(page_one["data"]["total"], 4)
        self.assertEqual(page_one["data"]["limit"], 2)
        self.assertEqual(page_one["data"]["offset"], 0)
        self.assertEqual(
            [item["due_date"] for item in page_one["data"]["occurrences"]],
            ["2026-12-22", "2026-12-21"],
        )
        self.assertEqual(
            [item["due_date"] for item in page_two["data"]["occurrences"]],
            ["2026-12-20", "2026-12-19"],
        )
        self.assertTrue(
            all(item["task_id"] == first_id for item in page_one["data"]["occurrences"])
        )


class TestUs1CanonicalCrossInterfaceParity(unittest.TestCase):
    def setUp(self):
        backend_dir = str(CANONICAL_BACKEND_PATH)
        self.added_backend_path = backend_dir not in sys.path
        if self.added_backend_path:
            sys.path.insert(0, backend_dir)

        self.db_paths = {}
        self.modules = {}
        for surface in ("panel", "assistant"):
            fd, db_path = tempfile.mkstemp(suffix=f"-{surface}.sqlite")
            os.close(fd)
            self.db_paths[surface] = db_path
            config = importlib.import_module("todo_system.config")
            module_spec = importlib.util.spec_from_file_location(
                f"todo_services_t003_{id(self)}_{surface}",
                CANONICAL_ENTRYPOINT_PATH,
            )
            module = importlib.util.module_from_spec(module_spec)
            with (
                patch.object(builtins, "service", _identity_service, create=True),
                patch.object(config, "DB_PATH", Path(db_path)),
            ):
                module_spec.loader.exec_module(module)
            module.DB_PATH = Path(db_path)
            module.run_migrations(db_path)
            with module.DatabaseConnection(db_path) as conn:
                conn.executemany(
                    "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
                    [
                        ("ha-member-1", "member-one"),
                        ("ha-member-2", "member-two"),
                    ],
                )
                conn.commit()
            self.modules[surface] = module

        self.caller = SimpleNamespace(user_id="ha-member-1")

    def tearDown(self):
        for db_path in self.db_paths.values():
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.remove(db_path + suffix)
                except FileNotFoundError:
                    pass
        if self.added_backend_path:
            sys.path.remove(str(CANONICAL_BACKEND_PATH))

    def _panel_call(self, action, params):
        module = self.modules["panel"]
        module.DB_PATH = Path(self.db_paths["panel"])
        return module.handle_request(
            action,
            params,
            context=self.caller,
        )

    def _assistant_create(self, title, schedule):
        module = self.modules["assistant"]
        module.DB_PATH = Path(self.db_paths["assistant"])
        return module.todo_create_task(
            title=title,
            assignment_scope="individual",
            assignee_username="member-one",
            **schedule,
            context=self.caller,
        )

    def _panel_task(self, title, schedule):
        return self._panel_call(
            "create_task",
            {
                "task": {
                    "title": title,
                    "assignment_scope": "individual",
                    "assignee_ha_user_id": "ha-member-1",
                    **schedule,
                }
            },
        )

    def _task_row(self, surface, task_id):
        with sqlite3.connect(self.db_paths[surface]) as conn:
            return conn.execute(
                "SELECT title, description, assignment_scope, "
                "assignee_ha_user_id, due_date, start_due_date, end_due_date, "
                "recurrence_rule FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()

    def _assert_invalid_create(self, case_id, panel_schedule, assistant_schedule):
        with self.subTest(case_id=case_id):
            panel_count_before = self._task_count("panel")
            assistant_count_before = self._task_count("assistant")
            with self.assertRaises(RuntimeError):
                self._panel_task(f"invalid-{case_id}", panel_schedule)
            assistant_result = self._assistant_create(
                f"invalid-{case_id}",
                assistant_schedule,
            )
            self.assertEqual(assistant_result["status"], "error")
            self.assertEqual(self._task_count("panel"), panel_count_before)
            self.assertEqual(self._task_count("assistant"), assistant_count_before)

    def _task_count(self, surface):
        with sqlite3.connect(self.db_paths[surface]) as conn:
            return conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]

    def test_schedule_matrix_create_and_cross_read(self):
        valid_cases = (
            (
                "SCH-01",
                {"due_date": "2026-06-30"},
                "2026-06-30",
            ),
            (
                "SCH-02",
                {
                    "start_due_date": "2026-06-29",
                    "end_due_date": "2026-07-01",
                },
                "2026-06-30",
            ),
        )
        for case_id, schedule, query_date in valid_cases:
            with self.subTest(case_id=case_id):
                title = f"valid-{case_id}"
                panel_result = self._panel_task(title, schedule)
                assistant_result = self._assistant_create(title, schedule)
                self.assertEqual(assistant_result["status"], "ok", assistant_result)
                panel_id = panel_result["created_id"]
                assistant_id = assistant_result["data"]["task_id"]
                self.assertEqual(panel_id, assistant_id)
                self.assertEqual(
                    self._task_row("panel", panel_id),
                    self._task_row("assistant", assistant_id),
                )
                self.assertNotIn("ha-member-1", repr(panel_result))
                self.assertNotIn("ha-member-1", repr(assistant_result))

                assistant_module = self.modules["assistant"]
                assistant_module.DB_PATH = Path(self.db_paths["panel"])
                assistant_read = assistant_module.todo_get_due_tasks(
                    query_date,
                    context=self.caller,
                )
                panel_module = self.modules["panel"]
                panel_module.DB_PATH = Path(self.db_paths["assistant"])
                panel_read = panel_module.handle_request(
                    "list_due",
                    {"date": query_date},
                    context=self.caller,
                )
                assistant_items = assistant_read["data"]["occurrences"]
                panel_items = panel_read["occurrences"]
                self.assertEqual(
                    [(item["task_id"], item["title"], item["due_date"]) for item in assistant_items],
                    [(item["task_id"], item["task"]["title"], item["due_date"]) for item in panel_items],
                )
                self.assertTrue(any(item["task_id"] == panel_id for item in assistant_items))
                self.assertTrue(any(item["task_id"] == assistant_id for item in panel_items))
                self.assertNotIn("ha-member-1", repr(assistant_read))
                self.assertNotIn("ha-member-1", repr(panel_read))

    def test_invalid_schedule_matrix_is_rejected_without_writes(self):
        invalid_cases = (
            (
                "SCH-09",
                {"start_due_date": "2026-06-30"},
                {"start_due_date": "2026-06-30"},
            ),
            (
                "SCH-10",
                {
                    "start_due_date": "2026-07-02",
                    "end_due_date": "2026-07-01",
                },
                {
                    "start_due_date": "2026-07-02",
                    "end_due_date": "2026-07-01",
                },
            ),
            (
                "SCH-11",
                {
                    "start_due_date": "2026-06-30",
                    "recurrence_rule": "{",
                },
                {
                    "start_due_date": "2026-06-30",
                    "recurrence_interval_days": 0,
                },
            ),
            (
                "SCH-12",
                {
                    "start_due_date": "2026-06-30",
                    "recurrence_rule": {"freq": "yearly", "interval": 1},
                },
                {
                    "start_due_date": "2026-06-30",
                    "recurrence_interval_days": 7,
                    "recurrence_mode": "unsupported",
                },
            ),
        )
        for case_id, panel_schedule, assistant_schedule in invalid_cases:
            self._assert_invalid_create(case_id, panel_schedule, assistant_schedule)

    def test_completion_and_update_matrix_matches_across_interfaces(self):
        title = "US1 shared operation task"
        schedule = {
            "description": "retained description",
            "due_date": "2026-06-30",
        }
        panel_created = self._panel_task(title, schedule)
        assistant_created = self._assistant_create(title, schedule)
        self.assertEqual(assistant_created["status"], "ok", assistant_created)
        task_id = panel_created["created_id"]
        self.assertEqual(task_id, assistant_created["data"]["task_id"])

        panel_update = self._panel_call(
            "update_task",
            {"task_id": task_id, "fields": {"title": "US1 updated task"}},
        )
        assistant_module = self.modules["assistant"]
        assistant_module.DB_PATH = Path(self.db_paths["assistant"])
        assistant_update = assistant_module.todo_update_task(
            task_id=task_id,
            title="US1 updated task",
            context=self.caller,
        )
        self.assertEqual(assistant_update["status"], "ok", assistant_update)
        self.assertEqual(
            self._task_row("panel", task_id),
            self._task_row("assistant", task_id),
        )
        self.assertEqual(self._task_row("panel", task_id)[1], "retained description")
        self.assertEqual(panel_update["updated_id"], task_id)
        self.assertNotIn("ha-member-1", repr(assistant_update))

        panel_clear = self._panel_call(
            "update_task",
            {"task_id": task_id, "fields": {"due_date": None}},
        )
        assistant_clear = assistant_module.todo_update_task(
            task_id=task_id,
            due_date="",
            context=self.caller,
        )
        self.assertEqual(assistant_clear["status"], "ok", assistant_clear)
        self.assertEqual(
            self._task_row("panel", task_id),
            self._task_row("assistant", task_id),
        )
        self.assertIsNone(self._task_row("panel", task_id)[4])
        self.assertEqual(panel_clear["updated_id"], task_id)

        for surface in ("panel", "assistant"):
            self.assertEqual(
                self._task_row(surface, task_id)[0],
                "US1 updated task",
            )

        panel_completion_task = self._panel_task(
            "completion case",
            {"due_date": "2026-06-30"},
        )
        assistant_completion_task = self._assistant_create(
            "completion case",
            {"due_date": "2026-06-30"},
        )
        completion_id = panel_completion_task["created_id"]
        self.assertEqual(completion_id, assistant_completion_task["data"]["task_id"])

        panel_completion = self._panel_call(
            "complete_occurrence",
            {"task_id": completion_id, "due_date": "2026-06-30"},
        )
        assistant_completion = assistant_module.todo_complete_task(
            completion_id,
            "2026-06-30",
            context=self.caller,
        )
        self.assertEqual(assistant_completion["status"], "ok", assistant_completion)
        self.assertEqual(panel_completion["completed"]["due_date"], "2026-06-30")
        self.assertEqual(assistant_completion["data"]["due_date"], "2026-06-30")
        with sqlite3.connect(self.db_paths["panel"]) as conn:
            panel_record = conn.execute(
                "SELECT due_date, completed_by_ha_user_id, completed_at "
                "FROM occurrences WHERE task_id = ?",
                (completion_id,),
            ).fetchone()
        with sqlite3.connect(self.db_paths["assistant"]) as conn:
            assistant_record = conn.execute(
                "SELECT due_date, completed_by_ha_user_id, completed_at "
                "FROM occurrences WHERE task_id = ?",
                (completion_id,),
            ).fetchone()
        self.assertEqual(panel_record[:2], assistant_record[:2])
        self.assertEqual(panel_record[0], "2026-06-30")
        self.assertEqual(panel_record[1], "ha-member-1")
        self.assertTrue(panel_record[2])
        self.assertTrue(assistant_record[2])
        self.assertNotIn("ha-member-1", repr(panel_completion))
        self.assertNotIn("ha-member-1", repr(assistant_completion))

    def test_invalid_update_schedule_is_atomic_on_both_surfaces(self):
        panel_created = self._panel_task(
            "invalid update",
            {"due_date": "2026-06-30"},
        )
        assistant_created = self._assistant_create(
            "invalid update",
            {"due_date": "2026-06-30"},
        )
        task_id = panel_created["created_id"]
        self.assertEqual(task_id, assistant_created["data"]["task_id"])
        before = {
            surface: self._task_row(surface, task_id)
            for surface in ("panel", "assistant")
        }
        with self.assertRaises(RuntimeError):
            self._panel_call(
                "update_task",
                {
                    "task_id": task_id,
                    "fields": {"start_due_date": "2026-07-01"},
                },
            )
        assistant_module = self.modules["assistant"]
        assistant_module.DB_PATH = Path(self.db_paths["assistant"])
        assistant_result = assistant_module.todo_update_task(
            task_id=task_id,
            start_due_date="2026-07-01",
            context=self.caller,
        )
        self.assertEqual(assistant_result["status"], "error")
        self.assertEqual(
            {surface: self._task_row(surface, task_id) for surface in before},
            before,
        )

    def test_completion_preserves_first_actor_and_history_projects_readable_name(self):
        today = datetime.now().astimezone().date().isoformat()
        panel_task = self._panel_call(
            "create_task",
            {
                "task": {
                    "title": "attributed completion",
                    "assignment_scope": "shared",
                    "due_date": today,
                }
            },
        )
        assistant_task = self.modules["assistant"].todo_create_task(
            title="attributed completion",
            assignment_scope="shared",
            due_date=today,
            context=self.caller,
        )
        task_id = panel_task["created_id"]
        self.assertEqual(task_id, assistant_task["data"]["task_id"])

        first = self._panel_call(
            "complete_occurrence",
            {"task_id": task_id, "due_date": today},
        )
        self.modules["assistant"].DB_PATH = Path(self.db_paths["assistant"])
        assistant_first = self.modules["assistant"].todo_complete_task(
            task_id,
            today,
            context=self.caller,
        )
        repeated = self.modules["assistant"].todo_complete_task(
            task_id,
            today,
            context=SimpleNamespace(user_id="ha-member-2"),
        )
        self.assertFalse(assistant_first["data"]["already_completed"])
        self.assertFalse(first["already_completed"])
        self.assertTrue(repeated["data"]["already_completed"])
        for surface in ("panel", "assistant"):
            with sqlite3.connect(self.db_paths[surface]) as conn:
                record = conn.execute(
                    "SELECT completed_at, completed_by_ha_user_id "
                    "FROM occurrences WHERE task_id = ? AND due_date = ?",
                    (task_id, today),
                ).fetchone()
            self.assertEqual(record[1], "ha-member-1")
            if surface == "panel":
                history = self._panel_call(
                    "get_task_history",
                    {"task_id": task_id},
                )
                occurrences = history["occurrences"]
            else:
                history = self.modules["assistant"].todo_get_task_history(
                    task_id,
                    context=self.caller,
                )
                occurrences = history["data"]["occurrences"]
            self.assertEqual(occurrences[0]["completed_by_username"], "member-one")
            self.assertNotIn("ha-member-1", repr(history))

    def test_fixed_recurrence_skip_matches_across_service_surfaces(self):
        today = datetime.now().astimezone().date()
        start = today - timedelta(days=10)
        schedule = {
            "start_due_date": start.isoformat(),
            "recurrence_rule": {
                "interval_days": 3,
                "mode": "fixed_interval",
            },
        }
        panel_task = shared_tasks.create_task(
            {"title": "Skip parity", "assignment_scope": "shared", **schedule},
            db_path=self.db_paths["panel"],
        )
        assistant_task = shared_tasks.create_task(
            {"title": "Skip parity", "assignment_scope": "shared", **schedule},
            db_path=self.db_paths["assistant"],
        )
        task_id = panel_task["created_id"]
        self.assertEqual(task_id, assistant_task["created_id"])

        panel_due = self._panel_call("list_due", {"date": today.isoformat()})
        self.modules["assistant"].DB_PATH = Path(self.db_paths["assistant"])
        assistant_due = self.modules["assistant"].todo_get_due_tasks(
            today.isoformat(),
            context=self.caller,
        )
        panel_occurrence = next(
            item for item in panel_due["occurrences"]
            if item["task_id"] == task_id
        )
        assistant_occurrence = next(
            item for item in assistant_due["data"]["occurrences"]
            if item["task_id"] == task_id
        )
        self.assertEqual(
            panel_occurrence["due_date"],
            assistant_occurrence["due_date"],
        )
        due_date = panel_occurrence["due_date"]

        panel_skip = self._panel_call(
            "skip_occurrence",
            {"task_id": task_id, "due_date": due_date},
        )
        assistant_skip = self.modules["assistant"].todo_skip_occurrence(
            task_id,
            due_date,
            context=self.caller,
        )
        self.assertEqual(panel_skip["skipped"]["due_date"], due_date)
        self.assertEqual(assistant_skip["status"], "ok", assistant_skip)
        self.assertEqual(
            panel_skip["next_due_date"],
            assistant_skip["data"]["next_due_date"],
        )
        self.assertNotIn("ha-member-1", repr(panel_skip))
        self.assertNotIn("ha-member-1", repr(assistant_skip))
        self.assertEqual(
            self._panel_call("list_due", {"date": today.isoformat()})["occurrences"],
            [],
        )
        self.assertEqual(
            self.modules["assistant"].todo_get_due_tasks(
                today.isoformat(),
                context=self.caller,
            )["data"]["occurrences"],
            [],
        )

        for surface in ("panel", "assistant"):
            with sqlite3.connect(self.db_paths[surface]) as conn:
                row = conn.execute(
                    "SELECT data FROM occurrences WHERE task_id = ? AND due_date = ?",
                    (task_id, due_date),
                ).fetchone()
            data = json.loads(row[0])
            self.assertEqual(data["state"], "skipped")
            self.assertEqual(data["skipped_by_ha_user_id"], "ha-member-1")

    def test_assistant_recurrence_until_preserves_omitted_and_clears_blank(self):
        today = datetime.now().astimezone().date()
        until = (today + timedelta(days=14)).isoformat()
        module = self.modules["assistant"]
        module.DB_PATH = Path(self.db_paths["assistant"])
        created = module.todo_create_task(
            title="Cutoff parity",
            start_due_date=today.isoformat(),
            recurrence_interval_days=7,
            recurrence_until=until,
            context=self.caller,
        )
        self.assertEqual(created["status"], "ok", created)
        task_id = created["data"]["task_id"]
        self.assertEqual(created["data"]["recurrence_rule"]["until"], until)

        unchanged = module.todo_update_task(
            task_id=task_id,
            title="Still capped",
            context=self.caller,
        )
        self.assertEqual(unchanged["status"], "ok", unchanged)
        self.assertEqual(unchanged["data"]["recurrence_rule"]["until"], until)

        cleared = module.todo_update_task(
            task_id=task_id,
            recurrence_until="",
            context=self.caller,
        )
        self.assertEqual(cleared["status"], "ok", cleared)
        self.assertNotIn("until", cleared["data"]["recurrence_rule"])

        # SCH-15: final occurrence remains actionable past until, and resolving produces no successor
        yesterday = (today - timedelta(days=1)).isoformat()
        capped_panel = self._panel_call(
            "create_task",
            {
                "task": {
                    "title": "Cutoff end",
                    "assignment_scope": "shared",
                    "start_due_date": yesterday,
                    "recurrence_rule": {
                        "interval_days": 7,
                        "mode": "fixed_interval",
                        "until": yesterday,
                    },
                }
            },
        )
        capped_assistant = module.todo_create_task(
            title="Cutoff end",
            assignment_scope="shared",
            start_due_date=yesterday,
            recurrence_interval_days=7,
            recurrence_until=yesterday,
            context=self.caller,
        )
        cid_panel = capped_panel["created_id"]
        cid_assistant = capped_assistant["data"]["task_id"]
        panel_due = self._panel_call("list_due", {"date": today.isoformat()})
        assistant_due = module.todo_get_due_tasks(today.isoformat(), context=self.caller)
        self.assertTrue(any(i["task_id"] == cid_panel and i["due_date"] == yesterday for i in panel_due["occurrences"]))
        self.assertTrue(any(i["task_id"] == cid_assistant and i["due_date"] == yesterday for i in assistant_due["data"]["occurrences"]))
        panel_skip = self._panel_call("skip_occurrence", {"task_id": cid_panel, "due_date": yesterday})
        assistant_skip = module.todo_skip_occurrence(cid_assistant, yesterday, context=self.caller)
        self.assertIsNone(panel_skip["next_due_date"])
        self.assertIsNone(assistant_skip["data"]["next_due_date"])

    def test_concurrent_completion_and_auth_and_legacy_history_matrix(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        today = datetime.now().astimezone().date().isoformat()
        shared_db = self.db_paths["panel"]
        self.modules["panel"].DB_PATH = Path(shared_db)
        self.modules["assistant"].DB_PATH = Path(shared_db)
        created = self._panel_call(
            "create_task",
            {"task": {"title": "Concurrent parity", "assignment_scope": "shared", "due_date": today}},
        )
        tid = created["created_id"]

        # CMP-03: concurrent completion via panel and assistant against shared DB
        barrier = Barrier(2)

        def complete_panel():
            barrier.wait()
            return self.modules["panel"].handle_request(
                "complete_occurrence",
                {"task_id": tid, "due_date": today},
                context=SimpleNamespace(user_id="ha-member-1"),
            )

        def complete_assistant():
            barrier.wait()
            return self.modules["assistant"].todo_complete_task(
                tid,
                today,
                context=SimpleNamespace(user_id="ha-member-2"),
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_panel = pool.submit(complete_panel)
            f_asst = pool.submit(complete_assistant)
            r_panel = f_panel.result()
            r_asst = f_asst.result()

        self.assertEqual(r_asst["status"], "ok")
        self.assertEqual(
            int(r_panel["already_completed"]) + int(r_asst["data"]["already_completed"]),
            1,
        )
        self.assertEqual(
            r_panel["completed"]["completed_at"],
            r_asst["data"]["completed_at"],
        )

        # CMP-04: missing/non-member caller rejection on completion
        for bad_ctx in (None, SimpleNamespace(user_id="outsider")):
            with self.assertRaisesRegex(RuntimeError, "authenticated household member"):
                self.modules["panel"].handle_request(
                    "complete_occurrence",
                    {"task_id": tid, "due_date": today},
                    context=bad_ctx,
                )
            bad_res = self.modules["assistant"].todo_complete_task(tid, today, context=bad_ctx)
            self.assertEqual(bad_res["status"], "error")
            self.assertIn("authenticated household member", bad_res["error"])

        # HIST-02: legacy actor-less history record projects None/unknown
        legacy = self._panel_call(
            "create_task",
            {"task": {"title": "Legacy actorless"}},
        )
        with sqlite3.connect(shared_db) as conn:
            conn.execute(
                "INSERT INTO occurrences(task_id, due_date, completed_at) VALUES (?, ?, ?)",
                (legacy["created_id"], today, f"{today}T10:00:00+00:00"),
            )
        p_hist = self._panel_call("get_task_history", {"task_id": legacy["created_id"]})
        a_hist = self.modules["assistant"].todo_get_task_history(legacy["created_id"], context=self.caller)
        self.assertIsNone(p_hist["occurrences"][0]["completed_by_username"])
        self.assertIsNone(a_hist["data"]["occurrences"][0]["completed_by_username"])

    def test_skip_matrix_valid_and_invalid_across_surfaces(self):
        today = datetime.now().astimezone().date()
        self.modules["assistant"].DB_PATH = Path(self.db_paths["assistant"])

        # SKIP-05: after-completion daily skip uses action date
        start_ac = (today - timedelta(days=5)).isoformat()
        for surface in ("panel", "assistant"):
            shared_tasks.create_task(
                {
                    "title": "AC daily skip",
                    "assignment_scope": "shared",
                    "start_due_date": start_ac,
                    "recurrence_rule": {"interval_days": 3, "mode": "after_completion"},
                },
                db_path=self.db_paths[surface],
            )
        p_ac_id = next(
            i["task_id"] for i in self._panel_call("list_due", {"date": today.isoformat()})["occurrences"]
            if i["task"]["title"] == "AC daily skip"
        )
        a_ac_id = next(
            i["task_id"] for i in self.modules["assistant"].todo_get_due_tasks(today.isoformat(), context=self.caller)["data"]["occurrences"]
            if i["title"] == "AC daily skip"
        )
        p_ac = self._panel_call("skip_occurrence", {"task_id": p_ac_id, "due_date": start_ac})
        a_ac = self.modules["assistant"].todo_skip_occurrence(a_ac_id, start_ac, context=self.caller)
        expected_ac = (today + timedelta(days=3)).isoformat()
        self.assertEqual(p_ac["next_due_date"], expected_ac)
        self.assertEqual(a_ac["data"]["next_due_date"], expected_ac)

        # SKIP-01 / SKIP-02: windowed weekly skip (overdue & active)
        saturday = today - timedelta(days=(today.weekday() - 5) % 7)
        for label, start_date in (
            ("Overdue weekend", (saturday - timedelta(days=14)).isoformat()),
            ("Active weekend", saturday.isoformat()),
        ):
            for surface in ("panel", "assistant"):
                shared_tasks.create_task(
                    {
                        "title": label,
                        "assignment_scope": "shared",
                        "start_due_date": start_date,
                        "recurrence_rule": {"freq": "weekly", "interval": 1, "byweekday": [6, 7]},
                    },
                    db_path=self.db_paths[surface],
                )
            p_occ = next(
                i for i in self._panel_call("list_due", {"date": today.isoformat()})["occurrences"]
                if i["task"]["title"] == label
            )
            a_occ = next(
                i for i in self.modules["assistant"].todo_get_due_tasks(today.isoformat(), context=self.caller)["data"]["occurrences"]
                if i["title"] == label
            )
            p_sk = self._panel_call("skip_occurrence", {"task_id": p_occ["task_id"], "due_date": p_occ["due_date"]})
            a_sk = self.modules["assistant"].todo_skip_occurrence(a_occ["task_id"], a_occ["due_date"], context=self.caller)
            self.assertEqual(p_sk["next_due_date"], a_sk["data"]["next_due_date"])
            self.assertGreater(p_sk["next_due_date"], today.isoformat())

        # SKIP-09: non-recurring task rejected on both surfaces
        p_plain = self._panel_call("create_task", {"task": {"title": "Plain", "due_date": today.isoformat()}})["created_id"]
        a_plain = self.modules["assistant"].todo_create_task(title="Plain", due_date=today.isoformat(), context=self.caller)["data"]["task_id"]
        with self.assertRaisesRegex(RuntimeError, "only recurring"):
            self._panel_call("skip_occurrence", {"task_id": p_plain, "due_date": today.isoformat()})
        self.assertEqual(
            self.modules["assistant"].todo_skip_occurrence(a_plain, today.isoformat(), context=self.caller)["status"],
            "error",
        )

        # SKIP-10: future, completed, already-skipped, unknown rejected without mutation
        future = (today + timedelta(days=5)).isoformat()
        p_fut = self._panel_call("create_task", {"task": {"title": "Fut", "start_due_date": future, "recurrence_rule": {"interval_days": 2}}})["created_id"]
        a_fut = self.modules["assistant"].todo_create_task(title="Fut", start_due_date=future, recurrence_interval_days=2, context=self.caller)["data"]["task_id"]
        with self.assertRaisesRegex(RuntimeError, "not due"):
            self._panel_call("skip_occurrence", {"task_id": p_fut, "due_date": future})
        self.assertEqual(self.modules["assistant"].todo_skip_occurrence(a_fut, future, context=self.caller)["status"], "error")

        with self.assertRaisesRegex(RuntimeError, "not due|already been"):
            self._panel_call("skip_occurrence", {"task_id": p_ac_id, "due_date": start_ac})
        self.assertEqual(self.modules["assistant"].todo_skip_occurrence(a_ac_id, start_ac, context=self.caller)["status"], "error")

        with self.assertRaisesRegex(RuntimeError, "does not exist"):
            self._panel_call("skip_occurrence", {"task_id": 99999, "due_date": today.isoformat()})
        self.assertEqual(self.modules["assistant"].todo_skip_occurrence(99999, today.isoformat(), context=self.caller)["status"], "error")

        # SKIP-11: missing / non-member caller rejected on both surfaces
        for bad_ctx in (None, SimpleNamespace(user_id="outsider")):
            with self.assertRaisesRegex(RuntimeError, "authenticated household member"):
                self.modules["panel"].handle_request("skip_occurrence", {"task_id": p_ac_id, "due_date": start_ac}, context=bad_ctx)
            self.assertEqual(
                self.modules["assistant"].todo_skip_occurrence(a_ac_id, start_ac, context=bad_ctx)["status"],
                "error",
            )

    def test_search_delete_and_history_matrix_across_surfaces(self):
        today = datetime.now().astimezone().date().isoformat()
        self.modules["assistant"].DB_PATH = Path(self.db_paths["assistant"])

        p_task = self._panel_call(
            "create_task",
            {
                "task": {
                    "title": "Clean kitchen sink",
                    "assignment_scope": "individual",
                    "assignee_username": "member-one",
                    "due_date": today,
                }
            },
        )["created_id"]
        a_task = self.modules["assistant"].todo_create_task(
            title="Clean kitchen sink",
            assignment_scope="individual",
            assignee_username="member-one",
            due_date=today,
            context=self.caller,
        )["data"]["task_id"]

        # SRCH-01: matching supported filters return the same bounded result + PRIV-01
        p_srch = self._panel_call(
            "search_tasks",
            {"query": "kitchen", "assignee_username": "member-one", "reference_date": today},
        )
        a_srch = self.modules["assistant"].todo_search_tasks(
            query="kitchen",
            assignee_username="member-one",
            reference_date=today,
            context=self.caller,
        )["data"]
        self.assertEqual(len(p_srch["tasks"]), 1)
        self.assertEqual(len(a_srch["tasks"]), 1)
        self.assertEqual(p_srch["tasks"][0]["title"], "Clean kitchen sink")
        self.assertEqual(p_srch["tasks"][0]["assignee_usernames"], ["member-one"])
        self.assertEqual(a_srch["tasks"][0]["assignee_usernames"], ["member-one"])
        self.assertNotIn("ha-member-1", repr(p_srch))
        self.assertNotIn("ha-member-1", repr(a_srch))

        # SRCH-02: valid query with no matches returns empty result
        p_empty = self._panel_call("search_tasks", {"query": "nonexistent-xyz"})
        a_empty = self.modules["assistant"].todo_search_tasks(
            query="nonexistent-xyz",
            context=self.caller,
        )["data"]
        self.assertEqual(p_empty["tasks"], [])
        self.assertEqual(a_empty["tasks"], [])

        # SRCH-03: malformed query returns explicit validation error
        with self.assertRaisesRegex(RuntimeError, "query"):
            self._panel_call("search_tasks", {"query": "   "})
        bad_q = self.modules["assistant"].todo_search_tasks(
            query="   ",
            context=self.caller,
        )
        self.assertEqual(bad_q["status"], "error")

        # SRCH-04: non-positive limit returns explicit validation error
        for bad_limit in (0, -5):
            with self.assertRaisesRegex(RuntimeError, "limit"):
                self._panel_call(
                    "search_tasks",
                    {"query": "kitchen", "limit": bad_limit},
                )
            bad_l = self.modules["assistant"].todo_search_tasks(
                query="kitchen",
                limit=bad_limit,
                context=self.caller,
            )
            self.assertEqual(bad_l["status"], "error")

        # HIST-03: unknown task returns explicit not-found error
        with self.assertRaisesRegex(RuntimeError, "does not exist"):
            self._panel_call("get_task_history", {"task_id": 99999})
        bad_h = self.modules["assistant"].todo_get_task_history(99999, context=self.caller)
        self.assertEqual(bad_h["status"], "error")

        # DEL-01: delete existing task and dependent occurrences
        self._panel_call("complete_occurrence", {"task_id": p_task, "due_date": today})
        self.modules["assistant"].todo_complete_task(a_task, today, context=self.caller)
        p_del = self._panel_call("delete_task", {"task_id": p_task})
        a_del = self.modules["assistant"].todo_delete_task(
            a_task,
            confirmed=True,
            context=self.caller,
        )
        self.assertEqual(p_del["deleted_id"], p_task)
        self.assertTrue(a_del["data"]["deleted"])
        self.assertEqual(self._panel_call("search_tasks", {"query": "kitchen"})["tasks"], [])
        self.assertEqual(
            self.modules["assistant"].todo_search_tasks(query="kitchen", context=self.caller)["data"]["tasks"],
            [],
        )

        # DEL-02: unknown task returns explicit not-found error
        with self.assertRaisesRegex(RuntimeError, "does not exist"):
            self._panel_call("delete_task", {"task_id": p_task})
        bad_del = self.modules["assistant"].todo_delete_task(
            a_task,
            confirmed=True,
            context=self.caller,
        )
        self.assertEqual(bad_del["status"], "error")


if __name__ == "__main__":
    unittest.main()
