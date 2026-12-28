import sqlite3
import json
import os
import fcntl
from contextlib import contextmanager
from pathlib import Path
try:
    from .config import DB_PATH, PRAGMAS
    import logging
    log = logging.getLogger(__name__)
except (ImportError, SystemError):
    from todo_system.config import DB_PATH, PRAGMAS


class FileLock:
    """Simple POSIX file lock using fcntl."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.fd = None

    def acquire(self):
        self.fd = open(self.path, "w+")
        fcntl.flock(self.fd, fcntl.LOCK_EX)

    def release(self):
        if self.fd:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_UN)
            finally:
                self.fd.close()
                self.fd = None

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()

class DatabaseConnection:
    """Context manager for SQLite database connection with PRAGMAs applied."""

    def __init__(self, path: str | os.PathLike | None = None):
        self.db_path = Path(path) if path else Path(DB_PATH)
        self.conn = None

    def __enter__(self):
        log.debug(f"Opening database connection to {self.db_path}")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), detect_types=sqlite3.PARSE_DECLTYPES)
        log.debug("Applying SQLite PRAGMAs")
        cur = self.conn.cursor()
        for k, v in PRAGMAS.items():
            cur.execute(f"PRAGMA {k}={v}")
        self.conn.commit()
        return self.conn

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.conn:
            self.conn.close()
            log.debug(f"Closed database connection to {self.db_path}")

def safe_json_dumps(obj) -> str:
    return json.dumps(obj, default=str, ensure_ascii=False)


def safe_json_loads(s: str):
    if not s:
        return None
    try:
        return json.loads(s)
    except Exception:
        return s
