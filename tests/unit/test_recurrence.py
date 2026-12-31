import unittest
from datetime import date, datetime, timedelta
from ha.horacio_tailored_components.todo_system_backend.todo_system.recurrence import (
    expand,
    next_after_completion_due_date,
    parse_recurrence,
    recurrence_window,
    iter_windows,
)


class TestRecurrence(unittest.TestCase):
    def test_parse_simple_json(self):
        r = parse_recurrence('{"interval_days": 3}')
        self.assertIsInstance(r, dict)
        self.assertEqual(r.get("interval_days"), 3)

    def test_parse_canonical_rule_object_and_json(self):
        rule = {
            "freq": "weekly",
            "interval": 2,
            "byweekday": [1, 5],
            "until": "2026-12-31",
        }

        self.assertEqual(
            parse_recurrence(rule),
            {**rule, "mode": "fixed_interval"},
        )
        self.assertEqual(
            parse_recurrence('{"freq":"daily","interval":3}'),
            {"freq": "daily", "interval": 3, "mode": "fixed_interval"},
        )
        self.assertEqual(
            parse_recurrence({
                "freq": "monthly",
                "interval": 1,
                "byweekday": [1],
                "bysetpos": [-1],
            })["bysetpos"],
            [-1],
        )

    def test_rejects_invalid_canonical_rules(self):
        invalid_rules = [
            {"freq": "yearly", "interval": 1},
            {"freq": "daily", "interval": 0},
            {"freq": "weekly", "interval": 1, "byweekday": [0]},
            {"freq": "monthly", "interval": 1, "bymonthday": 0},
            {"freq": "monthly", "interval": 1, "byweekday": [1]},
            {"freq": "monthly", "interval": 1, "byweekday": [1], "bysetpos": [0]},
            {"freq": "weekly", "interval": 1, "byweekday": [1], "until": "2026-02-30"},
        ]
        for rule in invalid_rules:
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                parse_recurrence(rule)

    def test_legacy_interval_and_mode_remain_supported(self):
        self.assertEqual(
            parse_recurrence({"interval_days": 3, "mode": "after_completion"}),
            {"interval_days": 3, "mode": "after_completion"},
        )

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

    def test_weekly_matching_dates_share_an_inclusive_window(self):
        task = {
            "id": 1,
            "start_due_date": "2026-06-22",
            "recurrence_rule": {
                "freq": "weekly",
                "interval": 1,
                "byweekday": [6, 7],
            },
        }

        self.assertEqual(
            recurrence_window(task, date(2026, 6, 27)),
            (date(2026, 6, 27), date(2026, 6, 28)),
        )
        self.assertEqual(
            expand(task, "2026-06-28"),
            [{"task_id": 1, "due_date": "2026-06-27", "end_date": "2026-06-28"}],
        )

    def test_supported_patterns_produce_five_successive_windows(self):
        schedules = {
            "daily": (
                "2026-01-01",
                {"freq": "daily", "interval": 2},
                ["2026-01-01", "2026-01-03", "2026-01-05", "2026-01-07", "2026-01-09"],
            ),
            "weekly": (
                "2026-01-01",
                {"freq": "weekly", "interval": 1, "byweekday": [1, 3]},
                ["2026-01-05", "2026-01-12", "2026-01-19", "2026-01-26", "2026-02-02"],
            ),
            "monthly-day": (
                "2026-01-01",
                {"freq": "monthly", "interval": 1, "bymonthday": 1},
                ["2026-01-01", "2026-02-01", "2026-03-01", "2026-04-01", "2026-05-01"],
            ),
            "monthly-ordinal": (
                "2026-01-01",
                {
                    "freq": "monthly",
                    "interval": 1,
                    "byweekday": [1],
                    "bysetpos": -1,
                },
                ["2026-01-26", "2026-02-23", "2026-03-30", "2026-04-27", "2026-05-25"],
            ),
            "custom-interval": (
                "2026-01-01",
                {"interval_days": 3, "mode": "fixed_interval"},
                ["2026-01-01", "2026-01-04", "2026-01-07", "2026-01-10", "2026-01-13"],
            ),
        }
        for label, (start, rule, expected) in schedules.items():
            with self.subTest(schedule=label):
                task = {
                    "start_due_date": start,
                    "recurrence_rule": rule,
                }
                windows = list(iter_windows(task, "2026-06-30"))[:5]
                self.assertEqual(
                    [window[0].isoformat() for window in windows],
                    expected,
                )

    def test_weekday_recurrence_generates_five_dates_and_inclusive_until(self):
        task = {
            "id": 1,
            "start_due_date": "2026-06-01",
            "recurrence_rule": {
                "freq": "weekly",
                "interval": 1,
                "byweekday": [1, 3],
                "until": "2026-06-10",
            },
        }

        generated = [
            expand(task, f"2026-06-{day:02d}")
            for day in range(1, 12)
        ]
        self.assertEqual(
            [
                occurrence["due_date"]
                for day in generated
                for occurrence in day
            ],
            [
                "2026-06-01",
                "2026-06-01",
                "2026-06-01",
                "2026-06-08",
                "2026-06-08",
                "2026-06-08",
            ],
        )
        self.assertEqual(
            recurrence_window(task, date(2026, 6, 10)),
            (date(2026, 6, 8), date(2026, 6, 10)),
        )

    def test_monthly_missing_days_and_ordinals_are_clamped(self):
        monthly_day = {
            "id": 2,
            "start_due_date": "2026-01-31",
            "recurrence_rule": {
                "freq": "monthly",
                "interval": 1,
                "bymonthday": 31,
            },
        }
        monthly_ordinal = {
            "id": 3,
            "start_due_date": "2026-01-26",
            "recurrence_rule": {
                "freq": "monthly",
                "interval": 1,
                "byweekday": [1],
                "bysetpos": [5],
            },
        }

        self.assertEqual(
            expand(monthly_day, "2026-02-28"),
            [{"task_id": 2, "due_date": "2026-02-28", "end_date": "2026-02-28"}],
        )
        self.assertEqual(
            expand(monthly_day, "2026-03-31"),
            [{"task_id": 2, "due_date": "2026-03-31", "end_date": "2026-03-31"}],
        )
        # Feb 2026 has 4 Mondays (2, 9, 16, 23); 5th Monday clamps to Feb 23.
        self.assertEqual(
            expand(monthly_ordinal, "2026-02-23"),
            [{"task_id": 3, "due_date": "2026-02-23", "end_date": "2026-02-23"}],
        )
        self.assertEqual(expand(monthly_ordinal, "2026-02-24"), [])

    def test_after_completion_generalizes_to_weekly_and_monthly_rules(self):
        weekly_window = {
            "start_due_date": "2026-12-07",
            "recurrence_rule": {
                "freq": "weekly",
                "interval": 2,
                "byweekday": [1, 3],
                "mode": "after_completion",
            },
        }
        # Mon 7..Wed 9 (dist 0 on Tue 8) -> +2 weeks Mon 21
        weekly_window["_completion_dates"] = ["2026-12-08T12:00:00+00:00"]
        self.assertEqual(next_after_completion_due_date(weekly_window), "2026-12-21")
        # Fri 11 is dist 2 from Wed 9 and dist 3 from Mon 14 -> anchor Mon 7 -> Mon 21
        weekly_window["_completion_dates"] = ["2026-12-11T12:00:00+00:00"]
        self.assertEqual(next_after_completion_due_date(weekly_window), "2026-12-21")
        # Sun 13 is dist 4 from Wed 9 and dist 1 from Mon 14 -> anchor Mon 14 -> Mon 28
        weekly_window["_completion_dates"] = ["2026-12-13T12:00:00+00:00"]
        self.assertEqual(next_after_completion_due_date(weekly_window), "2026-12-28")

        weekly_single = {
            "start_due_date": "2026-12-01",
            "recurrence_rule": {
                "freq": "weekly",
                "interval": 2,
                "byweekday": [2],
                "mode": "after_completion",
            },
            "_completion_dates": ["2026-12-03T12:00:00+00:00"],
        }
        self.assertEqual(next_after_completion_due_date(weekly_single), "2026-12-15")

        monthly_day = {
            "start_due_date": "2026-01-31",
            "recurrence_rule": {
                "freq": "monthly",
                "interval": 1,
                "bymonthday": 31,
                "mode": "after_completion",
            },
            "_completion_dates": ["2026-01-31T12:00:00+00:00"],
        }
        self.assertEqual(next_after_completion_due_date(monthly_day), "2026-02-28")

        monthly_ordinal = {
            "start_due_date": "2026-01-26",
            "recurrence_rule": {
                "freq": "monthly",
                "interval": 1,
                "byweekday": [1],
                "bysetpos": 5,
                "mode": "after_completion",
            },
            "_completion_dates": ["2026-01-26T12:00:00+00:00"],
        }
        self.assertEqual(next_after_completion_due_date(monthly_ordinal), "2026-02-23")

    def test_weekend_after_completion_anchors_nearest_weekend_with_forward_ties(self):
        task = {
            "start_due_date": "2026-12-05",
            "recurrence_rule": {
                "freq": "weekly",
                "interval": 2,
                "byweekday": [6, 7],
                "mode": "after_completion",
            },
            "_completion_dates": ["2026-12-10T12:00:00+00:00"],
        }
        self.assertEqual(
            next_after_completion_due_date(task),
            "2026-12-26",
        )

        task["_completion_dates"] = ["2026-12-07T12:00:00+00:00"]
        self.assertEqual(
            next_after_completion_due_date(task),
            "2026-12-19",
        )

        task["_completion_dates"] = ["2026-12-09T12:00:00+00:00"]
        self.assertEqual(
            next_after_completion_due_date(task),
            "2026-12-26",
        )


if __name__ == "__main__":
    unittest.main()
