import builtins
import importlib
import importlib.util
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from ha.horacio_tailored_components.todo_system_backend.todo_system.todo_db import run_migrations


ROOT = Path(__file__).resolve().parents[2]
BACKEND_PATH = ROOT / "ha" / "horacio_tailored_components" / "todo_system_backend"
ENTRYPOINT_PATH = ROOT / "ha" / "pyscript" / "todo_services.py"


def _identity_service(function=None, **_kwargs):
    if function is None:
        return lambda decorated: decorated
    return function


class TestPyscriptEntryPoint(unittest.TestCase):
    def setUp(self):
        backend_path = str(BACKEND_PATH)
        if backend_path in sys.path:
            sys.path.remove(backend_path)
        sys.path.append(backend_path)

        fd, self.db_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        run_migrations(self.db_path)

        config = importlib.import_module("todo_system.config")
        spec = importlib.util.spec_from_file_location(
            "todo_services_entrypoint_test", ENTRYPOINT_PATH
        )
        self.module = importlib.util.module_from_spec(spec)
        with (
            patch.object(builtins, "service", _identity_service, create=True),
            patch.object(config, "DB_PATH", Path(self.db_path)),
        ):
            spec.loader.exec_module(self.module)

        self.caller_context = SimpleNamespace(user_id="ha-member-1")
        self.notification_delivery = AsyncMock()
        self.module.hass = SimpleNamespace(
            services=SimpleNamespace(async_call=self.notification_delivery)
        )

        fd, self.untrusted_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        with self.module.DatabaseConnection(self.db_path) as conn:
            conn.execute(
                "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
                ("ha-member-1", "member-one"),
            )
            conn.commit()

    def call_as_member(self, action, params=None):
        return self.module.handle_request(
            action,
            params or {},
            context=self.caller_context,
        )

    def tearDown(self):
        sys.path.remove(str(BACKEND_PATH))
        for path in (self.db_path, self.untrusted_path):
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.remove(path + suffix)
                except FileNotFoundError:
                    pass

    def test_fixture_configures_temporary_database_and_notification_mock(self):
        self.assertEqual(
            Path(self.module.DB_PATH).resolve(),
            Path(self.db_path).resolve(),
        )
        self.assertIs(
            self.module.hass.services.async_call,
            self.notification_delivery,
        )

    def test_handle_request_returns_action_result_and_uses_configured_database(self):
        result = self.call_as_member(
            "create_task",
            {
                "task": {
                    "title": "Wash dishes",
                    "assignment_scope": "individual",
                    "assignee_ha_user_id": "ha-member-1",
                    "due_date": "2026-06-27",
                },
                "db_path": self.untrusted_path,
            },
        )

        self.assertIn("created_id", result)
        self.assertEqual(result["task"]["title"], "Wash dishes")
        due = self.call_as_member(
            "list_due",
            {"date": "2026-06-27"},
        )
        self.assertEqual(len(due["occurrences"]), 1)

    def test_handle_request_rejects_missing_or_unknown_context_identity(self):
        contexts = (None, SimpleNamespace(user_id=None), SimpleNamespace(user_id="unknown"))
        for context in contexts:
            with self.subTest(context=context):
                with self.assertRaisesRegex(RuntimeError, "authenticated household member"):
                    self.module.handle_request(
                        "list_users",
                        {"ha_user_id": "ha-member-1"},
                        context=context,
                    )

    def test_backend_helpers_are_loaded_from_the_deployed_backend_path(self):
        self.assertEqual(
            Path(self.module.list_due.__code__.co_filename).resolve(),
            BACKEND_PATH / "todo_system" / "tasks_utils.py",
        )

    def test_handle_request_uses_synchronized_context_not_request_identity(self):
        with patch.object(
            self.module,
            "create_task",
            return_value={
                "created_id": 7,
                "task": {"title": "Test", "assignment_scope": "unassigned"},
            },
        ) as create:
            result = self.module.handle_request(
                "create_task",
                {
                    "task": {"title": "Test"},
                    "ha_user_id": "forged-member",
                },
                context=self.caller_context,
            )

        self.assertEqual(
            result,
            {
                "created_id": 7,
                "task": {
                    "title": "Test",
                    "assignment_scope": "unassigned",
                },
            },
        )
        create.assert_called_once_with(
            {"title": "Test"},
            db_path=str(Path(self.db_path).resolve()),
            caller_ha_user_id="ha-member-1",
        )

    def test_due_list_filters_by_assignment_for_authenticated_member(self):
        with self.module.DatabaseConnection(self.db_path) as conn:
            conn.execute(
                "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
                ("ha-member-2", "member-two"),
            )
            conn.commit()

        created_ids = {}
        for scope, assignee in (
            ("individual", "ha-member-1"),
            ("individual", "ha-member-2"),
            ("shared", None),
            ("unassigned", None),
        ):
            result = self.module.create_task(
                {
                    "title": f"{scope}-{assignee}",
                    "assignment_scope": scope,
                    "assignee_ha_user_id": assignee,
                    "due_date": "2026-06-27",
                },
                db_path=self.db_path,
            )
            created_ids[(scope, assignee)] = result["created_id"]

        result = self.call_as_member(
            "list_due",
            {"date": "2026-06-27"},
        )

        self.assertEqual(
            {occurrence["task_id"] for occurrence in result["occurrences"]},
            {
                created_ids[("individual", "ha-member-1")],
                created_ids[("shared", None)],
            },
        )

    def test_assignment_scopes_resolve_names_and_match_assistant_due_visibility(self):
        second_context = SimpleNamespace(user_id="ha-member-2")
        with self.module.DatabaseConnection(self.db_path) as conn:
            conn.execute(
                "INSERT INTO users(ha_user_id, username) VALUES (?, ?)",
                ("ha-member-2", "member-two"),
            )
            conn.commit()

        created = {}
        creation_results = {}
        for scope, username in (
            ("individual", "member-two"),
            ("shared", None),
            ("unassigned", None),
        ):
            result = self.call_as_member(
                "create_task",
                {
                    "task": {
                        "title": f"{scope} task",
                        "assignment_scope": scope,
                        "assignee_username": username,
                        "due_date": "2026-06-27",
                    }
                },
            )
            created[scope] = result["created_id"]
            creation_results[scope] = result

        self.assertEqual(
            creation_results["individual"]["task"]["assignee_username"],
            "member-two",
        )
        self.assertEqual(
            creation_results["shared"]["task"]["assignee_usernames"],
            ["member-one", "member-two"],
        )
        for result in creation_results.values():
            self.assertNotIn("ha-member-", repr(result))

        with self.module.DatabaseConnection(self.db_path) as conn:
            stored = conn.execute(
                "SELECT assignment_scope, assignee_ha_user_id FROM tasks "
                "WHERE id IN (?, ?, ?) ORDER BY id",
                (created["individual"], created["shared"], created["unassigned"]),
            ).fetchall()
        self.assertEqual(
            stored,
            [
                ("individual", "ha-member-2"),
                ("shared", None),
                ("unassigned", None),
            ],
        )

        for context, expected in (
            (
                self.caller_context,
                {created["shared"]},
            ),
            (
                second_context,
                {created["individual"], created["shared"]},
            ),
        ):
            with self.subTest(member=context.user_id):
                panel = self.module.handle_request(
                    "list_due",
                    {"date": "2026-06-27"},
                    context=context,
                )
                assistant = self.module.todo_get_due_tasks(
                    "2026-06-27",
                    context=context,
                )
                panel_ids = [item["task_id"] for item in panel["occurrences"]]
                assistant_ids = [
                    item["task_id"]
                    for item in assistant["data"]["occurrences"]
                ]
                self.assertEqual(set(panel_ids), expected)
                self.assertEqual(len(panel_ids), len(expected))
                self.assertEqual(set(assistant_ids), expected)
                self.assertEqual(len(assistant_ids), len(expected))
                shared_panel_task = next(
                    item["task"]
                    for item in panel["occurrences"]
                    if item["task_id"] == created["shared"]
                )
                shared_assistant_task = next(
                    item
                    for item in assistant["data"]["occurrences"]
                    if item["task_id"] == created["shared"]
                )
                self.assertEqual(
                    shared_panel_task["assignment_scope"],
                    "shared",
                )
                self.assertEqual(
                    shared_assistant_task["assignee_usernames"],
                    ["member-one", "member-two"],
                )
                self.assertNotIn("ha-member-2", repr(panel))
                self.assertNotIn("ha-member-2", repr(assistant))

        with self.assertRaisesRegex(RuntimeError, "current household member"):
            self.call_as_member(
                "create_task",
                {
                    "task": {
                        "title": "Invalid assignee",
                        "assignment_scope": "individual",
                        "assignee_username": "missing-member",
                    }
                },
            )

    def test_assistant_services_share_panel_tasks_and_redact_home_assistant_ids(self):
        created = self.module.todo_create_task(
            title="Cross-interface task",
            assignment_scope="individual",
            assignee_username="member-one",
            due_date="2026-06-27",
            context=self.caller_context,
        )
        self.assertEqual(created["status"], "ok")
        task_id = created["data"]["task_id"]
        self.assertNotIn("ha-member-1", repr(created))
        self.assertNotIn("ha_user_id", repr(created))

        panel_due = self.call_as_member("list_due", {"date": "2026-06-27"})
        self.assertEqual(
            [item["task_id"] for item in panel_due["occurrences"]],
            [task_id],
        )
        self.assertNotIn("ha-member-1", repr(panel_due))
        self.assertNotIn("assignee_ha_user_id", repr(panel_due))

        assistant_members = self.module.todo_list_household_members(
            context=self.caller_context
        )
        assistant_due = self.module.todo_get_due_tasks(
            "2026-06-27",
            context=self.caller_context,
        )
        assistant_search = self.module.todo_search_tasks(
            query="Cross-interface",
            context=self.caller_context,
        )
        self.assertEqual(assistant_members["data"]["members"], [
            {"username": "member-one"}
        ])
        self.assertEqual(
            assistant_due["data"]["occurrences"][0]["task_id"],
            task_id,
        )
        self.assertEqual(
            assistant_search["data"]["tasks"][0]["task_id"],
            task_id,
        )

        updated = self.module.todo_update_task(
            task_id=task_id,
            description="Updated through assistant",
            context=self.caller_context,
        )
        self.assertEqual(updated["status"], "ok")
        completed = self.module.todo_complete_task(
            task_id=task_id,
            due_date="2026-06-27",
            context=self.caller_context,
        )
        self.assertEqual(completed["status"], "ok")
        history = self.module.todo_get_task_history(
            task_id=task_id,
            context=self.caller_context,
        )
        self.assertEqual(history["status"], "ok")
        self.assertEqual(history["data"]["total"], 1)

        doomed = self.module.todo_create_task(
            title="Delete through assistant",
            context=self.caller_context,
        )
        deleted = self.module.todo_delete_task(
            task_id=doomed["data"]["task_id"],
            confirmed=True,
            context=self.caller_context,
        )
        self.assertEqual(deleted["status"], "ok")
        for result in (
            assistant_members,
            assistant_due,
            assistant_search,
            updated,
            completed,
            history,
            deleted,
        ):
            self.assertNotIn("ha-member-1", repr(result))
            self.assertNotIn("assignee_ha_user_id", repr(result))

    def test_all_named_assistant_services_require_injected_member_context(self):
        calls = (
            lambda: self.module.todo_list_household_members(),
            lambda: self.module.todo_search_tasks(query="task"),
            lambda: self.module.todo_create_task(title="task"),
            lambda: self.module.todo_get_due_tasks("2026-06-27"),
            lambda: self.module.todo_complete_task(1, "2026-06-27"),
            lambda: self.module.todo_delete_task(1, confirmed=True),
            lambda: self.module.todo_get_task_history(1),
            lambda: self.module.todo_update_task(1, title="updated"),
            lambda: self.module.todo_skip_occurrence(1, "2026-06-27"),
        )
        for call in calls:
            with self.subTest(call=call):
                result = call()
                self.assertEqual(result["status"], "error")
                self.assertIn("authenticated household member", result["error"])

        nonmember = SimpleNamespace(user_id="not-a-member")
        rejected = self.module.todo_create_task(
            title="Must not be created",
            context=nonmember,
        )
        self.assertEqual(rejected["status"], "error")
        with sqlite3.connect(self.db_path) as conn:
            count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        self.assertEqual(count, 0)

    def test_invalid_assistant_schedule_returns_error_without_partial_write(self):
        rejected = self.module.todo_create_task(
            title="Invalid schedule",
            due_date="2026-06-27",
            start_due_date="2026-06-28",
            end_due_date="2026-06-29",
            context=self.caller_context,
        )
        self.assertEqual(rejected["status"], "error")
        with sqlite3.connect(self.db_path) as conn:
            count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        self.assertEqual(count, 0)

    def test_assistant_update_converts_and_clears_recurrence_atomically(self):
        created = self.module.todo_create_task(
            title="Convert recurrence",
            due_date="2026-06-27",
            assignment_scope="individual",
            assignee_username="member-one",
            context=self.caller_context,
        )
        task_id = created["data"]["task_id"]

        recurring = self.module.todo_update_task(
            task_id=task_id,
            recurrence_interval_days=7,
            context=self.caller_context,
        )
        self.assertEqual(recurring["status"], "ok", recurring)
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT due_date, start_due_date, recurrence_rule "
                "FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        self.assertEqual(
            row,
            (
                None,
                "2026-06-27",
                '{"interval_days": 7, "mode": "fixed_interval"}',
            ),
        )

        cleared = self.module.todo_update_task(
            task_id=task_id,
            clear_recurrence=True,
            context=self.caller_context,
        )
        self.assertEqual(cleared["status"], "ok", cleared)
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT due_date, start_due_date, recurrence_rule "
                "FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        self.assertEqual(row, ("2026-06-27", None, None))

    def test_assistant_recurrence_until_is_inclusive_and_partial_updates_preserve_it(self):
        until = (datetime.now().astimezone().date() + timedelta(days=21)).isoformat()
        created = self.module.todo_create_task(
            title="Capped recurrence",
            start_due_date=datetime.now().astimezone().date().isoformat(),
            recurrence_interval_days=7,
            recurrence_until=until,
            context=self.caller_context,
        )
        self.assertEqual(created["status"], "ok", created)
        task_id = created["data"]["task_id"]
        self.assertEqual(created["data"]["recurrence_rule"]["until"], until)

        updated = self.module.todo_update_task(
            task_id=task_id,
            title="Renamed capped recurrence",
            context=self.caller_context,
        )
        self.assertEqual(updated["status"], "ok", updated)
        self.assertEqual(updated["data"]["recurrence_rule"]["until"], until)

        cleared = self.module.todo_update_task(
            task_id=task_id,
            recurrence_until="",
            context=self.caller_context,
        )
        self.assertEqual(cleared["status"], "ok", cleared)
        self.assertNotIn("until", cleared["data"]["recurrence_rule"])

        invalid = self.module.todo_update_task(
            task_id=task_id,
            recurrence_until="2026-02-30",
            context=self.caller_context,
        )
        self.assertEqual(invalid["status"], "error")
        with sqlite3.connect(self.db_path) as conn:
            rule = conn.execute(
                "SELECT recurrence_rule FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()[0]
        self.assertNotIn("until", rule)

    def test_panel_dispatcher_calls_reusable_operations_without_assistant_wrappers(self):
        assistant_wrappers = (
            "todo_list_household_members",
            "todo_search_tasks",
            "todo_create_task",
            "todo_get_due_tasks",
            "todo_complete_task",
            "todo_skip_occurrence",
            "todo_update_task",
            "todo_delete_task",
            "todo_get_task_history",
        )
        patches = [
            patch.object(
                self.module,
                name,
                side_effect=AssertionError(f"{name} must not be called by panel"),
            )
            for name in assistant_wrappers
        ]
        for p in patches:
            p.start()
        try:
            created = self.call_as_member(
                "create_task",
                {
                    "task": {
                        "title": "Panel operation coverage",
                        "assignment_scope": "individual",
                        "assignee_ha_user_id": "ha-member-1",
                        "due_date": "2026-06-27",
                    },
                },
            )
            task_id = created["created_id"]

            members = self.call_as_member("list_users")
            tasks = self.call_as_member("list_tasks", {"query": "Panel operation"})
            search = self.call_as_member("search_tasks", {"query": "Panel operation"})
            due = self.call_as_member("list_due", {"date": "2026-06-27"})
            self.assertEqual(members["users"][0]["username"], "member-one")
            self.assertEqual(tasks["tasks"][0]["task_id"], task_id)
            self.assertEqual(search["tasks"][0]["task_id"], task_id)
            self.assertEqual(search["tasks"][0]["assignee_usernames"], ["member-one"])
            self.assertEqual(due["occurrences"][0]["task_id"], task_id)

            updated = self.call_as_member(
                "update_task",
                {"task_id": task_id, "fields": {"description": "changed"}},
            )
            self.assertEqual(updated["updated_id"], task_id)
            completed = self.call_as_member(
                "complete_occurrence",
                {"task_id": task_id, "due_date": "2026-06-27"},
            )
            self.assertEqual(completed["completed"]["task_id"], task_id)
            history = self.call_as_member("get_task_history", {"task_id": task_id})
            self.assertEqual(history["total"], 1)

            deletable = self.call_as_member(
                "create_task",
                {"task": {"title": "Delete via panel"}},
            )
            deleted = self.call_as_member(
                "delete_task",
                {"task_id": deletable["created_id"]},
            )
            self.assertEqual(deleted["deleted_id"], deletable["created_id"])
            for result in (members, tasks, search, due, updated, completed, history):
                self.assertNotIn("ha-member-1", repr(result))
                self.assertNotIn("assignee_ha_user_id", repr(result))

            with self.assertRaisesRegex(RuntimeError, "only recurring occurrences"):
                self.call_as_member(
                    "skip_occurrence",
                    {"task_id": task_id, "due_date": "2026-06-27"},
                )
        finally:
            for p in patches:
                p.stop()

    def test_all_service_surfaces_pass_resolved_db_path_explicitly(self):
        expected_path = str(Path(self.db_path).resolve())
        with (
            patch.object(self.module, "list_users", wraps=self.module.list_users) as p_users,
            patch.object(self.module, "list_due", wraps=self.module.list_due) as p_due,
            patch.object(self.module, "create_task", wraps=self.module.create_task) as p_create,
            patch.object(self.module, "update_task", wraps=self.module.update_task) as p_update,
            patch.object(self.module, "complete_occurrence", wraps=self.module.complete_occurrence) as p_complete,
            patch.object(self.module, "get_task_history", wraps=self.module.get_task_history) as p_history,
            patch.object(self.module, "delete_task", wraps=self.module.delete_task) as p_delete,
        ):
            self.call_as_member("list_users")
            created = self.call_as_member(
                "create_task",
                {"task": {"title": "Path check", "due_date": "2026-06-27"}},
            )
            task_id = created["created_id"]
            self.call_as_member("list_due", {"date": "2026-06-27"})
            self.call_as_member("update_task", {"task_id": task_id, "fields": {"description": "d"}})
            self.call_as_member("complete_occurrence", {"task_id": task_id, "due_date": "2026-06-27"})
            self.call_as_member("get_task_history", {"task_id": task_id})
            self.module.todo_list_household_members(context=self.caller_context)
            self.module.todo_get_due_tasks("2026-06-27", context=self.caller_context)
            self.module.todo_get_task_history(task_id, context=self.caller_context)
            self.call_as_member("delete_task", {"task_id": task_id})

        for mocked in (p_users, p_due, p_create, p_update, p_complete, p_history, p_delete):
            self.assertGreater(mocked.call_count, 0)
            for call in mocked.call_args_list:
                self.assertEqual(call.kwargs.get("db_path"), expected_path)


class TestOperationalVisibility(unittest.TestCase):
    setUp = TestPyscriptEntryPoint.setUp
    tearDown = TestPyscriptEntryPoint.tearDown
    call_as_member = TestPyscriptEntryPoint.call_as_member

    def configure_alerts(self, service="notify.test_target"):
        self.module.ALERT_NOTIFY_SERVICE = service

    def clock(self, start=1000.0):
        state = {"now": start}
        patcher = patch.object(self.module, "_now", lambda: state["now"])
        patcher.start()
        self.addCleanup(patcher.stop)
        return state

    def status(self):
        return self.call_as_member("get_operational_status")

    def test_status_ready_after_membership_without_path_or_household_data(self):
        result = self.status()
        self.assertEqual(result["status"], "ready")
        self.assertEqual(set(result), {"status", "metrics"})
        self.assertNotIn(self.db_path, repr(result))
        self.assertNotIn("member-one", repr(result))
        self.assertNotIn("ha-member-1", repr(result))

    def test_status_requires_current_member_and_returns_no_payload(self):
        for context in (None, SimpleNamespace(user_id=None), SimpleNamespace(user_id="stranger")):
            with self.subTest(context=context):
                with self.assertRaisesRegex(RuntimeError, "authenticated household member"):
                    self.module.handle_request("get_operational_status", {}, context=context)
        self.notification_delivery.assert_not_called()

    def test_missing_database_fails_closed_without_creating_file_and_alerts(self):
        self.configure_alerts()
        missing = Path(self.db_path).with_name("missing-status.sqlite")
        self.assertFalse(missing.exists())
        with patch.object(self.module, "DB_PATH", missing):
            with self.assertRaises(RuntimeError) as caught:
                self.module.handle_request(
                    "get_operational_status", {}, context=self.caller_context
                )
        self.assertFalse(missing.exists())
        self.assertNotIn(str(missing), str(caught.exception))
        self.notification_delivery.assert_awaited_once()
        domain, name, data = self.notification_delivery.await_args.args[:3]
        self.assertEqual((domain, name), ("notify", "test_target"))
        self.assertIn("database_unavailable", data["message"])
        self.assertNotIn(str(missing), repr(data))

    def test_failed_readiness_probe_reports_not_ready_without_details(self):
        with patch.object(
            self.module, "_probe_readiness", side_effect=sqlite3.OperationalError(f"boom {self.db_path}")
        ):
            result = self.status()
        self.assertEqual(result["status"], "not_ready")
        self.assertNotIn(self.db_path, repr(result))
        self.assertNotIn("boom", repr(result))

    def test_metric_labels_are_fixed_per_surface(self):
        labels = set(self.status()["metrics"])
        self.assertIn("panel:list_due", labels)
        self.assertIn("panel:invalid_action", labels)
        self.assertIn("panel:get_operational_status", labels)
        for name in (
            "todo_list_household_members", "todo_search_tasks", "todo_create_task",
            "todo_get_due_tasks", "todo_complete_task", "todo_delete_task",
            "todo_get_task_history", "todo_update_task", "todo_skip_occurrence",
        ):
            self.assertIn(f"assistant:{name}", labels)
        with self.assertRaises(RuntimeError):
            self.call_as_member("secret-member-one-action")
        after = self.status()["metrics"]
        self.assertEqual(after["panel:invalid_action"]["request_count"], 1)
        self.assertNotIn("secret", repr(set(after)))

    def test_metrics_formulas_and_trailing_five_minute_window(self):
        clock = self.clock()
        self.call_as_member("list_users")
        self.call_as_member("list_users")
        with self.assertRaises(RuntimeError):
            self.call_as_member("update_task", {"task_id": 999, "fields": {"title": "x"}})
        with self.assertRaises(RuntimeError):
            self.call_as_member("update_task", {"task_id": 999, "fields": {"title": "x"}})
        self.module.todo_list_household_members(context=self.caller_context)
        metrics = self.status()["metrics"]
        users = metrics["panel:list_users"]
        self.assertEqual(users["request_count"], 2)
        self.assertEqual(users["error_count"], 0)
        self.assertEqual(users["error_rate"], 0)
        self.assertEqual(users["throughput_per_minute"], 2 / 5)
        self.assertGreaterEqual(users["max_latency_ms"], users["mean_latency_ms"])
        self.assertGreater(users["max_latency_ms"], 0)
        update = metrics["panel:update_task"]
        self.assertEqual((update["request_count"], update["error_count"]), (2, 2))
        self.assertEqual(update["error_rate"], 1)
        self.assertEqual(metrics["assistant:todo_list_household_members"]["request_count"], 1)
        idle = metrics["panel:delete_task"]
        self.assertEqual(
            (idle["request_count"], idle["error_rate"], idle["mean_latency_ms"],
             idle["max_latency_ms"], idle["throughput_per_minute"]),
            (0, 0, 0, 0, 0),
        )
        clock["now"] += 301
        expired = self.status()["metrics"]["panel:list_users"]
        self.assertEqual(expired["request_count"], 0)

    def test_logs_are_structured_and_identity_free(self):
        with self.assertLogs(self.module.log, level="INFO") as logs:
            self.call_as_member(
                "create_task",
                {"task": {"title": "Secret chore", "assignment_scope": "individual",
                          "assignee_ha_user_id": "ha-member-1"}},
            )
            self.module.todo_search_tasks(query="Secret chore", context=self.caller_context)
        records = [r for r in logs.records if r.getMessage().startswith("todo_operation")]
        self.assertEqual(
            [r.operation for r in records], ["panel:create_task", "assistant:todo_search_tasks"]
        )
        text = "\n".join(r.getMessage() + repr(r.__dict__) for r in logs.records)
        for forbidden in ("Secret chore", "ha-member-1", "member-one", self.db_path):
            self.assertNotIn(forbidden, text)
        for record in records:
            self.assertEqual(record.outcome, "ok")
            self.assertGreaterEqual(record.elapsed_ms, 0)

    def test_expected_errors_do_not_alert_but_unexpected_failures_do(self):
        self.configure_alerts()
        with self.assertRaises(RuntimeError):
            self.call_as_member("nonexistent")
        with self.assertRaises(RuntimeError):
            self.module.handle_request("list_users", {}, context=SimpleNamespace(user_id="stranger"))
        result = self.module.todo_create_task(title=" ", context=self.caller_context)
        self.assertEqual(result["status"], "error")
        self.notification_delivery.assert_not_called()
        with patch.object(self.module, "list_users", side_effect=KeyError("Secret chore")):
            with self.assertRaises(RuntimeError):
                self.call_as_member("list_users")
        self.notification_delivery.assert_awaited_once()
        message = self.notification_delivery.await_args.args[2]["message"]
        self.assertIn("unexpected_operation_failure", message)
        self.assertNotIn("Secret chore", message)
        self.assertNotIn("ha-member-1", message)

    def test_assistant_unexpected_failure_alerts_and_stays_explicit(self):
        self.configure_alerts()
        with patch.object(self.module, "list_users", side_effect=RuntimeError("kaboom")):
            result = self.module.todo_list_household_members(context=self.caller_context)
        self.assertEqual(result["status"], "error")
        self.assertIn("kaboom", result["error"])
        self.notification_delivery.assert_awaited_once()

    def test_alerts_deduplicated_per_category_for_five_minutes_while_counting(self):
        self.configure_alerts()
        clock = self.clock()
        with patch.object(self.module, "list_users", side_effect=KeyError("x")):
            for _ in range(3):
                with self.assertRaises(RuntimeError):
                    self.call_as_member("list_users")
        self.assertEqual(self.notification_delivery.await_count, 1)
        self.assertEqual(self.status()["metrics"]["panel:list_users"]["error_count"], 3)
        with patch.object(self.module, "list_users", side_effect=sqlite3.OperationalError("db")):
            with self.assertRaises(RuntimeError):
                self.call_as_member("list_users")
        self.assertEqual(self.notification_delivery.await_count, 2)
        self.assertIn("database_unavailable", self.notification_delivery.await_args.args[2]["message"])
        clock["now"] += 301
        with patch.object(self.module, "list_users", side_effect=KeyError("x")):
            with self.assertRaises(RuntimeError):
                self.call_as_member("list_users")
        self.assertEqual(self.notification_delivery.await_count, 3)

    def test_notification_failure_is_logged_and_original_error_preserved(self):
        self.configure_alerts()
        self.notification_delivery.side_effect = RuntimeError("notify down")
        with patch.object(self.module, "list_users", side_effect=KeyError("x")):
            with self.assertLogs(self.module.log, level="ERROR") as logs:
                with self.assertRaises(RuntimeError) as caught:
                    self.call_as_member("list_users")
        self.assertIn("todo request failed for list_users", str(caught.exception))
        self.assertIsInstance(caught.exception.__cause__, KeyError)
        self.assertTrue(any("todo_alert_delivery_failed" in line for line in logs.output))

    def test_unconfigured_notification_service_is_logged_explicitly(self):
        self.configure_alerts("")
        with patch.object(self.module, "list_users", side_effect=KeyError("x")):
            with self.assertLogs(self.module.log, level="ERROR") as logs:
                with self.assertRaises(RuntimeError):
                    self.call_as_member("list_users")
        self.assertTrue(any("no_notification_service_configured" in l for l in logs.output))
        self.notification_delivery.assert_not_called()


if __name__ == "__main__":
    unittest.main()
