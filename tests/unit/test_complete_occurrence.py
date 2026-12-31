import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from threading import Barrier
from ha.horacio_tailored_components.todo_system_backend.todo_system.todo_db import run_migrations
from ha.horacio_tailored_components.todo_system_backend.todo_system.tasks_utils import (
    complete_occurrence,
    create_task,
    get_task_history,
    list_due,
    skip_occurrence,
)


class TestCompleteOccurrence(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        run_migrations(self.db_path)

    def tearDown(self):
        try:
            os.remove(self.db_path)
        except Exception:
            pass

    def test_complete_new_occurrence(self):
        """Complete an occurrence that doesn't exist yet (creates it)."""
        task = {"title": "Test Task"}
        res = create_task(task, db_path=self.db_path)
        task_id = res["created_id"]

        # Complete an occurrence that doesn't exist yet
        res = complete_occurrence(task_id, "2026-06-15", db_path=self.db_path)
        self.assertIn("completed", res)
        comp = res["completed"]
        self.assertEqual(comp["task_id"], task_id)
        self.assertEqual(comp["due_date"], "2026-06-15")
        self.assertIsNotNone(comp["completed_at"])

    def test_complete_existing_occurrence(self):
        """Complete an occurrence that already exists (updates it)."""
        task = {"title": "Test Task"}
        res = create_task(task, db_path=self.db_path)
        task_id = res["created_id"]

        # Insert persisted occurrence without completion
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO occurrences(task_id, due_date) VALUES(?,?)",
            (task_id, "2026-06-15"),
        )
        occ_id = cur.lastrowid
        conn.commit()
        conn.close()

        # Now complete it
        res = complete_occurrence(task_id, "2026-06-15", db_path=self.db_path)
        comp = res["completed"]
        self.assertEqual(comp["occurrence_id"], occ_id)
        self.assertIsNotNone(comp["completed_at"])

    def test_task_history_empty(self):
        """Get history for a task with no completed occurrences."""
        task = {"title": "Test Task"}
        res = create_task(task, db_path=self.db_path)
        task_id = res["created_id"]

        hist = get_task_history(task_id, db_path=self.db_path)
        self.assertEqual(hist["task_id"], task_id)
        self.assertEqual(hist["total"], 0)
        self.assertEqual(len(hist["occurrences"]), 0)

    def test_task_history_pagination(self):
        """Test pagination of task history."""
        task = {"title": "Test Task"}
        res = create_task(task, db_path=self.db_path)
        task_id = res["created_id"]

        # Complete multiple occurrences
        for i in range(5):
            complete_occurrence(task_id, f"2026-06-{10+i:02d}", db_path=self.db_path)

        # Get first page (limit=2)
        hist1 = get_task_history(task_id, limit=2, offset=0, db_path=self.db_path)
        self.assertEqual(hist1["total"], 5)
        self.assertEqual(len(hist1["occurrences"]), 2)

        # Get second page (limit=2, offset=2)
        hist2 = get_task_history(task_id, limit=2, offset=2, db_path=self.db_path)
        self.assertEqual(len(hist2["occurrences"]), 2)

        # Get remaining (limit=2, offset=4)
        hist3 = get_task_history(task_id, limit=2, offset=4, db_path=self.db_path)
        self.assertEqual(len(hist3["occurrences"]), 1)

    def test_completion_preserves_first_actor_and_projects_history_name(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.executemany(
                "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
                [("ha-first", "Alex"), ("ha-second", "Sam")],
            )
        task = create_task({"title": "Attributed task"}, db_path=self.db_path)
        first = complete_occurrence(
            task["created_id"],
            "2026-06-15",
            db_path=self.db_path,
            caller_ha_user_id="ha-first",
        )
        repeated = complete_occurrence(
            task["created_id"],
            "2026-06-15",
            db_path=self.db_path,
            caller_ha_user_id="ha-second",
        )

        self.assertFalse(first["already_completed"])
        self.assertTrue(repeated["already_completed"])
        self.assertEqual(
            repeated["completed"]["completed_at"],
            first["completed"]["completed_at"],
        )
        history = get_task_history(task["created_id"], db_path=self.db_path)
        self.assertEqual(
            history["occurrences"][0]["completed_by_username"],
            "Alex",
        )

    def test_concurrent_completion_attempts_keep_one_actor_and_timestamp(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.executemany(
                "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
                [("ha-first", "Alex"), ("ha-second", "Sam")],
            )
        task = create_task({"title": "Concurrent task"}, db_path=self.db_path)
        barrier = Barrier(2)

        def complete_as(actor):
            barrier.wait()
            return complete_occurrence(
                task["created_id"],
                "2026-06-15",
                db_path=self.db_path,
                caller_ha_user_id=actor,
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(complete_as, ("ha-first", "ha-second")))

        self.assertEqual(
            sum(result["already_completed"] for result in results),
            1,
        )
        self.assertEqual(
            len({result["completed"]["completed_at"] for result in results}),
            1,
        )
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT completed_at, completed_by_ha_user_id FROM occurrences "
                "WHERE task_id = ?",
                (task["created_id"],),
            ).fetchone()
        first_result = next(result for result in results if not result["already_completed"])
        self.assertEqual(row[0], first_result["completed"]["completed_at"])
        self.assertIn(row[1], ("ha-first", "ha-second"))

    def test_legacy_history_has_unknown_completion_actor(self):
        task = create_task({"title": "Legacy history"}, db_path=self.db_path)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO occurrences(task_id, due_date, completed_at) "
                "VALUES (?, ?, ?)",
                (task["created_id"], "2026-06-15", "2026-06-15T12:00:00+00:00"),
            )

        history = get_task_history(task["created_id"], db_path=self.db_path)

        self.assertIsNone(history["occurrences"][0]["completed_by_username"])

    def test_weekend_window_stays_open_overdue_until_completed(self):
        task = create_task(
            {
                "title": "Weekend task",
                "assignment_scope": "shared",
                "start_due_date": "2026-06-22",
                "recurrence_rule": {
                    "freq": "weekly",
                    "interval": 1,
                    "byweekday": [6, 7],
                },
            },
            db_path=self.db_path,
        )

        sunday = list_due("2026-06-28", db_path=self.db_path)
        overdue = list_due("2026-07-01", db_path=self.db_path)
        self.assertEqual(sunday["occurrences"][0]["due_date"], "2026-06-27")
        self.assertEqual(overdue["occurrences"][0]["due_date"], "2026-06-27")

        complete_occurrence(
            task["created_id"],
            "2026-06-27",
            db_path=self.db_path,
        )
        self.assertEqual(
            list_due("2026-06-28", db_path=self.db_path)["occurrences"],
            [],
        )

    def test_skipping_final_occurrence_after_until_returns_no_next_date(self):
        today = datetime.now().astimezone().date()
        first_occurrence = today - timedelta(days=7)
        task = create_task(
            {
                "title": "Final occurrence",
                "start_due_date": first_occurrence.isoformat(),
                "recurrence_rule": {
                    "interval_days": 7,
                    "until": today.isoformat(),
                },
            },
            db_path=self.db_path,
        )
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO occurrences(task_id, due_date, completed_at) "
                "VALUES (?, ?, ?)",
                (
                    task["created_id"],
                    first_occurrence.isoformat(),
                    f"{first_occurrence.isoformat()}T12:00:00+00:00",
                ),
            )

        after_cutoff = today + timedelta(days=1)
        final_due = list_due(after_cutoff.isoformat(), db_path=self.db_path)
        self.assertEqual(
            final_due["occurrences"][0]["due_date"],
            today.isoformat(),
        )
        skipped = skip_occurrence(
            task["created_id"],
            today.isoformat(),
            db_path=self.db_path,
            caller_ha_user_id="ha-member",
            action_date=after_cutoff.isoformat(),
        )

        self.assertIsNone(skipped["next_due_date"])
        self.assertEqual(
            list_due(after_cutoff.isoformat(), db_path=self.db_path)["occurrences"],
            [],
        )

    def test_fixed_skip_skips_backlog_and_starts_after_action_date(self):
        today = datetime.now().astimezone().date()
        start = today - timedelta(days=10)
        task = create_task(
            {
                "title": "Overdue fixed task",
                "start_due_date": start.isoformat(),
                "recurrence_rule": {
                    "interval_days": 3,
                    "mode": "fixed_interval",
                },
            },
            db_path=self.db_path,
        )
        due = list_due(today.isoformat(), db_path=self.db_path)
        due_date = due["occurrences"][0]["due_date"]
        self.assertEqual(due_date, start.isoformat())
        skipped = skip_occurrence(
            task["created_id"],
            due_date,
            db_path=self.db_path,
            caller_ha_user_id="ha-member",
            action_date=today.isoformat(),
        )

        next_date = date.fromisoformat(skipped["next_due_date"])
        self.assertGreater(next_date, today)
        self.assertEqual(
            list_due(today.isoformat(), db_path=self.db_path)["occurrences"],
            [],
        )
        next_due = list_due(next_date.isoformat(), db_path=self.db_path)
        self.assertEqual(
            next_due["occurrences"][0]["due_date"],
            next_date.isoformat(),
        )

    def test_after_completion_skip_uses_skip_date_for_next_occurrence(self):
        today = datetime.now().astimezone().date()
        start = today - timedelta(days=5)
        task = create_task(
            {
                "title": "Completion-relative task",
                "start_due_date": start.isoformat(),
                "recurrence_rule": {
                    "interval_days": 3,
                    "mode": "after_completion",
                },
            },
            db_path=self.db_path,
        )
        due = list_due(today.isoformat(), db_path=self.db_path)
        self.assertEqual(due["occurrences"][0]["due_date"], start.isoformat())

        skipped = skip_occurrence(
            task["created_id"],
            start.isoformat(),
            db_path=self.db_path,
            caller_ha_user_id="ha-member",
            action_date=today.isoformat(),
        )

        expected = (today + timedelta(days=3)).isoformat()
        self.assertEqual(skipped["next_due_date"], expected)
        next_due = list_due(expected, db_path=self.db_path)
        self.assertEqual(next_due["occurrences"][0]["due_date"], expected)

    def test_weekend_skip_uses_nearest_weekend_and_forward_ties(self):
        for action_date, expected_next in (
            ("2026-12-10", "2026-12-26"),  # Thursday -> following weekend + 2 weeks
            ("2026-12-07", "2026-12-19"),  # Monday -> preceding weekend + 2 weeks
            ("2026-12-09", "2026-12-26"),  # Wednesday tie -> following weekend + 2 weeks
        ):
            with self.subTest(action_date=action_date):
                task = create_task(
                    {
                        "title": f"Completion-relative weekend {action_date}",
                        "start_due_date": "2026-12-05",
                        "recurrence_rule": {
                            "freq": "weekly",
                            "interval": 2,
                            "byweekday": [6, 7],
                            "mode": "after_completion",
                        },
                    },
                    db_path=self.db_path,
                )
                due = list_due(action_date, db_path=self.db_path)
                due_date = next(
                    item["due_date"]
                    for item in due["occurrences"]
                    if item["task_id"] == task["created_id"]
                )
                skipped = skip_occurrence(
                    task["created_id"],
                    due_date,
                    db_path=self.db_path,
                    caller_ha_user_id="ha-member",
                    action_date=action_date,
                )
                self.assertEqual(skipped["next_due_date"], expected_next)

    def test_list_due_handles_persisted_unresolved_after_completion_occurrence(self):
        task = create_task(
            {
                "title": "Pending after completion",
                "start_due_date": "2026-12-01",
                "recurrence_rule": {
                    "interval_days": 3,
                    "mode": "after_completion",
                },
            },
            db_path=self.db_path,
        )
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO occurrences(task_id, due_date) VALUES (?, ?)",
                (task["created_id"], "2026-12-01"),
            )
        due = list_due("2026-12-05", db_path=self.db_path)
        self.assertEqual(
            [item["due_date"] for item in due["occurrences"] if item["task_id"] == task["created_id"]],
            ["2026-12-01"],
        )

    def test_interval_completion_on_second_date_preserves_original_record(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.executemany(
                "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
                [("ha-first", "Alex"), ("ha-second", "Sam")],
            )
        task = create_task(
            {
                "title": "Interval task",
                "start_due_date": "2026-12-01",
                "end_due_date": "2026-12-05",
            },
            db_path=self.db_path,
        )
        first = complete_occurrence(
            task["created_id"],
            "2026-12-02",
            db_path=self.db_path,
            caller_ha_user_id="ha-first",
        )
        second = complete_occurrence(
            task["created_id"],
            "2026-12-03",
            db_path=self.db_path,
            caller_ha_user_id="ha-second",
        )
        self.assertFalse(first["already_completed"])
        self.assertTrue(second["already_completed"])
        self.assertEqual(second["completed"]["occurrence_id"], first["completed"]["occurrence_id"])
        self.assertEqual(second["completed"]["completed_at"], first["completed"]["completed_at"])
        self.assertEqual(second["completed"]["completed_by_username"], "Alex")
        with sqlite3.connect(self.db_path) as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM occurrences WHERE task_id = ?",
                (task["created_id"],),
            ).fetchone()[0]
        self.assertEqual(count, 1)

    def test_fixed_completion_does_not_replay_schedule_backlog(self):
        today = datetime.now().astimezone().date()
        start = today - timedelta(days=10)
        task = create_task(
            {
                "title": "Fixed completion",
                "start_due_date": start.isoformat(),
                "recurrence_rule": {
                    "interval_days": 2,
                    "mode": "fixed_interval",
                },
            },
            db_path=self.db_path,
        )
        current = list_due(today.isoformat(), db_path=self.db_path)
        self.assertEqual(current["occurrences"][0]["due_date"], start.isoformat())

        complete_occurrence(
            task["created_id"],
            start.isoformat(),
            db_path=self.db_path,
            caller_ha_user_id="ha-member",
        )
        self.assertEqual(
            list_due(today.isoformat(), db_path=self.db_path)["occurrences"],
            [],
        )

    def test_skip_is_available_during_a_weekend_window(self):
        today = datetime.now().astimezone().date()
        saturday = today - timedelta(days=(today.weekday() - 5) % 7)
        task = create_task(
            {
                "title": "Active weekend task",
                "start_due_date": saturday.isoformat(),
                "recurrence_rule": {
                    "freq": "weekly",
                    "interval": 1,
                    "byweekday": [6, 7],
                },
            },
            db_path=self.db_path,
        )
        due = list_due(saturday.isoformat(), db_path=self.db_path)
        due_date = due["occurrences"][0]["due_date"]

        skipped = skip_occurrence(
            task["created_id"],
            due_date,
            db_path=self.db_path,
            caller_ha_user_id="ha-member",
            action_date=saturday.isoformat(),
        )

        self.assertGreater(
            date.fromisoformat(skipped["next_due_date"]),
            saturday,
        )
        self.assertEqual(
            list_due(saturday.isoformat(), db_path=self.db_path)["occurrences"],
            [],
        )

    def test_invalid_skip_requests_leave_occurrence_data_unchanged(self):
        today = datetime.now().astimezone().date()
        plain_task = create_task(
            {"title": "One-time task"},
            db_path=self.db_path,
        )
        with self.assertRaisesRegex(ValueError, "only recurring"):
            skip_occurrence(
                plain_task["created_id"],
                today.isoformat(),
                db_path=self.db_path,
                caller_ha_user_id="ha-member",
                action_date=today.isoformat(),
            )

        future = today + timedelta(days=2)
        future_task = create_task(
            {
                "title": "Future recurrence",
                "start_due_date": future.isoformat(),
                "recurrence_rule": {"interval_days": 1},
            },
            db_path=self.db_path,
        )
        with self.assertRaisesRegex(ValueError, "not due"):
            skip_occurrence(
                future_task["created_id"],
                future.isoformat(),
                db_path=self.db_path,
                caller_ha_user_id="ha-member",
                action_date=today.isoformat(),
            )

        completed_task = create_task(
            {
                "title": "Completed recurrence",
                "start_due_date": today.isoformat(),
                "recurrence_rule": {"interval_days": 1},
            },
            db_path=self.db_path,
        )
        complete_occurrence(
            completed_task["created_id"],
            today.isoformat(),
            db_path=self.db_path,
        )
        with self.assertRaisesRegex(ValueError, "completed occurrences"):
            skip_occurrence(
                completed_task["created_id"],
                today.isoformat(),
                db_path=self.db_path,
                caller_ha_user_id="ha-member",
                action_date=today.isoformat(),
            )
        with sqlite3.connect(self.db_path) as conn:
            record = conn.execute(
                "SELECT completed_at, data FROM occurrences WHERE task_id = ?",
                (completed_task["created_id"],),
            ).fetchone()
        self.assertIsNotNone(record[0])
        self.assertIsNone(record[1])

        with self.assertRaisesRegex(ValueError, "does not exist"):
            skip_occurrence(
                99999,
                today.isoformat(),
                db_path=self.db_path,
                caller_ha_user_id="ha-member",
                action_date=today.isoformat(),
            )

        skipped_task = create_task(
            {
                "title": "Already skipped recurrence",
                "start_due_date": today.isoformat(),
                "recurrence_rule": {"interval_days": 7},
            },
            db_path=self.db_path,
        )
        skip_occurrence(
            skipped_task["created_id"],
            today.isoformat(),
            db_path=self.db_path,
            caller_ha_user_id="ha-member",
            action_date=today.isoformat(),
        )
        with sqlite3.connect(self.db_path) as conn:
            before = conn.execute(
                "SELECT data FROM occurrences WHERE task_id = ?",
                (skipped_task["created_id"],),
            ).fetchone()[0]
        with self.assertRaisesRegex(ValueError, "not due|already been"):
            skip_occurrence(
                skipped_task["created_id"],
                today.isoformat(),
                db_path=self.db_path,
                caller_ha_user_id="ha-member",
                action_date=today.isoformat(),
            )
        with sqlite3.connect(self.db_path) as conn:
            after = conn.execute(
                "SELECT data FROM occurrences WHERE task_id = ?",
                (skipped_task["created_id"],),
            ).fetchone()[0]
        self.assertEqual(after, before)

    def test_task_history_date_filters_and_display_name_fallback(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.executemany(
                "INSERT INTO users(ha_user_id, username, data) VALUES (?, ?, ?)",
                [
                    ("ha-alice", "Alice", '{"name": "Alice Display"}'),
                    ("ha-bob", "", '{"name": "Bob Display"}'),
                ],
            )
        task_id = create_task({"title": "Filtered history"}, db_path=self.db_path)["created_id"]
        complete_occurrence(
            task_id, "2026-06-10", db_path=self.db_path, caller_ha_user_id="ha-alice"
        )
        complete_occurrence(
            task_id, "2026-06-15", db_path=self.db_path, caller_ha_user_id="ha-bob"
        )
        complete_occurrence(
            task_id, "2026-06-20", db_path=self.db_path, caller_ha_user_id="ha-alice"
        )
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO occurrences(task_id, due_date, completed_at) VALUES (?, ?, ?)",
                (task_id, "2026-06-05", "2026-06-05T10:00:00+00:00"),
            )

        filtered = get_task_history(
            task_id,
            from_date="2026-06-10",
            to_date="2026-06-15",
            db_path=self.db_path,
        )
        self.assertEqual(filtered["total"], 2)
        self.assertEqual(
            [(o["due_date"], o["completed_by_username"]) for o in filtered["occurrences"]],
            [("2026-06-15", "Bob Display"), ("2026-06-10", "Alice")],
        )

        legacy_only = get_task_history(
            task_id,
            to_date="2026-06-05",
            db_path=self.db_path,
        )
        self.assertEqual(legacy_only["total"], 1)
        self.assertIsNone(legacy_only["occurrences"][0]["completed_by_username"])

        with self.assertRaises(ValueError):
            get_task_history(
                task_id,
                from_date="2026-06-20",
                to_date="2026-06-10",
                db_path=self.db_path,
            )


if __name__ == "__main__":
    unittest.main()
