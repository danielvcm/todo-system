import sqlite3
import json
import os
import fcntl
from pathlib import Path
try:
    from pyscripts.config import DB_PATH, PRAGMAS
except ImportError:
    from .config import DB_PATH, PRAGMAS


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


def safe_json_dumps(obj) -> str:
    return json.dumps(obj, default=str, ensure_ascii=False)


def safe_json_loads(s: str):
    if not s:
        return None
    try:
        return json.loads(s)
    except Exception:
        return s


class DatabaseConnection:
    """Context manager yielding a SQLite connection with PRAGMAs applied."""

    def __init__(self, path: str | os.PathLike | None = None):
        self.db_path = Path(path) if path else Path(DB_PATH)
        self.conn = None

    def __enter__(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(
            str(self.db_path), detect_types=sqlite3.PARSE_DECLTYPES
        )
        try:
            cur = self.conn.cursor()
            for key, value in PRAGMAS.items():
                cur.execute(f"PRAGMA {key}={value}")
            self.conn.commit()
        except Exception:
            self.conn.close()
            self.conn = None
            raise
        return self.conn

    def __exit__(self, exc_type, exc_value, traceback):
        if self.conn is not None:
            self.conn.close()
            self.conn = None


with_db = DatabaseConnection
