import unittest
from datetime import datetime, timedelta
from ha.horacio_tailored_components.todo_system_backend.todo_system.recurrence import parse_recurrence, expand


class TestRecurrence(unittest.TestCase):
    def test_parse_simple_json(self):
        r = parse_recurrence('{"interval_days": 3}')
        self.assertIsInstance(r, dict)
        self.assertEqual(r.get("interval_days"), 3)

    def test_expand_interval(self):
        task = {"id": 1, "start_due_date": "2026-06-10", "recurrence_rule": '{"interval_days": 2}'}
        # 2026-06-12 should be included (2 days after start)
        out = expand(task, "2026-06-12")
        self.assertEqual(len(out), 1)

    def test_after_completion_uses_local_completion_date(self):
        completed_at = "2026-12-21T23:30:00-03:00"
        local_completion_date = datetime.fromisoformat(completed_at).astimezone().date()
        next_due_date = (local_completion_date + timedelta(days=2)).isoformat()
        task = {
            "id": 1,
            "start_due_date": "2026-12-21",
            "recurrence_rule": {
                "interval_days": 2,
                "mode": "after_completion",
            },
            "_completion_dates": [completed_at],
        }

        self.assertEqual(len(expand(task, next_due_date)), 1)


if __name__ == "__main__":
    unittest.main()
