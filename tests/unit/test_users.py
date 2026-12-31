import asyncio
import builtins
import importlib
import importlib.util
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
BACKEND_PATH = ROOT / "ha" / "horacio_tailored_components" / "todo_system_backend"
ENTRYPOINT_PATH = ROOT / "ha" / "pyscript" / "todo_services.py"

if str(BACKEND_PATH) not in sys.path:
    sys.path.insert(0, str(BACKEND_PATH))

from todo_system.todo_db import run_migrations
from todo_system.tasks_utils import create_task
from todo_system.users_utils import create_user, list_users


def _identity_service(function=None, **_kwargs):
    if function is None:
        return lambda decorated: decorated
    return function


def _load_entrypoint(db_path: str):
    config = importlib.import_module("todo_system.config")
    spec = importlib.util.spec_from_file_location(
        f"todo_services_users_test_{id(db_path)}",
        ENTRYPOINT_PATH,
    )
    module = importlib.util.module_from_spec(spec)
    with (
        patch.object(builtins, "service", _identity_service, create=True),
        patch.object(config, "DB_PATH", Path(db_path)),
    ):
        spec.loader.exec_module(module)
    return module


def _ha_user(user_id: str, username: str):
    return SimpleNamespace(
        id=user_id,
        name=username,
        is_active=True,
        is_owner=False,
        credentials=[
            SimpleNamespace(
                auth_provider_type="homeassistant",
                data={"username": username},
            )
        ],
    )


class TestUserSync(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        run_migrations(self.db_path)
        self.module = _load_entrypoint(self.db_path)

    def tearDown(self):
        for suffix in ("", "-wal", "-shm"):
            try:
                os.remove(self.db_path + suffix)
            except FileNotFoundError:
                pass

    def test_list_users_empty(self):
        """List users when none exist."""
        res = list_users(db_path=self.db_path)
        self.assertEqual(res["users"], [])

    def test_sync_users_from_ha(self):
        """Sync HA users into users table."""
        ha_users = [
            _ha_user("user_001", "alice"),
            _ha_user("user_002", "bob"),
        ]
        with patch.object(
            self.module,
            "hass",
            SimpleNamespace(
                auth=SimpleNamespace(
                    async_get_users=lambda: asyncio.sleep(0, result=ha_users)
                )
            ),
            create=True,
        ):
            res = asyncio.run(self.module.sync_users_from_ha(db_path=self.db_path))
        self.assertEqual(res["synced"], 2)

        users_res = list_users(db_path=self.db_path)
        self.assertEqual(len(users_res["users"]), 2)
        usernames = [u["username"] for u in users_res["users"]]
        self.assertIn("alice", usernames)
        self.assertIn("bob", usernames)

    def test_sync_upsert_behavior(self):
        """Sync updates existing users instead of duplicating."""
        with patch.object(
            self.module,
            "hass",
            SimpleNamespace(
                auth=SimpleNamespace(
                    async_get_users=lambda: asyncio.sleep(
                        0, result=[_ha_user("user_001", "alice_v1")]
                    )
                )
            ),
            create=True,
        ):
            asyncio.run(self.module.sync_users_from_ha(db_path=self.db_path))

        with patch.object(
            self.module,
            "hass",
            SimpleNamespace(
                auth=SimpleNamespace(
                    async_get_users=lambda: asyncio.sleep(
                        0, result=[_ha_user("user_001", "alice_v2")]
                    )
                )
            ),
            create=True,
        ):
            res = asyncio.run(self.module.sync_users_from_ha(db_path=self.db_path))
        self.assertEqual(res["synced"], 1)

        users_res = list_users(db_path=self.db_path)
        self.assertEqual(len(users_res["users"]), 1)
        self.assertEqual(users_res["users"][0]["username"], "alice_v2")

    def test_create_user_explicit(self):
        """Create user explicitly."""
        res = create_user("user_admin", "admin", db_path=self.db_path)
        self.assertIn("created_id", res)
        self.assertEqual(res["ha_user_id"], "user_admin")
        self.assertEqual(res["username"], "admin")

        users_res = list_users(db_path=self.db_path)
        self.assertEqual(len(users_res["users"]), 1)
        self.assertEqual(users_res["users"][0]["username"], "admin")

    def test_create_user_duplicate_error(self):
        """Creating duplicate user raises ValueError."""
        create_user("user_001", "alice", db_path=self.db_path)
        with self.assertRaises(ValueError):
            create_user("user_001", "alice_duplicate", db_path=self.db_path)

    def test_get_user_by_ha_id(self):
        """Look up user by ha_user_id."""
        create_user("user_lookup", "lookup_user", db_path=self.db_path)
        user = self.module.get_user_by_ha_id("user_lookup", db_path=self.db_path)
        self.assertIsNotNone(user)
        self.assertEqual(user["username"], "lookup_user")

    def test_get_user_by_ha_id_not_found(self):
        """Looking up non-existent user returns None."""
        user = self.module.get_user_by_ha_id("nonexistent", db_path=self.db_path)
        self.assertIsNone(user)

    def test_handle_request_list_users(self):
        """Test handle_request for list_users action."""
        create_user("user_001", "alice", db_path=self.db_path)
        create_user("user_002", "bob", db_path=self.db_path)

        payload = self.module.handle_request(
            "list_users",
            {},
            context=SimpleNamespace(user_id="user_001"),
        )
        self.assertEqual(len(payload["users"]), 2)
        self.assertNotIn("user_001", repr(payload))


class TestUserAssignment(unittest.TestCase):
    """Test task assignment to users and permission context."""

    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        run_migrations(self.db_path)
        self.module = _load_entrypoint(self.db_path)

    def tearDown(self):
        for suffix in ("", "-wal", "-shm"):
            try:
                os.remove(self.db_path + suffix)
            except FileNotFoundError:
                pass

    def test_create_task_with_assignee(self):
        """Create task assigned to a user."""
        create_user("user_alice", "alice", db_path=self.db_path)

        task = {
            "title": "Buy milk",
            "assignment_scope": "individual",
            "assignee_ha_user_id": "user_alice",
        }
        res = create_task(task, db_path=self.db_path)
        task_id = res["created_id"]

        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute(
            "SELECT assignee_ha_user_id FROM tasks WHERE id = ?", (task_id,)
        )
        row = cur.fetchone()
        self.assertEqual(row[0], "user_alice")
        conn.close()

    def test_permission_context_in_request(self):
        """Test that authenticated context is enforced through handle_request."""
        create_user("user_alice", "alice", db_path=self.db_path)

        payload = self.module.handle_request(
            "create_task",
            {
                "task": {
                    "title": "Assigned task",
                    "assignment_scope": "individual",
                    "assignee_ha_user_id": "user_alice",
                },
            },
            context=SimpleNamespace(user_id="user_alice"),
        )
        self.assertIn("created_id", payload)


if __name__ == "__main__":
    unittest.main()
