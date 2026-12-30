from typing import Optional
import logging
try:
    from ._utils import DatabaseConnection, safe_json_loads
    log = logging.getLogger(__name__)
except (ImportError, SystemError):
    from todo_system._utils import DatabaseConnection, safe_json_loads


def create_user(ha_user_id: str, username: str, db_path: Optional[str] = None) -> dict:
    """Create a user explicitly (admin convenience). Normally sync from HA instead."""
    if not ha_user_id or not username:
        raise ValueError("ha_user_id and username required")
    with DatabaseConnection(db_path) as conn:
        cur = conn.cursor()
        # check for duplicates
        cur.execute(
            "SELECT id FROM users WHERE ha_user_id = ?", (ha_user_id,)
        )
        if cur.fetchone():
            raise ValueError(
                f"User with ha_user_id {ha_user_id} already exists")
        cur.execute(
            "INSERT INTO users(ha_user_id, username) VALUES(?,?)",
            (ha_user_id, username),
        )
        conn.commit()
        user_id = cur.lastrowid
    return {"created_id": user_id, "ha_user_id": ha_user_id, "username": username}

def readable_username(username: Optional[str], data: object = None) -> Optional[str]:
    """Return non-empty username or fall back to display name in user metadata."""
    if isinstance(username, str) and username.strip():
        return username.strip()
    parsed = safe_json_loads(data) if isinstance(data, str) else data
    if isinstance(parsed, dict):
        for key in ("name", "display_name", "username"):
            candidate = parsed.get(key)
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
    return None


def list_users(
    db_path: Optional[str] = None,
    caller_ha_user_id: Optional[str] = None,
) -> dict:
    """Return all users from the users table."""
    with DatabaseConnection(db_path) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, ha_user_id, username, data FROM users ORDER BY username")
        rows = cur.fetchall()
        users = [
            {
                "id": r[0],
                "ha_user_id": r[1],
                "username": readable_username(r[2], r[3]),
                "data": safe_json_loads(r[3]) if r[3] else None,
            }
            for r in rows
        ]
    return {"users": users}


def get_user_by_username(
    username: str,
    db_path: Optional[str] = None,
) -> dict | None:
    """Resolve one exact current username to its internal Home Assistant ID."""
    if not isinstance(username, str) or not username:
        return None
    with DatabaseConnection(db_path) as conn:
        rows = conn.execute(
            "SELECT ha_user_id, username FROM users WHERE username = ? COLLATE NOCASE",
            (username,),
        ).fetchall()
    if len(rows) != 1:
        return None
    return {"ha_user_id": rows[0][0], "username": rows[0][1]}


def resolve_current_member(
    username: str,
    db_path: Optional[str] = None,
) -> dict:
    """Resolve one readable current-member name or reject the assignment."""
    member = get_user_by_username(username, db_path=db_path)
    if member is None:
        raise ValueError("assignee must be a current household member")
    return member


def is_current_member(
    ha_user_id: str,
    db_path: Optional[str] = None,
) -> bool:
    if not ha_user_id:
        return False
    with DatabaseConnection(db_path) as conn:
        row = conn.execute(
            "SELECT 1 FROM users WHERE ha_user_id = ?",
            (ha_user_id,),
        ).fetchone()
    return row is not None


async def get_ha_users(hass):
    # Access the Home Assistant asynchronous auth manager
    auth_manager = hass.auth
    
    # Fetch all registered user accounts asynchronously
    users_list = await auth_manager.async_get_users()
    
    log.debug(f"Found {len(users_list)} total users in Home Assistant.")
    
    ha_users = []
    for user in users_list:
        # Extract properties required for an external database
        user_id = user.id
        display_name = user.name
        is_active = user.is_active
        is_owner = user.is_owner
        
        # Get the username if they use standard password credentials
        username = None
        for credential in user.credentials:
            if credential.auth_provider_type == "homeassistant":
                username = credential.data.get("username")
                log.debug(f"User: {display_name} | Username: {username} | ID: {user_id} | Active: {is_active} | Owner: {is_owner}")
                ha_users.append({"user_id": user_id, "username": username})
                break
    return ha_users